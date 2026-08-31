from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..domain.models import 工单, 欠料记录
from .base import DataSource, LoadResult


class 订单明细解析器(DataSource):
    """解析中宇产能表的 订单明细 sheet(header on row 2, 联络员 names on row 1)."""

    def __init__(self, filepath: Path):
        self.filepath = filepath

    def load(self) -> LoadResult[欠料记录]:
        result = LoadResult[欠料记录]()
        wb = openpyxl.load_workbook(str(self.filepath), data_only=True)
        ws = wb["订单明细"]

        liaisons = self._read_liaisons(ws)

        for i in range(3, ws.max_row + 1):
            gongdan = ws.cell(i, 5).value
            if gongdan is None:
                continue
            gongdan = str(gongdan).strip()
            if not gongdan:
                continue

            for base in range(12, 45, 3):
                owner = liaisons.get(base)
                if owner is None:
                    continue
                info_a = self._str_val(ws.cell(i, base + 1).value)
                info_b = self._str_val(ws.cell(i, base + 2).value)
                reply = self._str_val(ws.cell(i, base + 3).value)

                if not info_a and not info_b and not reply:
                    continue

                record = 欠料记录(
                    工单号=gongdan,
                    联络员=owner,
                    欠料信息A=info_a,
                    欠料信息B=info_b,
                    原文回复=reply,
                )
                result.data.append(record)
                result.row_count += 1

        wb.close()
        return result

    def _read_liaisons(self, ws) -> dict[int, str]:
        result = {}
        for col in range(13, 46):
            val = ws.cell(1, col).value
            if val and str(val).strip():
                name = str(val).strip()
                base = ((col - 1) // 3) * 3
                if base >= 12:
                    result[base] = name
        return result

    def _str_val(self, v) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        return s if s else None
