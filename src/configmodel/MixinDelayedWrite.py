# -*- coding: utf-8 -*-
import atexit
import math
import threading
from time import monotonic
from typing import Set


# Keep only live timers. Registering a bound atexit handler for every timer
# would retain all completed timers for the lifetime of the process.
_timers: Set["InterruptibleTimer"] = set()
_timers_lock = threading.Lock()


@atexit.register
def _finish_timers():
    with _timers_lock:
        timers = tuple(_timers)
    # Workers need the registry lock to exit.
    for timer in timers:
        timer._on_exit()


def _deadline(seconds):
    # Reject NaN (busy loop) and values that would fail inside Event.wait.
    if not math.isfinite(seconds) or seconds > threading.TIMEOUT_MAX:
        raise ValueError("Invalid timer duration")
    return monotonic() + seconds


class InterruptibleTimer:
    """One-shot timer with a restartable deadline and an optional shared RLock."""

    def __init__(self, timeout_seconds, callback, *, lock=None):
        self.callback = callback
        self.lock = lock if lock is not None else threading.RLock()
        self.event = threading.Event()
        self.end_time = _deadline(timeout_seconds)
        self.thread = threading.Thread(target=self._target, daemon=True)
        with _timers_lock:
            self.thread.start()
            _timers.add(self)

    def _target(self):
        try:
            while True:
                with self.lock:
                    if self.callback is None:
                        return
                    remaining = self.end_time - monotonic()
                    if remaining <= 0:
                        self._fire_callback()
                        return
                    self.event.clear()
                self.event.wait(remaining)
        finally:
            with _timers_lock:
                _timers.discard(self)

    def _fire_callback(self):
        with self.lock:
            if self.callback is not None:
                callback = self.callback
                self.callback = None
                self.event.set()
                callback()

    def restart(self, timeout_seconds):
        """Move a pending deadline, including to an earlier time."""
        with self.lock:
            if self.callback is not None:
                self.end_time = _deadline(timeout_seconds)
                self.event.set()

    def cancel(self):
        with self.lock:
            self.callback = None
            self.event.set()

    def _on_exit(self):
        """Wake the worker immediately and wait for any in-flight callback."""
        self.restart(0)
        if self.thread is not threading.current_thread():
            self.thread.join()


class MixinDelayedWrite:
    """Coalesce writes under the same reentrant lock as the serializer's cache."""

    DEFAULT_DELAY_SECONDS = 1.0

    def __init__(
        self, delayed_write_enabled=False, delay_seconds=DEFAULT_DELAY_SECONDS,
        *, write_lock=None,
    ):
        self._write_lock = write_lock if write_lock is not None else threading.RLock()
        self._delayed_write_enabled = delayed_write_enabled
        self._delay_seconds = delay_seconds
        self._timer = None
        self._pending_write = False
        self._write_error = None
        self._closed = False

    def _check_write_open(self):
        """Call under the write lock before mutating the serializer's cache."""
        if self._closed:
            raise ValueError("Cannot write to a closed serializer")
        self._raise_write_error()

    def _raise_write_error(self):
        if self._write_error is not None:
            error, self._write_error = self._write_error, None
            raise error

    def _set_delayed_write(self, delayed_write_enabled, delay_seconds=DEFAULT_DELAY_SECONDS):
        with self._write_lock:
            self._check_write_open()
            if not delayed_write_enabled or delay_seconds <= 0:
                self.flush()
            self._delayed_write_enabled = delayed_write_enabled
            self._delay_seconds = delay_seconds

    def _restart_delayed_timer(self):
        with self._write_lock:
            self._check_write_open()
            if not self._delayed_write_enabled or self._delay_seconds <= 0:
                self._commit_delayed_write()
                self._pending_write = False
                return
            if self._timer is None:
                self._timer = InterruptibleTimer(
                    self._delay_seconds, self._on_timer_expired, lock=self._write_lock
                )
            else:
                self._timer.restart(self._delay_seconds)
            self._pending_write = True

    def _on_timer_expired(self):
        # The timer holds the write lock across expiry and commit. A later
        # assignment will always see an empty slot and start a new timer.
        self._timer = None
        try:
            self._commit_delayed_write()
        except Exception as error:
            self._write_error = error.with_traceback(None)
        else:
            self._pending_write = False

    def flush(self):
        """Commit now. Report a background error once, then allow a retry."""
        with self._write_lock:
            self._raise_write_error()
            if self._timer is not None:
                # Never join a worker while holding the lock it needs to exit.
                self._timer.cancel()
                self._timer = None
            if self._pending_write:
                self._commit_delayed_write()
                self._pending_write = False

    def close(self):
        """Flush and reject new writes. A failed close can be retried."""
        with self._write_lock:
            self.flush()
            self._closed = True

    def _commit_delayed_write(self):
        """Commit pending changes in the serializer."""
        raise NotImplementedError()
