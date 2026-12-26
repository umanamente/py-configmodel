# -*- coding: utf-8 -*-
import configparser
import gc
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import weakref
from unittest.mock import Mock

import configmodel
from configmodel import ConfigModel
from configmodel.MixinDelayedWrite import MixinDelayedWrite


class TestMixinDelayedWrite(unittest.TestCase):
    def setUp(self):
        self.lock = threading.RLock()
        self.writer = MixinDelayedWrite(True, 60, write_lock=self.lock)
        self.commit = self.writer._commit_delayed_write = Mock()

    def join(self, timer):
        timer.thread.join(5)
        self.assertFalse(timer.thread.is_alive())

    def test_separate_bursts_reach_the_ini_file(self):
        class Config(ConfigModel):
            color = "original"

        with tempfile.TemporaryDirectory() as directory:
            filename = os.path.join(directory, "test.ini")
            config = Config(filename)
            serializer = config._serializer
            serializer._set_delayed_write(True, 0.01)
            for value in ("first", "second"):
                with serializer._write_lock:
                    config.color = value
                    timer = serializer._timer
                self.join(timer)
                self.assertIsNone(serializer._timer)
                parser = configparser.ConfigParser()
                parser.read(filename)
                self.assertEqual(parser["Global"]["color"], value)
            serializer.close()

    def test_restart_coalesces_pending_writes(self):
        self.writer._restart_delayed_timer()
        timer = self.writer._timer
        self.writer._restart_delayed_timer()
        self.assertIs(self.writer._timer, timer)
        self.commit.assert_not_called()
        timer._on_exit()
        self.writer.flush()
        self.commit.assert_called_once_with()

    def test_disabling_delay_flushes_then_writes_synchronously(self):
        for enabled, delay in ((False, 60), (True, 0)):
            with self.subTest(enabled=enabled, delay=delay):
                self.commit.reset_mock()
                self.writer._set_delayed_write(True, 60)
                self.writer._restart_delayed_timer()
                timer = self.writer._timer
                self.writer._set_delayed_write(enabled, delay)
                self.join(timer)
                self.commit.assert_called_once_with()
                self.writer._restart_delayed_timer()
                self.assertEqual(self.commit.call_count, 2)
                self.assertIsNone(self.writer._timer)

    def test_flush_and_reschedule_while_worker_is_waiting_for_lock(self):
        with self.lock:
            self.writer._restart_delayed_timer()
            old = self.writer._timer
            old.restart(0)
            self.writer.flush()
            self.writer._restart_delayed_timer()
            new = self.writer._timer
        self.join(old)
        self.assertIs(self.writer._timer, new)
        self.commit.assert_called_once_with()
        self.writer.close()
        self.join(new)
        self.assertEqual(self.commit.call_count, 2)

    def test_background_error_is_reported_and_retryable(self):
        error = OSError("write failed")
        self.commit.side_effect = [error, None]
        self.writer._restart_delayed_timer()
        self.writer._timer._on_exit()
        with self.assertRaises(OSError) as raised:
            self.writer.flush()
        self.assertIs(raised.exception, error)
        self.commit.assert_called_once_with()
        self.writer.flush()
        self.writer.close()
        self.assertEqual(self.commit.call_count, 2)

    def test_failed_close_can_be_retried(self):
        self.commit.side_effect = [OSError("write failed"), None]
        self.writer._restart_delayed_timer()
        timer = self.writer._timer
        with self.assertRaisesRegex(OSError, "write failed"):
            self.writer.close()
        self.join(timer)
        self.writer.close()
        self.writer.close()
        self.writer.flush()
        self.assertEqual(self.commit.call_count, 2)
        with self.assertRaisesRegex(ValueError, "closed"):
            self.writer._restart_delayed_timer()

    def test_completed_timer_releases_writer(self):
        self.writer._restart_delayed_timer()
        timer = self.writer._timer
        timer._on_exit()
        reference = weakref.ref(self.writer)
        del self.writer
        gc.collect()
        self.assertIsNone(reference())

    def test_process_exit_commits_without_waiting_for_timeout(self):
        script = """
from configmodel.MixinDelayedWrite import MixinDelayedWrite

class Writer(MixinDelayedWrite):
    def _commit_delayed_write(self):
        print("committed")

Writer(True, 120)._restart_delayed_timer()
"""
        env = dict(os.environ, PYTHONPATH=str(Path(configmodel.__file__).parent.parent))
        process = subprocess.run(
            [sys.executable, "-c", script], env=env, capture_output=True,
            text=True, timeout=15, check=True,
        )
        self.assertEqual(process.stdout.strip(), "committed")


if __name__ == '__main__':
    unittest.main()
