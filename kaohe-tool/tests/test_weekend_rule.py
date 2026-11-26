# -*- coding: utf-8 -*-
"""2026-11-09 定稿的周末列口径：排班映射与「导入日覆盖」。

口径原文（日考核-1.3.0 源码包 §八）：
  · 涂装 / 印刷 / SP / BC / LP 组装：周六周日照常写入；
  · 齐料部门（注塑 / 五金 / 精机 / 外采等）：双休=周六周日不计、单休=周日不计，
    周末列整行留空，累计 / 落后 N 维持上一个导入日的值，周一列由累计差覆盖周末量。

这里只锁「哪些日子算导入日」「周末的量归到哪一列」这两件纯函数，
真正的写表行为由 verify（真实样本回归）覆盖。
"""
import datetime
import unittest

import support  # noqa: F401  (把 app/ 放进 sys.path)

import build_capacity as engine

SAT = datetime.date(2026, 11, 7)
SUN = datetime.date(2026, 11, 8)
MON = datetime.date(2026, 11, 9)
FRI = datetime.date(2026, 11, 6)


class ScheduleMapTest(unittest.TestCase):
    def test_double_rest_skips_saturday_and_sunday(self):
        self.assertEqual(engine.SCHEDULE_WEEKDAYS["double"], (0, 1, 2, 3, 4))
        self.assertNotIn(SAT.weekday(), engine.SCHEDULE_WEEKDAYS["double"])
        self.assertNotIn(SUN.weekday(), engine.SCHEDULE_WEEKDAYS["double"])

    def test_single_rest_skips_sunday_only(self):
        self.assertEqual(engine.SCHEDULE_WEEKDAYS["single"], (0, 1, 2, 3, 4, 5))
        self.assertIn(SAT.weekday(), engine.SCHEDULE_WEEKDAYS["single"])
        self.assertNotIn(SUN.weekday(), engine.SCHEDULE_WEEKDAYS["single"])

    def test_weekend_columns_are_detected_the_same_way_as_the_engine(self):
        # 引擎里就是这一句：weekend_blank = new_day.weekday() not in SCHEDULE_WEEKDAYS[schedule]
        def weekend_blank(day, schedule):
            return day.weekday() not in engine.SCHEDULE_WEEKDAYS[schedule]

        self.assertTrue(weekend_blank(SAT, "double"))
        self.assertTrue(weekend_blank(SUN, "double"))
        self.assertFalse(weekend_blank(SAT, "single"))
        self.assertTrue(weekend_blank(SUN, "single"))
        self.assertFalse(weekend_blank(FRI, "double"))
        self.assertFalse(weekend_blank(MON, "single"))


class CoveredImportDatesTest(unittest.TestCase):
    def test_double_weekend_folds_into_monday(self):
        # 周五 → 周一：双休的周六周日均不导入，只有周一算导入日
        self.assertEqual(engine.covered_import_dates(FRI, MON, "double"), [MON])

    def test_single_saturday_is_an_import_day(self):
        # 单休的周六照常导入，周日的量才归到周一
        self.assertEqual(engine.covered_import_dates(FRI, MON, "single"), [SAT, MON])

    def test_no_previous_column_starts_at_current_day(self):
        self.assertEqual(engine.covered_import_dates(None, MON, "double"), [MON])
        self.assertEqual(engine.covered_import_dates(None, SAT, "double"), [])

    def test_missing_current_day_is_empty(self):
        self.assertEqual(engine.covered_import_dates(FRI, None, "double"), [])

    def test_weekend_in_lists_raw_saturday_and_sunday(self):
        self.assertEqual(engine.weekend_in(FRI, MON), [SAT, SUN])
        self.assertEqual(engine.weekend_in(FRI, FRI), [])
        self.assertEqual(engine.weekend_in(None, MON), [])


if __name__ == "__main__":
    unittest.main()
