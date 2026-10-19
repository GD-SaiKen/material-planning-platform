from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook


ROW_NAMES = [
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）",
    "精机", "外采", "涂装", "印刷", "SP组装", "BC组装", "LP组装",
]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture
def complete_rows():
    return [
        {"name": name, "value": 1000 + index, "target": 900}
        for index, name in enumerate(ROW_NAMES)
    ]


@pytest.fixture
def minimal_master(tmp_path):
    path = tmp_path / "中宇产能表20260818.xlsx"
    wb = Workbook()
    orders = wb.active
    orders.title = "订单明细"
    orders.cell(2, 5).value = "工单号"
    ws = wb.create_sheet("日考核")
    monday = date(2026, 8, 17)
    ready = ROW_NAMES[:8] + ["小计"]
    output = ROW_NAMES[8:] + ["合计"]

    ws.cell(1, 1).value = "部门"
    ws.cell(1, 4).value = "每日目标套数"
    for index in range(7):
        ws.cell(1, 5 + index).value = monday + timedelta(days=index)
        ws.cell(1, 18 + index).value = f"{8}/{17 + index}前完成套数"
    for offset, name in enumerate(ready, start=2):
        ws.cell(offset, 1).value = name
        ws.cell(offset, 4).value = 900
        if name in ROW_NAMES[:6]:
            ws.cell(offset, 18).value = 100

    ws.cell(11, 1).value = "部门"
    ws.cell(11, 4).value = "每日产出目标套数"
    for index in range(7):
        ws.cell(11, 5 + index).value = monday + timedelta(days=index)
    for offset, name in enumerate(output, start=12):
        ws.cell(offset, 1).value = name
        ws.cell(offset, 4).value = 900
    wb.save(path)
    wb.close()
    return path
