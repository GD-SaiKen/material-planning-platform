# -*- coding: utf-8 -*-
"""运行记录：追加、倒序读取、按模块过滤、保留上限。"""
import os
import unittest

import support

from server import runs


class RunsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.path = os.path.join(root, "runs.jsonl")

    def append(self, module="daily", ok=True, **extra):
        entry = runs.make_entry(module=module, ok=ok, elapsed=1.23,
                                files=["a.xlsx"], outputs=["b.xlsx"], **extra)
        runs.append(entry, path=self.path)
        return entry

    def test_append_writes_one_json_line(self):
        self.append()
        with open(self.path, encoding="utf-8") as f:
            lines = [line for line in f.read().splitlines() if line]
        self.assertEqual(len(lines), 1)
        self.assertIn('"module": "daily"', lines[0])

    def test_read_is_newest_first(self):
        self.append(module="daily")
        self.append(module="shortage")
        items = runs.read(path=self.path, limit=10)
        self.assertEqual([i["module"] for i in items], ["shortage", "daily"])

    def test_filter_by_module(self):
        self.append(module="daily")
        self.append(module="reply")
        items = runs.read(path=self.path, module="reply", limit=10)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["module"], "reply")

    def test_keeps_only_latest(self):
        for i in range(8):
            self.append(module="m%d" % i)
        entry = runs.make_entry(module="last", ok=True, elapsed=1.23,
                                files=["a.xlsx"], outputs=["b.xlsx"])
        runs.append(entry, path=self.path, keep=5)
        items = runs.read(path=self.path, limit=50)
        self.assertEqual(len(items), 5)
        self.assertEqual(items[0]["module"], "last")

    def test_no_temp_file_left(self):
        self.append()
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_error_is_truncated(self):
        entry = self.append(ok=False, error="x" * 2000)
        self.assertEqual(len(entry["error"]), 500)

    def test_read_missing_file_returns_empty(self):
        self.assertEqual(runs.read(path=self.path, limit=10), [])


if __name__ == "__main__":
    unittest.main()
