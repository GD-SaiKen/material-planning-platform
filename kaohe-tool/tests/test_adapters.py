# -*- coding: utf-8 -*-
"""引擎中文 JSON -> 前端视图模型。"""
import unittest

import support  # noqa: F401  (把 app/ 放进 sys.path)

from server import adapters

PAYLOAD = {
    "ok": True,
    "新列日期": "2026-11-05",
    "考核日": "2026-11-06",
    "输出": "C:\\out\\中宇产能表20261106.xlsx",
    "_outExists": True,
    "齐料": {
        "注塑": {"当日": 10, "累计": 100, "前一日累计": 90, "提前期": 10, "窗口至": "2026-11-16"},
        "涂装": {"当日": 7, "累计": 70, "提前期": 10, "窗口至": "2026-11-16"},
        "印刷": {"当日": 8, "累计": 80, "提前期": 10, "窗口至": "2026-11-16"},
    },
    "累计落后": {
        "注塑": {"套数": -5, "应完成": 105, "已完成": 100, "截止": "2026-11-16"},
        "涂装": {"套数": -2, "应完成": 72, "已完成": 70, "未完成单数": 3},
        "印刷": {"套数": 0, "应完成": 80, "已完成": 80, "未完成单数": 0},
    },
    "涂印": {
        "涂装": {"当日": 7, "累计": 70},
        "印刷": {"当日": 8, "累计": 80},
    },
    "产出": {
        "SP组装": {"完工": 50, "计划": 60, "达成率": 83.3, "落后": -10, "上班天数": 5},
    },
    "导入天数口径": {
        "排班": "double",
        "明细": {
            "注塑": {"每日目标": 10, "实际导入天数": 9,
                     "应完成(按导入天数)": 90, "导入达成率": 0.5, "日均完成": 11.1},
        },
    },
    "订单明细_新单追加": 2,
    "订单明细_跳过老单": [{"工单": "a"}],
    "组装投产_标记已投": 3,
    "入库日期_涂装": 4,
    "入库日期_印刷": 5,
    "Excel重算": "成功",
    "警告": ["示例警告"],
}


class AdapterTest(unittest.TestCase):
    def setUp(self):
        self.view = adapters.build_view(PAYLOAD, elapsed=12.34, log="line1\nline2")

    def test_meta(self):
        self.assertTrue(self.view["ok"])
        self.assertEqual(self.view["meta"]["newColumnDate"], "2026-11-05")
        self.assertEqual(self.view["meta"]["outputName"], "中宇产能表20261106.xlsx")
        self.assertTrue(self.view["meta"]["outputExists"])
        self.assertEqual(self.view["elapsed"], 12.3)

    def test_splits_front_and_tuyin(self):
        front = [row["name"] for row in self.view["ready"]]
        tuyin = [row["name"] for row in self.view["tuyin"]]
        self.assertEqual(front, ["注塑"])
        self.assertEqual(tuyin, ["涂装", "印刷"])

    def test_ready_row_fields(self):
        row = self.view["ready"][0]
        self.assertEqual(row["today"], 10)
        self.assertEqual(row["cum"], 100)
        self.assertEqual(row["need"], 105)
        self.assertEqual(row["behind"], -5)
        self.assertEqual(row["windowEnd"], "2026-11-16")
        self.assertEqual(row["importDays"], 9)
        self.assertEqual(row["importRate"], 50.0)

    def test_tuyin_uses_tuyin_today(self):
        row = self.view["tuyin"][0]
        self.assertEqual(row["today"], 7)
        self.assertEqual(row["cum"], 70)
        self.assertEqual(row["openOrders"], 3)

    def test_tuyin_rows_are_taken_from_tuyin_map(self):
        # 真实引擎的「齐料」只有 6 个前工序，涂装 / 印刷 单独放在「涂印」里。
        payload = {
            "ok": True,
            "齐料": {"注塑": {"当日": 1, "累计": 2}},
            "累计落后": {"涂装": {"套数": -2, "应完成": 72, "已完成": 70, "未完成单数": 3}},
            "涂印": {"涂装": {"当日": 7, "累计": 70}},
            "导入天数口径": {},
        }
        view = adapters.build_view(payload, 0, "")
        self.assertEqual([r["name"] for r in view["ready"]], ["注塑"])
        self.assertEqual([r["name"] for r in view["tuyin"]], ["涂装"])
        row = view["tuyin"][0]
        self.assertEqual(row["today"], 7)
        self.assertEqual(row["cum"], 70)
        self.assertEqual(row["openOrders"], 3)
        self.assertEqual(view["summary"]["frontToday"], 1)

    def test_summary(self):
        summary = self.view["summary"]
        self.assertEqual(summary["frontToday"], 10)
        self.assertEqual(summary["frontBehind"], -5)
        self.assertEqual(summary["outputDone"], 50)
        self.assertEqual(summary["outputPlan"], 60)
        self.assertEqual(summary["outputRate"], 83.3)

    def test_sync(self):
        sync = self.view["sync"]
        self.assertEqual(sync["appended"], 2)
        self.assertEqual(sync["skippedOld"], 1)
        self.assertEqual(sync["marked"], 3)
        self.assertEqual(sync["recalc"], "成功")

    def test_warnings_and_log(self):
        self.assertEqual(self.view["warnings"], ["示例警告"])
        self.assertTrue(self.view["log"].endswith("line2"))

    def test_skipped(self):
        view = adapters.build_view({"ok": True, "skipped": True, "输出": "C:\\out\\a.xlsx",
                                    "reason": "已存在"}, 0, "")
        self.assertTrue(view["skipped"])
        self.assertEqual(view["summary"]["outputDone"], 0)
        self.assertEqual(view["reason"], "已存在")

    def test_missing_values_become_none(self):
        view = adapters.build_view({"ok": True, "齐料": {"注塑": {"当日": None}},
                                    "累计落后": {}, "产出": {}, "涂印": {}}, 0, "")
        row = view["ready"][0]
        self.assertIsNone(row["today"])
        self.assertIsNone(row["behind"])
        self.assertIsNone(row["importRate"])


if __name__ == "__main__":
    unittest.main()
