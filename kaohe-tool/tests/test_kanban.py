# -*- coding: utf-8 -*-
"""日欠料看板：模块注册、槽位解析、参数校验、视图适配。"""
import os
import unittest

import support

from server import module_views, modules


class KanbanRegistryTest(unittest.TestCase):
    def test_registered_after_reply(self):
        keys = [m["key"] for m in modules.public_list()]
        self.assertEqual(keys[-1], "kanban")
        self.assertEqual(modules.get("kanban")["group"], "欠料")
        self.assertTrue(modules.engine_installed(modules.get("kanban")))

    def test_slot_is_optional_free(self):
        # 看板只吃一份 QLBG 欠料表，且必须带人员区（RENA 命名）
        slots = modules.get("kanban")["slots"]
        self.assertEqual([s["key"] for s in slots], ["qlbg"])

    def test_validate_options(self):
        cleaned, error = modules.validate_options(
            "kanban", {"date": "2026-11-25", "force": True})
        self.assertIsNone(error)
        self.assertEqual(cleaned["date"], "2026-11-25")
        self.assertTrue(cleaned["force"])

        _, error = modules.validate_options("kanban", {"date": "2026/11/25"})
        self.assertIsNotNone(error)
        _, error = modules.validate_options("kanban", {"nope": 1})
        self.assertIsNotNone(error)


class KanbanResolveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        self.root = self.tmp.__enter__()
        self.addCleanup(lambda: self.tmp.__exit__(None, None, None))
        self.inbox = os.path.join(self.root, "inbox")
        os.makedirs(self.inbox)
        for name in (
            "QLBG按人员RENA - 欠料20261124.xlsx",
            "QLBG按人员RENA - 欠料20261125.xlsx",
            "QLBG按人员不欠料工单11-25.xlsx",
        ):
            support.make_workbook(os.path.join(self.inbox, name))

    def test_picks_latest_shortage_table_and_ignores_no_shortage_attachment(self):
        data = modules.resolve("kanban", self.inbox)
        self.assertEqual(os.path.basename(data["picked"]["qlbg"]),
                         "QLBG按人员RENA - 欠料20261125.xlsx")
        self.assertTrue(data["ready"])


class KanbanViewTest(unittest.TestCase):
    def test_passes_counts_and_already_synced_hint(self):
        view = module_views.build("kanban", {
            "ok": True,
            "kpis": [{"label": "工单数", "value": 290}],
            "facts": {"orders": 290, "lines": 1530, "already": True},
            "tables": [],
            "warnings": [],
            "outputs": [],
        })
        self.assertTrue(view["ok"])
        self.assertEqual(view["facts"]["orders"], 290)
        self.assertTrue(any("一致" in w["text"] for w in view["warnings"]))

    def test_zero_lines_is_flagged(self):
        view = module_views.build("kanban", {
            "ok": True,
            "facts": {"orders": 120, "lines": 0},
            "warnings": [],
            "outputs": [],
        })
        self.assertTrue(any(w["level"] == "error" for w in view["warnings"]))


if __name__ == "__main__":
    unittest.main()
