# -*- coding: utf-8 -*-
"""2.0 模块接口契约：modules / state / sources / download / run / preview / runs。"""
import json
import os
import unittest

import support

from server import api, config, modules, runs


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.workdir = os.path.join(root, "inbox")
        self.outdir = os.path.join(root, "output")
        os.makedirs(self.workdir)
        os.makedirs(self.outdir)
        for name in (
            "中宇产能表20261105.xlsx",
            "QLBG按人员RENA - 欠料20261105.xlsx",
            "齐套涂印V2 - 邮件.xlsx",
            "MES.xlsx",
            "LP2026年10月计划.xlsx",
            "BC 2026年10月计划.xlsx",
            "注塑件欠料跟进20261106.xlsx",
            "采购欠料日回复20261106.xlsx",
        ):
            support.make_workbook(os.path.join(self.workdir, name))
        self.cfg = {"workdir": self.workdir, "outdir": self.outdir}

        # 测试不得污染仓库里的 data/config.json 与 data/runs.jsonl
        self._old_config_path = config.CONFIG_PATH
        config.CONFIG_PATH = os.path.join(self.outdir, "config.json")
        self.addCleanup(lambda: setattr(config, "CONFIG_PATH", self._old_config_path))
        self._old_runs = config.RUNS_PATH
        config.RUNS_PATH = os.path.join(self.outdir, "runs.jsonl")
        self.addCleanup(lambda: setattr(config, "RUNS_PATH", self._old_runs))

    def call(self, fn, **query):
        return json.loads(fn(self.cfg, query, b"").body.decode("utf-8"))


class ModulesEndpointTest(_Base):
    def test_lists_four_modules(self):
        data = self.call(api.modules_index)
        self.assertTrue(data["ok"])
        self.assertEqual([m["key"] for m in data["modules"]],
                         ["daily", "month-plan", "shortage", "reply", "kanban"])

    def test_engine_ready_flag_reflects_disk(self):
        data = self.call(api.modules_index)
        by_key = {m["key"]: m for m in data["modules"]}
        self.assertTrue(by_key["daily"]["ready"])
        self.assertEqual(by_key["shortage"]["ready"],
                         modules.engine_installed(modules.get("shortage")))


class StateEndpointTest(_Base):
    def test_daily_state_keeps_legacy_shape(self):
        data = self.call(api.state)
        self.assertEqual(data["readyCount"], 4)
        self.assertEqual(data["outputName"], "中宇产能表20261106.xlsx")
        self.assertIn("slots", data)

    def test_module_state_has_module_fields(self):
        data = self.call(api.state, module="month-plan")
        self.assertEqual(data["module"], "month-plan")
        self.assertEqual(data["label"], "月计划回填")
        self.assertTrue(data["ready"])
        self.assertEqual(data["readyTotal"], 3)
        self.assertIsInstance(data["engineReady"], bool)
        self.assertEqual(os.path.basename(data["picked"]["lp_plan"]), "LP2026年10月计划.xlsx")

    def test_unknown_module_is_400(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.state(self.cfg, {"module": "nope"}, b"")
        self.assertEqual(ctx.exception.status, 400)

    def test_scan_module_switches_workdir(self):
        other = os.path.join(self.workdir, "..", "inbox2")
        os.makedirs(other)
        support.make_workbook(os.path.join(other, "注塑件欠料跟进20261107.xlsx"))
        data = self.call(api.scan, dir=os.path.abspath(other), module="shortage")
        self.assertEqual(data["dir"], os.path.abspath(other))
        self.assertEqual(os.path.basename(data["picked"]["injection_shortage"]),
                         "注塑件欠料跟进20261107.xlsx")


class SourcesEndpointTest(_Base):
    def test_lists_files_with_usage(self):
        data = self.call(api.sources_index)
        self.assertTrue(data["ok"])
        names = [f["name"] for f in data["files"]]
        self.assertIn("MES.xlsx", names)
        mes = [f for f in data["files"] if f["name"] == "MES.xlsx"][0]
        self.assertEqual(sorted(u["module"] for u in mes["usedBy"]), ["daily", "month-plan", "reply"])
        self.assertEqual(data["dir"], self.workdir)

    def test_upload_rejects_unknown_module(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.upload(self.cfg, {"name": "a.xlsx", "module": "nope"}, b"PK")
        self.assertEqual(ctx.exception.status, 400)


class DownloadScopeTest(_Base):
    def test_daily_download_still_works(self):
        with open(os.path.join(self.outdir, "out.xlsx"), "wb") as f:
            f.write(b"daily")
        resp = api.download(self.cfg, {"name": "out.xlsx"}, b"")
        self.assertEqual(resp.filename, "out.xlsx")

    def test_module_download_is_scoped_to_subdir(self):
        sub = os.path.join(self.outdir, "reply")
        os.makedirs(sub)
        with open(os.path.join(sub, "QLBG按人员RENA - 欠料20261107.xlsx"), "wb") as f:
            f.write(b"reply")
        resp = api.download(self.cfg, {"module": "reply",
                                       "name": "QLBG按人员RENA - 欠料20261107.xlsx"}, b"")
        self.assertTrue(resp.path.endswith("QLBG按人员RENA - 欠料20261107.xlsx"))

    def test_module_download_cannot_escape_its_subdir(self):
        with open(os.path.join(self.outdir, "out.xlsx"), "wb") as f:
            f.write(b"daily")
        with self.assertRaises(api.ApiError) as ctx:
            api.download(self.cfg, {"module": "reply", "name": "../out.xlsx"}, b"")
        self.assertEqual(ctx.exception.status, 403)

    def test_unknown_module_download_is_400(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.download(self.cfg, {"module": "nope", "name": "x.xlsx"}, b"")
        self.assertEqual(ctx.exception.status, 400)


class RunDispatchTest(_Base):
    @classmethod
    def setUpClass(cls):
        cls._old_root = config.MODULE_ROOT
        config.MODULE_ROOT = os.path.join(support.ROOT, "tests", "fake_engines")

    @classmethod
    def tearDownClass(cls):
        config.MODULE_ROOT = cls._old_root

    def post(self, body):
        raw = json.dumps(body).encode("utf-8")
        return json.loads(api.run(self.cfg, {}, raw).body.decode("utf-8"))

    def test_daily_payload_still_works(self):
        data = self.post({"files": {}, "options": {}})
        self.assertFalse(data["ok"])
        self.assertIn("底稿", data["error"])

    def test_engine_missing_is_501(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.run(self.cfg, {}, json.dumps({"module": "reply"}).encode("utf-8"))
        self.assertEqual(ctx.exception.status, 501)

    def test_unknown_module_is_400(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.run(self.cfg, {}, json.dumps({"module": "nope"}).encode("utf-8"))
        self.assertEqual(ctx.exception.status, 400)

    def test_bad_option_is_400(self):
        spec = modules.get("shortage")
        old = spec["engine"]
        spec["engine"] = "echo"
        self.addCleanup(lambda: spec.__setitem__("engine", old))

        with self.assertRaises(api.ApiError) as ctx:
            api.run(self.cfg, {}, json.dumps({"module": "shortage",
                                              "options": {"rm_rf": "1"}}).encode("utf-8"))
        self.assertEqual(ctx.exception.status, 400)

    def test_preview_is_501_when_module_does_not_support(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.preview(self.cfg, {}, json.dumps({"module": "shortage"}).encode("utf-8"))
        self.assertEqual(ctx.exception.status, 501)

    def test_runs_endpoint_returns_entries(self):
        runs.append({"time": "2026-11-07 10:00:00", "module": "shortage", "ok": True})
        data = self.call(api.runs_index, module="shortage", limit="10")
        self.assertEqual(len(data["runs"]), 1)


if __name__ == "__main__":
    unittest.main()
