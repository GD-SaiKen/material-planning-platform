"""解析 齐套涂印V2 - 邮件.xlsx。两区独立读取:
  - 涂装区(K/N 列): 涂装转料至仓库日期 / 涂装齐套 → 已验证 3/3 命中
  - 涂印区(D/F 列): 涂印转料至仓库日期 / 涂印齐套数 → 涂装+印刷合并口径
"""

from datetime import date, datetime
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

import openpyxl


@dataclass
class TuyinRow:
    日期: date
    涂装齐套数: Optional[int] = None
    涂印齐套数: Optional[int] = None


def load_tuyin(filepath: Path) -> dict[date, TuyinRow]:
    """返回按日期索引的涂装+涂印数据。"""
    result: dict[date, TuyinRow] = {}
    wb = openpyxl.load_workbook(str(filepath), data_only=True)
    ws = wb["sheet1"]

    for i in range(10, ws.max_row + 1):
        # 涂装区: K=日期, N=齐套数
        tz_date = _parse_date(ws.cell(i, 11).value)
        tz_val = _to_int(ws.cell(i, 14).value)

        if tz_date and tz_val is not None:
            row = result.setdefault(tz_date, TuyinRow(日期=tz_date))
            row.涂装齐套数 = tz_val

    for i in range(10, ws.max_row + 1):
        # 涂印区: D=日期, F=齐套数(涂装+印刷合并)
        ty_date = _parse_date(ws.cell(i, 4).value)
        ty_val = _to_int(ws.cell(i, 6).value)

        if ty_date and ty_val is not None:
            row = result.setdefault(ty_date, TuyinRow(日期=ty_date))
            row.涂印齐套数 = ty_val

    wb.close()
    return result


def _parse_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _to_int(v) -> int | None:
    if isinstance(v, (int, float)) and float(v) == float(v):
        return int(v)
    return None
