# -*- coding: utf-8 -*-
"""config.json 的跨环境路径处理。

Docker 容器写的是 /app/data/inbox；同一份 data/config.json 被 Windows 源码运行时，
不能把 /app 解成 C:\\app。这里锁住回退与相对路径行为。
"""
import json
import os
import tempfile
import unittest

import support

from server import config


class ConfigPathTest(unittest.TestCase):
    def write(self, data):
        fd, path = tempfile.mkstemp(prefix="hlh-config-", suffix=".json")
        os.close(fd)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        return path

    def test_container_absolute_path_falls_back(self):
        path = self.write({"workdir": "/app/data/inbox", "outdir": "/app/data/output"})
        cfg = config.load_config(path)
        self.assertEqual(cfg["workdir"], config.DEFAULT_WORKDIR)
        self.assertEqual(cfg["outdir"], config.DEFAULT_OUTDIR)

    def test_relative_path_resolves_against_base(self):
        os.makedirs(config.DEFAULT_WORKDIR, exist_ok=True)
        path = self.write({"workdir": "data/inbox", "outdir": "data/output"})
        cfg = config.load_config(path)
        self.assertEqual(cfg["workdir"], os.path.join(config.BASE_DIR, "data", "inbox"))

    def test_save_stores_relative_when_inside_base(self):
        fd, path = tempfile.mkstemp(prefix="hlh-config-", suffix=".json")
        os.close(fd)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        config.save_config({
            "workdir": os.path.join(config.BASE_DIR, "data", "inbox"),
            "outdir": os.path.join(config.BASE_DIR, "data", "output"),
        }, path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["workdir"], "data/inbox")
        self.assertEqual(data["outdir"], "data/output")


class PlatformPathTest(unittest.TestCase):
    def test_name_and_version(self):
        self.assertEqual(config.APP_NAME, "物控计划平台")
        self.assertEqual(config.VERSION, "2.0.0")

    def test_state_and_runs_paths_live_under_data(self):
        self.assertEqual(config.STATE_DIR, os.path.join(config.DATA_DIR, "state"))
        self.assertEqual(config.RUNS_PATH, os.path.join(config.DATA_DIR, "runs.jsonl"))
        self.assertEqual(config.MODULE_ROOT, os.path.join(config.BASE_DIR, "app", "engines"))

    def test_ensure_dirs_creates_state_dir(self):
        with support.TempDir() as root:
            cfg = {"workdir": os.path.join(root, "inbox"),
                   "outdir": os.path.join(root, "output")}
            config.ensure_dirs(cfg)
            self.assertTrue(os.path.isdir(cfg["workdir"]))
            self.assertTrue(os.path.isdir(cfg["outdir"]))


if __name__ == "__main__":
    unittest.main()
