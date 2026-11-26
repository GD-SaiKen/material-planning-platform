# -*- coding: utf-8 -*-
"""2026-11-10 接列热修：基准日取累计列、跳过非导入日、按日期跨周块找列。

口径（见 CHANGELOG-2.0.2.md）：
  · 自动接列的基准 = 最后一个「有累计值」的齐料日，不再取「最后一个有数值的日列」；
  · 基准日之后按排班表跳到下一个 ERP 导入日（双休跳周六周日，单休只跳周日）；
  · 在任意齐料块里按日期定位列，新周块已开好即可跨块。

真实写表行为由 verify（真实样本回归）覆盖，这里只锁三件纯函数。
"""
import datetime
import support  # noqa: F401  (把 app/ 放进 sys.path)
import unittest

import build_capacity as engine

FRI = datetime.date(2026, 11, 6)
SAT = datetime.date(2026, 11, 7)
SUN = datetime.date(2026, 11, 8)
MON = datetime.date(2026, 11, 9)
TUE = datetime.date(2026, 11, 10)


class _Cell(object):
    def __init__(self, value):
        self.value = value


class _Sheet(object):
    """只实现 last_cum_day 用到的 ws.cell(row, col).value。"""

    def __init__(self, values):
        self._values = values

    def cell(self, row, col):
        return _Cell(self._values.get((row, col)))


def _ready_block(rows, dates):
    return {"header": 1, "rows": rows, "order": list(rows), "dates": dates, "kind": "ready"}


DATES = [FRI, SAT, SUN, MON, TUE, datetime.date(2026, 11, 11), datetime.date(2026, 11, 12)]
CUM = engine.DAY_FIRST_COL + engine.CUM_OFFSET


class NextImportDayTest(unittest.TestCase):
    def test_double_rest_skips_weekend(self):
        # 双休：周五之后第一个导入日是周一
        self.assertEqual(engine.next_import_day(FRI, "double"), MON)
        self.assertEqual(engine.next_import_day(SAT, "double"), MON)
        self.assertEqual(engine.next_import_day(SUN, "double"), MON)

    def test_double_rest_weekday_advances_one_day(self):
        self.assertEqual(engine.next_import_day(MON, "double"), TUE)

    def test_single_rest_keeps_saturday(self):
        # 单休：周六照常导入，周日跳到周一
        self.assertEqual(engine.next_import_day(FRI, "single"), SAT)
        self.assertEqual(engine.next_import_day(SUN, "single"), MON)


class FindReadyDateTest(unittest.TestCase):
    def test_finds_date_in_later_block(self):
        # 新周块已开好时，允许跨块找到目标日期
        blocks = [
            _ready_block({"注塑": 2}, [FRI, SAT, SUN, None, None, None, None]),
            _ready_block({"注塑": 10}, [MON, TUE, None, None, None, None, None]),
        ]
        self.assertEqual(engine.find_ready_date(blocks, MON), (1, 0, MON))
        self.assertEqual(engine.find_ready_date(blocks, TUE), (1, 1, TUE))

    def test_first_match_wins(self):
        # 同一日期出现在多块时取靠前的块（引擎按块顺序找）
        blocks = [
            _ready_block({"注塑": 2}, DATES),
            _ready_block({"注塑": 10}, DATES),
        ]
        self.assertEqual(engine.find_ready_date(blocks, MON), (0, 3, MON))

    def test_missing_date_returns_none(self):
        blocks = [_ready_block({"注塑": 2}, DATES)]
        self.assertIsNone(engine.find_ready_date(blocks, datetime.date(2026, 11, 20)))

    def test_non_ready_block_is_ignored(self):
        blocks = [{"header": 1, "rows": {"SP": 2}, "order": ["SP"],
                   "dates": [MON, None, None, None, None, None, None], "kind": "output"}]
        self.assertIsNone(engine.find_ready_date(blocks, MON))

    def test_none_is_none(self):
        self.assertIsNone(engine.find_ready_date([], None))


class LastCumDayTest(unittest.TestCase):
    def test_uses_cumulative_not_daily_formula_cells(self):
        # 日列是「=累计-前一天累计」公式，无缓存时 to_int 读不到；累计列才是纯数值
        values = {}
        for di in range(engine.DAY_COUNT):
            values[(2, engine.DAY_FIRST_COL + di)] = "=S18-R18"
        values[(2, CUM + 0)] = 100
        values[(2, CUM + 3)] = 250
        blocks = [_ready_block({"注塑": 2, "小计": 3}, DATES)]
        self.assertEqual(engine.last_cum_day(_Sheet(values), blocks), MON)

    def test_subtotal_row_is_skipped(self):
        values = {(3, CUM + 3): 250}
        blocks = [_ready_block({"注塑": 2, "小计": 3}, DATES)]
        self.assertIsNone(engine.last_cum_day(_Sheet(values), blocks))

    def test_falls_back_to_previous_block(self):
        # 新周块刚开好、累计还空着：基准应落在上一块最后的导入日
        values = {(2, CUM + 0): 100}
        blocks = [
            _ready_block({"注塑": 2}, DATES),
            _ready_block({"注塑": 10}, [MON, TUE, None, None, None, None, None]),
        ]
        self.assertEqual(engine.last_cum_day(_Sheet(values), blocks), FRI)

    def test_no_values_returns_none(self):
        blocks = [_ready_block({"注塑": 2}, DATES)]
        self.assertIsNone(engine.last_cum_day(_Sheet({}), blocks))

    def test_zero_counts_as_filled(self):
        # 累计写 0 也算「已写过这一天」，避免 0 被当成空列重复接
        values = {(2, CUM + 0): 0}
        blocks = [_ready_block({"注塑": 2}, DATES)]
        self.assertEqual(engine.last_cum_day(_Sheet(values), blocks), FRI)
