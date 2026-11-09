# -*- coding: utf-8 -*-
"""运行锁。

两层：
  1. 进程内线程锁：同一服务里两个请求不能同时跑；
  2. 输出目录里的 .run.lock 文件：防止误开第二个服务进程同时写产物。

拿不到锁一律抛 Busy，由 api 层转 409。不能按文件年龄自动抢锁：
一次合法运行可能超过预估时间。异常退出后的锁须核对 PID 与服务状态后人工清理。
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager

_thread_lock = threading.Lock()


class Busy(Exception):
    """已有任务正在运行。"""


def lock_path(cfg):
    return os.path.join(cfg["outdir"], ".run.lock")


class _Guard(object):
    def __init__(self, cfg):
        self.path = lock_path(cfg)
        self.owns_file = False

    def acquire(self):
        if not _thread_lock.acquire(False):
            raise Busy("已有任务正在运行，请等当前任务结束")

        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            _thread_lock.release()
            raise Busy("已有任务正在运行，请等当前任务结束")
        except OSError:
            _thread_lock.release()
            raise  # 无法建立跨进程锁时失败，不静默降级
        try:
            os.write(fd, ("%d" % os.getpid()).encode("ascii"))
        finally:
            os.close(fd)
        self.owns_file = True

    def release(self):
        if self.owns_file:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.owns_file = False
        try:
            _thread_lock.release()
        except RuntimeError:
            pass


@contextmanager
def hold(cfg):
    guard = _Guard(cfg)
    guard.acquire()
    try:
        yield guard
    finally:
        guard.release()
