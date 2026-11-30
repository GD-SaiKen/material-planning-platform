# -*- coding: utf-8 -*-
"""2.1.2 追平断档：底稿日期 -> 缺列日期 -> 逐日调用引擎。"""
import datetime
import os
import time
import unittest
from unittest import mock

import support  # noqa: F401
from server import runner


class CatchupDateTest(unittest.TestCase):
    def test_master_last_day(self):
        self.assertEqual(runner._master_last_day("中宇产能表20261127.xlsx"),
                         datetime.date(2026, 11, 26))
        self.assertIsNone(runner._master_last_day("没有日期.xlsx"))

    def test_catchup_days(self):
        days = runner._catchup_days("中宇产能表20261127.xlsx",
                                    today=datetime.date(2026, 11, 30))
        self.assertEqual([d.isoformat() for d in days],
                         ["2026-11-27", "2026-11-28", "2026-11-29"])

    def test_no_gap(self):
        self.assertEqual(runner._catchup_days("中宇产能表20261130.xlsx",
                                              today=datetime.date(2026, 11, 30)), [])

    def test_output_name_is_target(self):
        self.assertEqual(runner._out_name_for_day(datetime.date(2026, 11, 29)),
                         "中宇产能表20261130.xlsx")

    def test_build_command_day_sets_output(self):
        cfg = {"workdir": "inbox", "outdir": "out"}
        args, out = runner.build_command(
            cfg, {"master": "中宇产能表20261127.xlsx"}, {"day": "2026-11-29"})
        self.assertIn("--day", args)
        self.assertIn("2026-11-29", args)
        self.assertTrue(out.endswith("中宇产能表20261130.xlsx"))


class CatchupChainTest(unittest.TestCase):
    def test_chain_uses_previous_output_as_master(self):
        cfg = {"workdir": "inbox", "outdir": "out"}
        calls = []

        def fake_run_once(cfg2, files, options, timeout):
            calls.append((os.path.basename(files["master"]),
                          options["day"], options["out_name"]))
            out = os.path.join(cfg2["outdir"], options["out_name"])
            return {"ok": True, "输出": out}, "", out, 0.0

        days = [datetime.date(2026, 11, d) for d in (27, 28, 29)]
        with mock.patch.object(runner, "_run_once", fake_run_once):
            payload, log, elapsed = runner._run_catchup(
                cfg, {"master": "中宇产能表20261127.xlsx"}, {},
                days, 1800, time.time())

        self.assertTrue(payload["ok"])
        self.assertEqual([c[1] for c in calls],
                         ["2026-11-27", "2026-11-28", "2026-11-29"])
        self.assertEqual(calls[0][0], "中宇产能表20261127.xlsx")
        self.assertEqual(calls[1][0], calls[0][2])
        self.assertEqual(calls[2][0], calls[1][2])
        self.assertEqual(os.path.basename(payload["追平"]["最终产物"]), calls[-1][2])
        self.assertIn("已追平断档", payload["警告"][-1])

    def test_failure_stops_chain(self):
        cfg = {"workdir": "inbox", "outdir": "out"}
        calls = []

        def fake_run_once(cfg2, files, options, timeout):
            calls.append(options["day"])
            if len(calls) == 2:
                return {"ok": False, "error": "坏数据"}, "", "", 0.0
            out = os.path.join(cfg2["outdir"], options["out_name"])
            return {"ok": True, "输出": out}, "", out, 0.0

        days = [datetime.date(2026, 11, d) for d in (27, 28, 29)]
        with mock.patch.object(runner, "_run_once", fake_run_once):
            payload, _log, _elapsed = runner._run_catchup(
                cfg, {"master": "中宇产能表20261127.xlsx"}, {},
                days, 1800, time.time())
        self.assertFalse(payload["ok"])
        self.assertIn("追平 2026-11-28 失败", payload["error"])
        self.assertEqual(calls, ["2026-11-27", "2026-11-28"])


if __name__ == "__main__":
    unittest.main()
