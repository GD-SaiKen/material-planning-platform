from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..domain.models import 日考核格子, 目标配置
from ..config.targets import load_targets
from .base import DataSource, LoadResult


KNOWN_DEPTS = {
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
    "涂装", "印刷", "小计",
    "SP组装", "BC组装", "LP组装", "合计",
}


class 日考核解析器(DataSource):
    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.targets: list[目标配置] = load_targets()

    def load(self) -> LoadResult[日考核格子]:
        result = LoadResult[日考核格子]()
        wb = openpyxl.load_workbook(str(self.filepath), data_only=True)
        ws = wb["日考核"]

        last_col = self._find_date_range(ws)

        for i in range(1, ws.max_row + 1):
            if ws.cell(i, 1).value == "部门":
                start_date_val = ws.cell(i, 5).value
                if isinstance(start_date_val, datetime):
                    start_date_val = start_date_val.date()
                elif isinstance(start_date_val, date):
                    pass
                else:
                    continue

                result.row_count += self._parse_block(
                    ws, i, start_date_val, last_col, result
                )

        wb.close()
        return result

    def _find_date_range(self, ws) -> int:
        max_col = 5
        for row in range(1, ws.max_row + 1):
            for col in range(5, 50):
                c = ws.cell(row, col)
                rgb = None
                if c.fill and c.fill.patternType == "solid":
                    try:
                        rgb = str(c.fill.fgColor.rgb)
                    except Exception:
                        pass
                if rgb in ("FFFFFF00", "FFFF0000") and isinstance(c.value, (int, float)):
                    if col + 1 > max_col:
                        max_col = col + 1
        return max_col

    def _parse_block(
        self, ws, header_row: int, block_start: date, last_col: int,
        result: LoadResult,
    ) -> int:
        count = 0
        for j in range(header_row + 1, ws.max_row + 1):
            dept_val = ws.cell(j, 1).value
            if dept_val == "部门":
                break
            if not dept_val or not str(dept_val).strip():
                continue

            dept = str(dept_val).strip()
            if dept not in KNOWN_DEPTS:
                continue

            target_val = ws.cell(j, 4).value
            daily_target = int(target_val) if isinstance(target_val, (int, float)) else None

            for col in range(5, last_col):
                cell = ws.cell(j, col)
                raw_val = cell.value

                raw_rgb = None
                if cell.fill and cell.fill.patternType == "solid":
                    try:
                        raw_rgb = str(cell.fill.fgColor.rgb)
                    except Exception:
                        pass

                if raw_rgb not in ("FFFFFF00", "FFFF0000", "FF00FF99"):
                    raw_rgb = None

                if not isinstance(raw_val, (int, float)) or raw_rgb is None:
                    continue

                date_val = ws.cell(header_row, col).value
                if isinstance(date_val, datetime):
                    cell_date = date_val.date()
                elif isinstance(date_val, date):
                    cell_date = date_val
                else:
                    cell_date = None

                target = self._get_target(dept, cell_date) if cell_date else daily_target
                output_val = int(raw_val)

                cell_record = 日考核格子(
                    部门=dept,
                    日期=cell_date,
                    产出套数=output_val,
                    目标套数=target,
                    原始颜色RGB=raw_rgb,
                )
                result.data.append(cell_record)
                count += 1
        return count

    def _get_target(self, dept: str, d: date) -> int | None:
        match = None
        for t in self.targets:
            if t.部门 == dept and t.生效周起始 <= d:
                if match is None or t.生效周起始 > match.生效周起始:
                    match = t
        return match.每日目标套数 if match else None
