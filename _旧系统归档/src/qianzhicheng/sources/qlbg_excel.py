from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..domain.models import 工单
from .base import DataSource, LoadResult


class QLBG解析器(DataSource):
    """解析 QLBG按人员RENA.xlsx sheet2 (header on row 3)."""

    def __init__(self, filepath: Path):
        self.filepath = filepath

    def load(self) -> LoadResult[工单]:
        result = LoadResult[工单]()
        wb = openpyxl.load_workbook(str(self.filepath), data_only=True)
        ws = wb["sheet2"]

        for i in range(4, ws.max_row + 1):
            gongdan = ws.cell(i, 8).value
            if gongdan is None:
                continue
            gongdan = str(gongdan).strip()
            if not gongdan:
                continue

            plan_code = ws.cell(i, 15).value
            if plan_code:
                plan_code = str(plan_code).strip()
                result.extra.setdefault("plan_codes", {})
                result.extra["plan_codes"][plan_code] = result.extra["plan_codes"].get(plan_code, 0) + 1

            gd = 工单(
                工单号=gongdan,
                销售订单序号=str(ws.cell(i, 7).value).strip() if ws.cell(i, 7).value else "",
                订单日期=_to_date(ws.cell(i, 4).value),
                车间=str(ws.cell(i, 5).value).strip() if ws.cell(i, 5).value else None,
                类别=str(ws.cell(i, 6).value).strip() if ws.cell(i, 6).value else None,
                客户交期=_to_date(ws.cell(i, 9).value),
                上线日期=_to_date(ws.cell(i, 10).value),
                客户=str(ws.cell(i, 11).value).strip() if ws.cell(i, 11).value else None,
                客户品名=str(ws.cell(i, 12).value).strip() if ws.cell(i, 12).value else None,
                机种=str(ws.cell(i, 13).value).strip() if ws.cell(i, 13).value else None,
                工单品号=str(ws.cell(i, 14).value).strip() if ws.cell(i, 14).value else None,
                预计产量=_to_int(ws.cell(i, 16).value),
            )
            result.data.append(gd)
            result.row_count += 1

        wb.close()
        return result


def _to_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _to_int(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    return None
