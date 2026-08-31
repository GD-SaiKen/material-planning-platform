from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..domain.models import 产出记录
from .base import DataSource, LoadResult


class MES解析器(DataSource):
    """解析 MES.xlsx 投产 sheet (header row 1). 原型阶段读文件,后续换 API."""

    def __init__(self, filepath: Path):
        self.filepath = filepath

    def load(self) -> LoadResult[产出记录]:
        result = LoadResult[产出记录]()
        wb = openpyxl.load_workbook(str(self.filepath), read_only=True, data_only=True)
        ws = wb["投产"]

        for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if row[0] is None:
                continue

            prod_date = _to_date(row[0])
            worksite = str(row[2]).strip() if row[2] else None
            工单号 = str(row[6]).strip() if row[6] else None
            output = _to_int(row[14])

            if 工单号 and output is not None and prod_date:
                记录 = 产出记录(
                    部门=_map_worksite(worksite),
                    日期=prod_date,
                    产出套数=output,
                )
                result.data.append(记录)
                result.row_count += 1

        wb.close()
        return result


def _map_worksite(site: str | None) -> str:
    if site is None:
        return "未知"
    if "SP" in site.upper():
        return "SP组装"
    if "BC" in site.upper():
        return "BC组装"
    if "LP" in site.upper():
        return "LP组装"
    return site


def _to_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _to_int(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        try:
            return int(float(v.strip()))
        except ValueError:
            pass
    return None
