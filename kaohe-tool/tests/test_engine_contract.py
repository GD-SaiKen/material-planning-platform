# -*- coding: utf-8 -*-
"""引擎契约：参数透传、结果文件、超时、非零退出、产物越界。"""
import os
import unittest

import support

from server import config, runner


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old_root = config.MODULE_ROOT
        config.MODULE_ROOT = os.path.join(support.ROOT, "tests", "fake_engines")

    @classmethod
    def tearDownClass(cls):
        config.MODULE_ROOT = cls._old_root

    def setUp(self):
        self.tmp = support.TempDir()
        root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.workdir = os.path.join(root, "inbox")
        self.outdir = os.path.join(root, "output")
        os.makedirs(self.workdir)
        os.makedirs(self.outdir)
        support.make_workbook(os.path.join(self.workdir, "注塑件欠料跟进20261106.xlsx"))
        self.cfg = {"workdir": self.workdir, "outdir": self.outdir}

    def spec(self, engine="echo"):
        return {"engine": engine, "output_dir": "shortage",
                "slots": [{"key": "injection_shortage", "label": "注塑件欠料跟进",
                           "patterns": (r"^注塑件欠料跟进",)}]}

    def files(self):
        return {"injection_shortage": os.path.join(self.workdir,
                                                   "注塑件欠料跟进20261106.xlsx")}

    def run_echo(self, options=None, timeout=30):
        return runner.run_module(self.cfg, self.spec(), self.files(),
                                 options or {}, timeout=timeout)

    def test_missing_required_slot_is_reported(self):
        result, _log, _elapsed = runner.run_module(self.cfg, self.spec(), {}, {}, timeout=30)
        self.assertFalse(result["ok"])
        self.assertIn("注塑件欠料跟进", result["error"])

    def test_echo_receives_files_and_options(self):
        result, _log, _elapsed = self.run_echo({"date": "2026-11-06", "dry": False})
        self.assertTrue(result["ok"], result)
        echo = result["echo"]
        self.assertEqual(echo["files"]["injection_shortage"],
                         os.path.join(self.workdir, "注塑件欠料跟进20261106.xlsx"))
        self.assertEqual(echo["options"], {"date": "2026-11-06", "dry": False})
        self.assertTrue(echo["inbox"].endswith("inbox"))

    def test_outputs_are_resolved_and_scoped(self):
        result, _log, _elapsed = self.run_echo({"scenario": "outputs"})
        names = [o["name"] for o in result["outputs"]]
        self.assertIn("ok.xlsx", names)
        dropped = [w["text"] for w in result["warnings"]]
        self.assertTrue(any("越界" in text for text in dropped), dropped)

    def test_nonzero_exit_is_error(self):
        result, _log, _elapsed = self.run_echo({"scenario": "fail"})
        self.assertFalse(result["ok"])
        self.assertIn("退出码", result["error"])

    def test_missing_result_file_is_error(self):
        result, _log, _elapsed = self.run_echo({"scenario": "noresult"})
        self.assertFalse(result["ok"])
        self.assertIn("结果", result["error"])

    def test_timeout_is_error(self):
        result, _log, _elapsed = self.run_echo({"scenario": "hang"}, timeout=1)
        self.assertFalse(result["ok"])
        self.assertIn("超时", result["error"])


if __name__ == "__main__":
    unittest.main()
