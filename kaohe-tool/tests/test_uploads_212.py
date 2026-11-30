# -*- coding: utf-8 -*-
"""2.1.2 上传审计：文件名/大小/sha256/目录/客户端写入 uploads.jsonl。"""
import hashlib
import json
import os
import shutil
import unittest
from unittest import mock

import support  # noqa: F401
from server import api, config


class UploadAuditTest(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tmp-212-upload")
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir, exist_ok=True)
        self.audit = os.path.join(self.dir, "uploads.jsonl")
        self.patch = mock.patch.object(config, "UPLOADS_PATH", self.audit)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_upload_records_metadata(self):
        cfg = {"workdir": self.dir, "outdir": self.dir}
        body = b"hello-upload"
        res = api.upload(cfg, {"name": "中宇产能表20261130.xlsx", "dir": self.dir},
                         body, client="1.2.3.4")
        self.assertEqual(res.status, 200)
        with open(self.audit, "r", encoding="utf-8") as f:
            lines = [line for line in f if line.strip()]
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual(rec["name"], "中宇产能表20261130.xlsx")
        self.assertEqual(rec["size"], len(body))
        self.assertEqual(rec["sha256"], hashlib.sha256(body).hexdigest())
        self.assertEqual(rec["client"], "1.2.3.4")
        self.assertEqual(rec["dir"], self.dir)

    def test_uploads_index_returns_latest(self):
        cfg = {"workdir": self.dir, "outdir": self.dir}
        for i in range(3):
            api.upload(cfg, {"name": "f%d.xlsx" % i, "dir": self.dir}, b"x%d" % i,
                       client="10.0.0.%d" % i)
        res = api.uploads_index(cfg, {"limit": "2"}, b"")
        data = json.loads(res.body.decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual([x["name"] for x in data["uploads"]], ["f2.xlsx", "f1.xlsx"])


if __name__ == "__main__":
    unittest.main()
