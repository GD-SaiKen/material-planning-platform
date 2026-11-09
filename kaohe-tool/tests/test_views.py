# -*- coding: utf-8 -*-
"""适配器：引擎 JSON -> 统一视图（不依赖真实引擎）。"""
import unittest

import support  # noqa: F401  (把 app/ 放进 sys.path)

from server import module_views


class ReplyViewTest(unittest.TestCase):
    def payload(self, **facts):
        base = {"unmatched": 3, "unpaired": 5, "written": 120, "blocks": 11}
        base.update(facts)
        return {
            "ok": True,
            "engine": "reply",
            "kpis": [{"label": "写入单元格", "value": 120}],
            "facts": base,
            "tables": [{"id": "by_person", "title": "按采购员写入",
                        "columns": [{"key": "person", "label": "采购员"}],
                        "rows": [{"person": "朱金花"}], "total": 1}],
            "warnings": [],
            "outputs": [{"name": "QLBG按人员RENA - 欠料20261107.xlsx", "size": 1024}],
        }

    def test_title_and_outputs(self):
        view = module_views.build("reply", self.payload(), elapsed=2.5)
        self.assertEqual(view["module"], "reply")
        self.assertEqual(view["title"], "采购欠料回复")
        self.assertEqual(view["outputs"][0]["name"], "QLBG按人员RENA - 欠料20261107.xlsx")
        self.assertIn("module=reply", view["outputs"][0]["url"])
        self.assertEqual(view["elapsed"], 2.5)

    def test_warns_on_unpaired_and_unmatched(self):
        view = module_views.build("reply", self.payload())
        texts = [w["text"] for w in view["warnings"]]
        self.assertTrue(any("欠料信息为空却有回复" in t for t in texts), texts)
        self.assertTrue(any("找不到" in t for t in texts), texts)

    def test_quiet_when_zero(self):
        view = module_views.build("reply", self.payload(unpaired=0, unmatched=0))
        self.assertEqual(view["warnings"], [])


class NoReplyViewTest(unittest.TestCase):
    def payload(self, abn=45, over=13, total=522, no_reply=None):
        return {
            "ok": True, "engine": "no_reply",
            "kpis": [{"label": "欠回复合计",
                      "value": no_reply if no_reply is not None else abn + over}],
            "facts": {"total": total, "abn": abn, "over": over,
                      "no_reply": no_reply if no_reply is not None else abn + over,
                      "detail_rows": abn + over},
            "tables": [], "warnings": [], "outputs": [],
        }

    def test_title(self):
        view = module_views.build("no-reply", self.payload())
        self.assertEqual(view["title"], "每日欠回复")

    def test_consistency_holds_silently(self):
        view = module_views.build("no-reply", self.payload())
        errors = [w for w in view["warnings"] if w["level"] == "error"]
        self.assertEqual(errors, [])
        self.assertTrue(any(w["level"] == "info" for w in view["warnings"]))

    def test_consistency_break_is_reported(self):
        view = module_views.build("no-reply", self.payload(no_reply=99))
        self.assertTrue(any("对不上" in w["text"] for w in view["warnings"]))


class ShortageViewTest(unittest.TestCase):
    def payload(self, failed=0, paint=121, assembly=42, overlap=2):
        return {
            "ok": True, "engine": "shortage",
            "kpis": [{"label": "涂装料号", "value": paint}],
            "facts": {"paint": paint, "assembly": assembly,
                      "overlap": overlap, "failed": failed},
            "tables": [{"id": "paint", "title": "欠涂装毛胚", "columns": [], "rows": []}],
            "warnings": [], "outputs": [{"name": "欠料分析_涂装与组装分开_20261106_120000.xlsx"}],
        }

    def test_title(self):
        view = module_views.build("shortage", self.payload())
        self.assertEqual(view["title"], "前车间欠料分析")

    def test_parse_failure_blocks_quiet_delivery(self):
        view = module_views.build("shortage", self.payload(failed=2))
        self.assertTrue(any(w["level"] == "error" for w in view["warnings"]))

    def test_overlap_is_flagged(self):
        view = module_views.build("shortage", self.payload(overlap=2))
        self.assertTrue(any("两边都出现" in w["text"] for w in view["warnings"]))


class MonthPlanViewTest(unittest.TestCase):
    def payload(self, platform="linux", total_warnings=0):
        return {
            "ok": True, "engine": "month_plan",
            "kpis": [{"label": "BC 投产改动", "value": 24}],
            "facts": {"conflicts": 7, "dropped": 6, "over": 2,
                      "total_warnings": total_warnings, "platform": platform},
            "tables": [], "warnings": [],
            "outputs": [{"name": "LP2026年10月计划_更新.xlsx"},
                        {"name": "BC 2026年10月计划_更新.xlsx"}],
        }

    def test_lists_two_outputs(self):
        view = module_views.build("month-plan", self.payload())
        self.assertEqual(len(view["outputs"]), 2)

    def test_warns_about_formula_cache_on_linux(self):
        view = module_views.build("month-plan", self.payload(platform="linux"))
        self.assertTrue(any("Excel" in w["text"] and "重算" in w["text"]
                            for w in view["warnings"]))

    def test_no_cache_warning_on_windows(self):
        view = module_views.build("month-plan", self.payload(platform="win32"))
        self.assertFalse(any("打开后重算" in w["text"] for w in view["warnings"]))

    def test_total_formula_gap_is_reported(self):
        view = module_views.build("month-plan", self.payload(total_warnings=1))
        self.assertTrue(any("总计" in w["text"] for w in view["warnings"]))


if __name__ == "__main__":
    unittest.main()
