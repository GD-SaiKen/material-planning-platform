"""日考核周块定位(纯函数)。

给定 WeekBlock 列表和目标日期,返回:
  - 前制程块: {部门→行号}, header_row, 日期对应的列号(1-based)
  - 组装块:   {部门→行号}, header_row, 日期对应的列号(1-based)
"""

from datetime import date, timedelta

from ..sources.chanengbiao import WeekBlock


def locate_date_column(block: WeekBlock, target_date: date) -> int:
    """在周块的表头行找到目标日期对应的列号(1-based)。
    日期在 E(5) 到 AC(29) 之间,周块表头行是 block.header_row。
    找不到返回 0。
    """
    for c in range(5, 30):
        val = _cell_date(block.header_row, c)
        if val and val == target_date:
            return c
    return 0


def locate_date_all_blocks(
    blocks: list[WeekBlock], target_date: date
) -> dict[str, dict]:
    """返回: {
      'qianzhi': {'col': int, 'header_row': int, 'rows': {部门: 行号}},
      'zuzhuang': {'col': int, 'header_row': int, 'rows': {部门: 行号}},
    }
    找不到对应周块时返回空 dict。
    """
    result: dict[str, dict] = {}
    monday = target_date - timedelta(days=target_date.weekday())

    for b in blocks:
        if b.monday == monday:
            col = locate_date_column(b, target_date)
            if col == 0:
                continue
            result[b.block_type] = {
                "col": col,
                "header_row": b.header_row,
                "rows": dict(b.rows),
            }

    return result


# 需要在调用方注入 — WeekBlock 来自 openpyxl 已解析的数据,
# 这里用 module-level dict 模拟已知值,由调用方提供实际单元格值。
_CELL_CACHE: dict[tuple[int, int], date | None] = {}


def set_cell_lookup(ws) -> None:
    """注入 openpyxl worksheet,供定位时读取表头日期格。"""
    global _CELL_CACHE
    _CELL_CACHE.clear()

    def _get(row, col):
        return ws.cell(row, col).value

    _CELL_CACHE["_ws"] = ws  # type: ignore[assignment]


def _cell_date(row: int, col: int) -> date | None:
    """从注入的 worksheet 读取日期格。"""
    from datetime import datetime as dt
    ws = _CELL_CACHE.get("_ws")  # type: ignore[assignment]
    if ws is None:
        return None
    v = ws.cell(row, col).value
    if isinstance(v, dt):
        return v.date()
    if isinstance(v, date):
        return v
    return None
