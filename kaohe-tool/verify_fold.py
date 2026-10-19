# -*- coding: utf-8 -*-
"""折入验证: read_qlbg_full + 导出副本订单明细与 QLBG 对齐。不提升 inbox 主表。"""
import hashlib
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
from server.extractors.orders import read_qlbg_full
from server.kaohe import assemble_rows
from server.writer import export_copy

TARGET = date(2026, 8, 18)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _order_ids(path):
    ids = set()
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        ws = wb["订单明细"]
        for r in range(3, ws.max_row + 1):
            gd = ws.cell(r, 5).value
            if gd is None or not str(gd).strip():
                continue
            ids.add(str(gd).strip())
    finally:
        wb.close()
    return ids


def test_read():
    s = config.require_sources()
    assert s.get("qlbg"), "inbox 缺 QLBG"
    full = read_qlbg_full(s["qlbg"])
    assert len(full) > 600, len(full)
    gd, cols = next(iter(full.items()))
    assert cols[5] is not None
    print("read_qlbg_full OK", len(full), "orders")
    return full


def test_fold(full):
    s = config.require_sources()
    master = s["master"]
    before = file_sha256(master)
    orig_ids = _order_ids(master)
    qlbg_ids = set(full)
    expect_appended = len(qlbg_ids - orig_ids)
    hit_ids = sorted(qlbg_ids & orig_ids)[:3]
    assert len(hit_ids) == 3, hit_ids
    kept_sample = next(iter(orig_ids - qlbg_ids), None)

    rows = assemble_rows(TARGET)
    tmp = tempfile.mkdtemp(prefix="kaohe_fold_")
    old_out = config.OUT_DIR
    try:
        config.OUT_DIR = tmp
        exported = export_copy(TARGET, rows)
        fold = exported.get("orders_fold") or {}
        print("orders_fold", fold)
        assert fold.get("appended") == expect_appended, (fold, expect_appended)

        wb = openpyxl.load_workbook(exported["path"], data_only=True)
        try:
            ws = wb["订单明细"]
            index = {}
            for r in range(3, ws.max_row + 1):
                gd = ws.cell(r, 5).value
                if gd is None or not str(gd).strip():
                    continue
                index[str(gd).strip()] = r
            for gd in hit_ids:
                r = index[gd]
                cols = full[gd]
                for c in range(13, 46):
                    got, exp = ws.cell(r, c).value, cols[c]
                    assert got == exp, (gd, c, got, exp)
                print("  hit OK", gd)
            if kept_sample:
                assert kept_sample in index, kept_sample
                print("  kept OK", kept_sample)
        finally:
            wb.close()
    finally:
        config.OUT_DIR = old_out
        shutil.rmtree(tmp, ignore_errors=True)

    after = file_sha256(master)
    assert after == before, (before, after)
    print("inbox master hash unchanged", before)


if __name__ == "__main__":
    full = test_read()
    test_fold(full)
    print("PASS")
