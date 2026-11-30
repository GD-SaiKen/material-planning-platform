# -*- coding: utf-8 -*-
"""2.1.1 日考核修复：日格黄/红底纹 + 公式缓存回填。

覆盖三件事：
  · fill_by_target 的口径（≥ 目标黄、< 目标红、无值不动）；
  · backfill_day_fills 只补「有数值且无实心底色」的部门格；
  · 纯 Python 求值 + 把 <v> 写回 xlsx，保证不重算的查看器也能看到历史值。
"""
import os
import shutil
import unittest
import uuid

import support  # noqa: F401  (把 app/ 放进 sys.path)
import openpyxl

import build_capacity as engine

_TMP_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tmp-211")


def _tmp_xlsx(name="x.xlsx"):
    # 不用 tempfile.mkdtemp：它建 0o700 的目录，Windows 沙箱下会 deny 后续写入
    d = os.path.join(_TMP_ROOT, "t-" + uuid.uuid4().hex)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def tearDownModule():
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


class FillTest(unittest.TestCase):
    def test_fill_by_target(self):
        ws = openpyxl.Workbook().active
        ok = ws["A1"]
        ng = ws["A2"]
        blank = ws["A3"]
        self.assertTrue(engine.fill_by_target(ok, 120, 100))
        self.assertTrue(engine.fill_by_target(ng, 80, 100))
        self.assertFalse(engine.fill_by_target(blank, None, 100))
        self.assertEqual(ok.fill.fgColor.rgb, "FFFFFF00")
        self.assertEqual(ng.fill.fgColor.rgb, "FFFF0000")
        self.assertIsNone(blank.fill.patternType)

    def test_equal_target_is_yellow(self):
        ws = openpyxl.Workbook().active
        c = ws["A1"]
        engine.fill_by_target(c, 100, 100)
        self.assertEqual(c.fill.fgColor.rgb, "FFFFFF00")

    def test_backfill_only_missing(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "日考核"
        ws["A2"] = "注塑"
        ws["B2"] = "配套数量"
        ws["D2"] = 100
        ws["E2"] = 120       # 没底色 → 黄
        ws["F2"] = 80        # 没底色 → 红
        ws["G2"] = 130       # 已有底色 → 不动
        engine.fill_by_target(ws["G2"], 130, 100)
        # 非部门行（B 列不是配套/产出数量）即使有数也不补
        ws["A3"] = "前期累计"
        ws["B3"] = 5095
        ws["D3"] = 15408
        ws["E3"] = 5095
        kb_v = openpyxl.load_workbook(_save(wb), data_only=True)["日考核"]
        blocks = [{"header": 1, "rows": {"注塑": 2}, "kind": "ready"}]
        n = engine.backfill_day_fills(ws, kb_v, blocks)
        self.assertEqual(n, 2)
        self.assertEqual(ws["E2"].fill.fgColor.rgb, "FFFFFF00")
        self.assertEqual(ws["F2"].fill.fgColor.rgb, "FFFF0000")
        self.assertEqual(ws["G2"].fill.fgColor.rgb, "FFFFFF00")
        self.assertIsNone(ws["E3"].fill.patternType)


class FormulaCacheTest(unittest.TestCase):
    def test_evaluator_arithmetic(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "日考核"
        ws["A1"] = 2
        ws["A2"] = 3
        ws["B1"] = "=A1+A2*2"
        ws["B2"] = "=SUM(A1:A2)"
        ws["B3"] = "=B1/4"
        vals = engine._FormulaEvaluator(ws).all_formulas()
        self.assertEqual(vals["B1"], 8)
        self.assertEqual(vals["B2"], 5)
        self.assertEqual(vals["B3"], 2)

    def test_inject_roundtrip(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "日考核"
        ws["A1"] = 2
        ws["A2"] = 3
        ws["B1"] = "=A1+A2"
        ws["B2"] = "=SUM(A1:A2)"
        ws["C1"] = "=B1/0"
        path = _save(wb)

        wb2 = openpyxl.load_workbook(path, data_only=False)
        n = engine.inject_formula_caches(path, wb2, "日考核")
        self.assertEqual(n, 3)

        wv = openpyxl.load_workbook(path, data_only=True)["日考核"]
        self.assertEqual(wv["B1"].value, 5)
        self.assertEqual(wv["B2"].value, 5)
        self.assertEqual(wv["C1"].value, "#DIV/0!")
        # 公式本身必须保留
        wf = openpyxl.load_workbook(path, data_only=False)["日考核"]
        self.assertEqual(wf["B1"].value, "=A1+A2")


def _save(wb):
    p = _tmp_xlsx()
    wb.save(p)
    return p


if __name__ == "__main__":
    unittest.main()
