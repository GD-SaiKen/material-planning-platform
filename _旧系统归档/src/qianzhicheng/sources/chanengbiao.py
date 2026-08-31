"""读取基准总表(中宇产能表)的日考核结构和订单明细原始数据。"""

from datetime import date, datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

import openpyxl


@dataclass
class WeekBlock:
    first_data_row: int
    header_row: int
    monday: date
    rows: dict[str, int]  # 部门名 -> 行号
    block_type: str = ""  # 'qianzhi' 前制程 or 'zuzhuang' 组装


@dataclass
class RikaoheSheet:
    week_blocks: list[WeekBlock]
    all_rows: int
    all_cols: int


@dataclass
class OrderRow:
    row_num: int
    工单号: str
    raw_values: list  # 1-56 列全部原始值


@dataclass
class DingdanSheet:
    headers_row1: list
    headers_row2: list
    rows: list[OrderRow]
    data_end_row: int = 0    # 最后一行有工单号的行号
    sheet_max_row: int = 0   # sheet 总行数(含图例/备注尾部区)


@dataclass
class ChanNengBiao:
    rikaohe: RikaoheSheet
    dingdan: DingdanSheet
    extra_sheets: list[str]


已知部门 = {
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
    "涂装", "印刷", "小计",
    "SP组装", "BC组装", "LP组装", "合计",
}


def load_master(filepath: Path) -> ChanNengBiao:
    wb = openpyxl.load_workbook(str(filepath), data_only=True)

    rikaohe = _load_rikaohe(wb["日考核"])
    dingdan = _load_dingdan(wb["订单明细"])

    extras = [s for s in wb.sheetnames if s not in ("日考核", "订单明细")]
    wb.close()
    return ChanNengBiao(rikaohe=rikaohe, dingdan=dingdan, extra_sheets=extras)


def _load_rikaohe(ws) -> RikaoheSheet:
    blocks: list[WeekBlock] = []
    current_block = None

    for r in range(1, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if a == "部门":
            e = ws.cell(r, 5).value
            if isinstance(e, (datetime, date)):
                monday = e.date() if isinstance(e, datetime) else e
                # 看 col D 判断是前制程(每日目标套数)还是组装(每日产出目标套数)
                d_label = str(ws.cell(r, 4).value or "")
                btype = "zuzhuang" if "产出" in d_label else "qianzhi"
                current_block = WeekBlock(
                    first_data_row=r + 1,
                    header_row=r,
                    monday=monday,
                    rows={},
                    block_type=btype,
                )
                blocks.append(current_block)
            continue

        if current_block is None:
            continue

        dept = _normalize_dept(str(a) if a else "")
        if dept in 已知部门:
            current_block.rows[dept] = r

    return RikaoheSheet(
        week_blocks=blocks,
        all_rows=ws.max_row,
        all_cols=ws.max_column,
    )


def _load_dingdan(ws) -> DingdanSheet:
    h1 = [ws.cell(1, c).value for c in range(1, 57)]
    h2 = [ws.cell(2, c).value for c in range(1, 57)]
    rows = []
    last = 2
    for r in range(3, ws.max_row + 1):
        gh = ws.cell(r, 5).value
        if gh is None:
            continue
        gh = str(gh).strip()
        if not gh:
            continue
        raw = [ws.cell(r, c).value for c in range(1, 57)]
        rows.append(OrderRow(row_num=r, 工单号=gh, raw_values=raw))
        last = r
    return DingdanSheet(
        headers_row1=h1, headers_row2=h2, rows=rows,
        data_end_row=last, sheet_max_row=ws.max_row,
    )


def _normalize_dept(s: str) -> str:
    s = s.replace("　", "").replace(" ", "").strip()
    for d in 已知部门:
        dn = d.replace("（", "(").replace("）", ")")
        if s == dn:
            return d
    return s
