# -*- coding: utf-8 -*-
"""周块验证: 8/18 沿用、8/24 自动开新周。不提升 inbox 主表。"""
import io
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import openpyxl

from server import config
from server.kaohe import _to_date, locate_blocks
from server.writer import export_copy

NAMES = [
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
    "涂装", "印刷", "SP组装", "BC组装", "LP组装",
]


def _dummy_rows():
    return [{"name": n, "value": 0, "target": None} for n in NAMES]


def _export(target, tmp):
    old_out = config.OUT_DIR
    try:
        config.OUT_DIR = tmp
        return export_copy(target, _dummy_rows())
    finally:
        config.OUT_DIR = old_out


def test_818(tmp):
    res = _export(date(2026, 8, 18), tmp)
    week = res.get("week") or {}
    assert week.get("created") is False, week
    wb = openpyxl.load_workbook(res["path"], data_only=False)
    try:
        ws = wb["日考核"]
        loc = locate_blocks(ws, date(2026, 8, 18))
        header = loc["qianzhi"]["header_row"]
        assert header == 531, header
        print("8/18 created=False header", header)
    finally:
        wb.close()


def test_824(tmp):
    # 8/17 周 D 对照（导出前读 inbox 原表）
    master = config.require_sources()["master"]
    src = openpyxl.load_workbook(master, data_only=True)
    try:
        sw = src["日考核"]
        old = locate_blocks(sw, date(2026, 8, 18))
        old_d = {name: sw.cell(r, 4).value for name, r in old["qianzhi"]["rows"].items()}
        old_d.update({name: sw.cell(r, 4).value for name, r in old["zuzhuang"]["rows"].items()})
        old_r532 = sw.cell(532, 18).value
    finally:
        src.close()

    res = _export(date(2026, 8, 24), tmp)
    week = res.get("week") or {}
    assert week.get("created") is True, week
    wb = openpyxl.load_workbook(res["path"], data_only=False)
    try:
        ws = wb["日考核"]
        loc = locate_blocks(ws, date(2026, 8, 24))
        q = loc["qianzhi"]
        z = loc["zuzhuang"]
        e = _to_date(ws.cell(q["header_row"], 5).value)
        assert e == date(2026, 8, 24), e
        # 8/17 原值不变
        assert ws.cell(532, 18).value == old_r532, ws.cell(532, 18).value
        old_loc = locate_blocks(ws, date(2026, 8, 18))
        assert old_loc["qianzhi"]["header_row"] == 531
        for name in ["注塑", "精机", "涂装", "印刷", "SP组装", "BC组装", "LP组装"]:
            block = z if name in ("SP组装", "BC组装", "LP组装") else q
            r = block["rows"][name]
            got = ws.cell(r, 4).value
            exp = old_d[name]
            assert got == exp, (name, got, exp)
        q_total = q["rows"]["小计"]
        z_total = z["rows"]["合计"]
        assert ws.cell(q_total, 5).value == f"=SUM(E{q['header_row'] + 1}:E{q['header_row'] + 8})"
        assert ws.cell(z_total, 5).value == f"=SUM(E{z['header_row'] + 1}:E{z['header_row'] + 3})"
        print("8/24 created=True header", q["header_row"], "E=", e, "D copied")
        print("new week subtotal formulas OK")
    finally:
        wb.close()


def test_target_override(tmp):
    old_out = config.OUT_DIR
    try:
        config.OUT_DIR = tmp
        res = export_copy(date(2026, 8, 18), _dummy_rows(), targets={"SP组装": 5200})
        wb = openpyxl.load_workbook(res["path"], data_only=False)
        try:
            ws = wb["日考核"]
            r = locate_blocks(ws, date(2026, 8, 18))["zuzhuang"]["rows"]["SP组装"]
            assert ws.cell(r, 4).value == 5200, ws.cell(r, 4).value
            print("override SP D=5200 OK")
        finally:
            wb.close()
        res2 = export_copy(date(2026, 8, 18), _dummy_rows())
        wb = openpyxl.load_workbook(res2["path"], data_only=False)
        try:
            ws = wb["日考核"]
            r = locate_blocks(ws, date(2026, 8, 18))["zuzhuang"]["rows"]["SP组装"]
            assert ws.cell(r, 4).value == 5000, ws.cell(r, 4).value
            print("default SP D=5000 OK")
        finally:
            wb.close()
    finally:
        config.OUT_DIR = old_out


if __name__ == "__main__":
    tmp = tempfile.mkdtemp(prefix="kaohe_week_")
    try:
        test_818(tmp)
        test_824(tmp)
        test_target_override(tmp)
        print("PASS")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
