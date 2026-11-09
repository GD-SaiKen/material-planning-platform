# -*- coding: utf-8 -*-
"""模块注册表：清单、槽位解析、参数校验、文件用途。"""
import os
import unittest

import support

from server import modules


class RegistryTest(unittest.TestCase):
    def test_five_business_modules_in_order(self):
        keys = [m["key"] for m in modules.public_list()]
        self.assertEqual(keys, ["daily", "month-plan", "shortage", "reply", "no-reply"])

    def test_labels_and_groups(self):
        labels = {m["key"]: (m["label"], m["group"], m["route"]) for m in modules.public_list()}
        self.assertEqual(labels["daily"], ("每日产能更新", "计划", "#/daily"))
        self.assertEqual(labels["month-plan"][:2], ("月计划回填", "计划"))
        self.assertEqual(labels["shortage"][:2], ("前车间欠料分析", "欠料"))
        self.assertEqual(labels["reply"][:2], ("采购欠料回复", "欠料"))
        self.assertEqual(labels["no-reply"][:2], ("每日欠回复", "欠料"))

    def test_unknown_module_returns_none(self):
        self.assertIsNone(modules.get("nope"))

    def test_daily_is_engine_installed(self):
        self.assertTrue(modules.engine_installed(modules.get("daily")))


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        self.root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.inbox = os.path.join(self.root, "inbox")
        os.makedirs(self.inbox)
        for name in (
            "中宇产能表20261105.xlsx",
            "QLBG按人员RENA - 欠料20261105.xlsx",
            "齐套涂印V2 - 邮件.xlsx",
            "MES.xlsx",
            "LP2026年10月计划.xlsx",
            "BC 2026年10月计划.xlsx",
            "注塑件欠料跟进20261106.xlsx",
            "采购欠料日回复20261106.xlsx",
            "~$中宇产能表20261105.xlsx",
        ):
            support.make_workbook(os.path.join(self.inbox, name))

    def test_month_plan_slots(self):
        data = modules.resolve("month-plan", self.inbox)
        self.assertEqual(os.path.basename(data["picked"]["lp_plan"]), "LP2026年10月计划.xlsx")
        self.assertEqual(os.path.basename(data["picked"]["bc_plan"]), "BC 2026年10月计划.xlsx")
        self.assertEqual(os.path.basename(data["picked"]["mes"]), "MES.xlsx")
        self.assertTrue(data["ready"])

    def test_shortage_slot_ignores_temp_files(self):
        data = modules.resolve("shortage", self.inbox)
        names = [item["name"] for item in data["candidates"]["injection_shortage"]]
        self.assertEqual(names, ["注塑件欠料跟进20261106.xlsx"])

    def test_reply_slots_pick_ledger_and_qlbg(self):
        data = modules.resolve("reply", self.inbox)
        self.assertEqual(os.path.basename(data["picked"]["purchase_ledger"]),
                         "采购欠料日回复20261106.xlsx")
        self.assertEqual(os.path.basename(data["picked"]["qlbg_base"]),
                         "QLBG按人员RENA - 欠料20261105.xlsx")

    def test_newest_wins_when_two_versions(self):
        support.make_workbook(os.path.join(self.inbox, "采购欠料日回复20261107.xlsx"))
        data = modules.resolve("no-reply", self.inbox)
        self.assertEqual(os.path.basename(data["picked"]["purchase_ledger"]),
                         "采购欠料日回复20261107.xlsx")

    def test_missing_slot_marks_not_ready(self):
        os.remove(os.path.join(self.inbox, "BC 2026年10月计划.xlsx"))
        data = modules.resolve("month-plan", self.inbox)
        self.assertFalse(data["ready"])
        self.assertEqual([s["key"] for s in data["slots"] if not s["ready"]], ["bc_plan"])


class OptionsTest(unittest.TestCase):
    def test_month_plan_rejects_bad_month(self):
        cleaned, error = modules.validate_options("month-plan", {"ym": "2026-13"})
        self.assertIsNone(cleaned)
        self.assertIn("年月", error)

    def test_month_plan_accepts_good_month(self):
        cleaned, error = modules.validate_options("month-plan",
                                                  {"ym": "2026-10", "skip_summary": True})
        self.assertIsNone(error)
        self.assertEqual(cleaned["ym"], "2026-10")
        self.assertTrue(cleaned["skip_summary"])

    def test_unknown_option_is_rejected(self):
        cleaned, error = modules.validate_options("shortage", {"rm_rf": "yes"})
        self.assertIsNone(cleaned)
        self.assertIn("不支持", error)


class UsageTest(unittest.TestCase):
    def test_usage_maps_files_to_modules(self):
        with support.TempDir() as root:
            inbox = os.path.join(root, "inbox")
            os.makedirs(inbox)
            support.make_workbook(os.path.join(inbox, "中宇产能表20261105.xlsx"))
            support.make_workbook(os.path.join(inbox, "LP2026年10月计划.xlsx"))
            support.make_workbook(os.path.join(inbox, "采购欠料日回复20261106.xlsx"))

            rows = modules.usage(inbox)
            by_name = {r["name"]: r for r in rows}
            self.assertEqual([u["module"] for u in by_name["中宇产能表20261105.xlsx"]["usedBy"]],
                             ["daily"])
            self.assertEqual([u["slot"] for u in by_name["LP2026年10月计划.xlsx"]["usedBy"]],
                             ["lp_plan"])
            self.assertEqual(
                sorted(u["module"] for u in by_name["采购欠料日回复20261106.xlsx"]["usedBy"]),
                ["no-reply", "reply"])


if __name__ == "__main__":
    unittest.main()
