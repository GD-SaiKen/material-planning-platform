# -*- coding: utf-8 -*-
"""运行锁：同进程互斥、旧锁不抢占、异常释放。"""
import os
import unittest

import support

from server import runlock


class RunLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.cfg = {"workdir": os.path.join(root, "inbox"),
                    "outdir": os.path.join(root, "output")}
        os.makedirs(self.cfg["workdir"])
        os.makedirs(self.cfg["outdir"])

    def lock_file(self):
        return runlock.lock_path(self.cfg)

    def test_hold_creates_and_removes_lock_file(self):
        with runlock.hold(self.cfg):
            self.assertTrue(os.path.isfile(self.lock_file()))
        self.assertFalse(os.path.isfile(self.lock_file()))

    def test_second_acquire_is_busy(self):
        with runlock.hold(self.cfg):
            with self.assertRaises(runlock.Busy):
                with runlock.hold(self.cfg):
                    pass

    def test_lock_released_after_exception(self):
        with self.assertRaises(RuntimeError):
            with runlock.hold(self.cfg):
                raise RuntimeError("boom")
        self.assertFalse(os.path.isfile(self.lock_file()))
        with runlock.hold(self.cfg):
            pass

    def test_existing_lock_is_busy_even_if_old(self):
        with open(self.lock_file(), "w", encoding="utf-8") as f:
            f.write("999999")
        with self.assertRaises(runlock.Busy):
            with runlock.hold(self.cfg):
                pass
        self.assertTrue(os.path.isfile(self.lock_file()))

    def test_lock_file_contains_pid(self):
        with runlock.hold(self.cfg):
            with open(self.lock_file(), encoding="utf-8") as f:
                self.assertEqual(int(f.read().strip().split()[0]), os.getpid())


if __name__ == "__main__":
    unittest.main()
