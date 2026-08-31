"""白名单写入器。只允许写指定坐标,越界即崩。"""

from typing import Optional

import openpyxl
from openpyxl.styles import PatternFill


# 达标颜色
FILL_YELLOW = PatternFill(start_color="FFFFFF00", end_color="FFFFFF00", fill_type="solid")
FILL_RED = PatternFill(start_color="FFFF0000", end_color="FFFF0000", fill_type="solid")


class WhitelistWriter:
    def __init__(self):
        self._allowed: set[tuple[int, int]] = set()  # (row, col) 1-based
        self._written: list[dict] = []

    def allow(self, row: int, col: int) -> None:
        self._allowed.add((row, col))

    def allow_range(self, rows: list[int], col: int) -> None:
        for r in rows:
            self._allowed.add((r, col))

    def write_value(self, cell, row: int, col: int, value) -> None:
        if (row, col) not in self._allowed:
            raise PermissionError(
                f"试图写入未授权坐标 行{row}列{col},当前白名单不允许此操作"
            )
        cell.value = value
        self._written.append({"row": row, "col": col, "action": "value", "value": value})

    def write_fill(self, cell, row: int, col: int, color_rgb: str) -> None:
        if (row, col) not in self._allowed:
            raise PermissionError(
                f"试图写入未授权颜色 行{row}列{col},当前白名单不允许此操作"
            )
        if color_rgb in ("FFFFFF00", "FFFF00"):
            cell.fill = FILL_YELLOW
        elif color_rgb in ("FFFF0000", "FF0000"):
            cell.fill = FILL_RED
        self._written.append({"row": row, "col": col, "action": "fill", "color": color_rgb})

    def summary(self) -> list[dict]:
        return list(self._written)
