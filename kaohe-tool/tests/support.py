# -*- coding: utf-8 -*-
"""测试共用：把 app/ 放进 sys.path，并提供临时目录工具。"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
WEB = os.path.join(APP, "web")

if APP not in sys.path:
    sys.path.insert(0, APP)

# 测试里没有 logging.basicConfig，访问日志的 WARNING/ERROR 会走 lastResort 打到 stderr，
# 看起来像失败。挂一个 NullHandler 保持安静；assertLogs 会临时替换 handler，仍能断言。
import logging  # noqa: E402

logging.getLogger("hlh.http").addHandler(logging.NullHandler())


class TempDir(object):
    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix="hlh-test-")
        return self.path

    def __exit__(self, exc_type, exc, tb):
        shutil.rmtree(self.path, ignore_errors=True)
        return False


def make_workbook(path, headers=None):
    """造一个最小的 xlsx；headers 写在第 1 行。"""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    if headers:
        ws.append(list(headers))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path
