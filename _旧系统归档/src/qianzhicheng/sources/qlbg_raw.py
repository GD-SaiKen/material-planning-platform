"""QLBG 原始行读取 — 保留全部 1-45 列值,用于订单明细合并。
与 qlbg_excel.py 分离: 后者输出领域对象,本模块输出原始行供合并。
"""

from pathlib import Path
from typing import Optional

import openpyxl


def load_qlbg_raw(filepath: Path) -> list[dict]:
    """返回 QLBG 每行原始值列表。
    每行: {col1..col45: raw_value, '_row': 行号, '_gongdan': 工单号}
    工单号在 col 8。
    """
    wb = openpyxl.load_workbook(str(filepath), data_only=True)
    ws = wb["sheet2"]
    rows: list[dict] = []

    for r in range(4, ws.max_row + 1):
        gh = ws.cell(r, 8).value
        if gh is None:
            continue
        gh = str(gh).strip()
        if not gh:
            continue

        raw = {}
        for c in range(1, 46):
            val = ws.cell(r, c).value
            raw[c] = val

        raw["_row"] = r
        raw["_gongdan"] = gh
        rows.append(raw)

    wb.close()
    return rows


def map_qlbg_to_dingdan_cols() -> dict[int, int]:
    """返回 QLBG列号 → 订单明细列号 的映射。
    QLBG col 4→订单明细 col1, QLBG col 5→col2, ..., QLBG col16→col12
    联络员区: QLBG col17-49 → 订单明细 col13-45 (33列对齐)
    """
    mapping = {}
    # 基础字段 1-12
    qlbg_base = [4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 16]  # QLBG cols
    dd_base = list(range(1, 12))  # 订单明细 cols 1-11
    for qc, dc in zip(qlbg_base, dd_base):
        mapping[qc] = dc
    # 预计产量: QLBG col16 → 订单明细 col12
    mapping[16] = 12

    # 联络员三列组: QLBG 17-49 → 订单明细 13-45
    for i in range(33):
        mapping[17 + i] = 13 + i

    return mapping
