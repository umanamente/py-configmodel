# -*- coding: utf-8 -*-
import gc
import threading
import unittest
import weakref
from unittest.mock import Mock, patch

from configmodel.MixinDelayedWrite import InterruptibleTimer, _finish_timers


class TestInterruptibleTimer(unittest.TestCase):
    def join(self, timer):
        timer.thread.join(5)
        self.assertFalse(timer.thread.is_alive())

    def test_timer_fires_once_and_is_released(self):
        callback = Mock()
        timer = InterruptibleTimer(0, callback)
        self.join(timer)
        timer.restart(0)
        timer._fire_callback()
        callback.assert_called_once_with()
        self.assertIsNone(timer.callback)
        reference = weakref.ref(timer)
        del timer
        gc.collect()
        self.assertIsNone(reference())

    def test_restart_moves_the_deadline_in_both_directions(self):
        callback = Mock()
        waiting = threading.Event()
        resumed = threading.Event()
        now = 100

        def clock():
            if threading.current_thread() is not creator:
                (waiting if now == 100 else resumed).set()
            return now

        creator = threading.current_thread()
        with patch("configmodel.MixinDelayedWrite.monotonic", clock):
            timer = InterruptibleTimer(60, callback)
            self.addCleanup(timer.cancel)
            self.assertTrue(waiting.wait(5))
            with timer.lock:
                now = 150
                timer.restart(90)
                self.assertEqual(timer.end_time, 240)
                now = 161  # Past the original deadline.
            self.assertTrue(resumed.wait(5))
            with timer.lock:
                callback.assert_not_called()
                timer.restart(0)
            self.join(timer)
            callback.assert_called_once_with()

    def test_cancel_prevents_restart_and_exit_callback(self):
        callback = Mock()
        timer = InterruptibleTimer(60, callback)
        timer.cancel()
        self.join(timer)
        timer._on_exit()
        callback.assert_not_called()

    def test_invalid_timeout_is_rejected_before_starting_worker(self):
        for timeout in (float("nan"), float("inf"), threading.TIMEOUT_MAX + 1):
            with self.assertRaises(ValueError):
                InterruptibleTimer(timeout, Mock())

    def test_exit_does_not_wait_for_deadline(self):
        callback = Mock()
        timer = InterruptibleTimer(60, callback)
        _finish_timers()
        self.assertFalse(timer.thread.is_alive())
        callback.assert_called_once_with()

    def test_shutdown_from_worker_does_not_join_itself(self):
        completed = threading.Event()

        def callback():
            timer._on_exit()
            completed.set()

        timer = InterruptibleTimer(60, callback)
        timer.restart(0)
        self.join(timer)
        self.assertTrue(completed.is_set())

    def test_manual_fire_is_idempotent(self):
        callback = Mock()
        timer = InterruptibleTimer(60, callback)
        timer._fire_callback()
        timer._fire_callback()
        self.join(timer)
        callback.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
