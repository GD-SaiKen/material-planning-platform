from datetime import date
from pathlib import Path
import shutil

import pytest
from fastapi.testclient import TestClient

from server import config, main
from server.export_guard import ExportConflict, validate_export_date
from server.writer import export_copy
from tests.conftest import file_sha256


def test_writer_only_creates_output(monkeypatch, tmp_path, minimal_master, complete_rows):
    output_dir = tmp_path / "output"
    inbox_dir = tmp_path / "inbox"
    inbox_dir.mkdir()
    before = file_sha256(minimal_master)
    monkeypatch.setattr(config, "OUT_DIR", str(output_dir))
    monkeypatch.setattr(config, "SOURCE_DIR", str(inbox_dir))
    sources = {"master": str(minimal_master), "mes": None, "tuyin": None, "qlbg": None}

    result = export_copy(date(2026, 8, 18), complete_rows, sources=sources)

    assert result["success"] is True
    assert Path(result["path"]).is_file()
    assert not (inbox_dir / "中宇产能表20260819.xlsx").exists()
    assert file_sha256(minimal_master) == before


def test_formula_protection_marks_export_incomplete(monkeypatch, tmp_path, minimal_master, complete_rows):
    import openpyxl

    wb = openpyxl.load_workbook(minimal_master)
    ws = wb["日考核"]
    ws.cell(12, 6).value = "=1+1"
    wb.save(minimal_master)
    wb.close()

    monkeypatch.setattr(config, "OUT_DIR", str(tmp_path / "output"))
    result = export_copy(
        date(2026, 8, 18),
        complete_rows,
        sources={"master": str(minimal_master), "mes": None, "tuyin": None, "qlbg": None},
    )
    assert result["success"] is False
    assert any(item["name"] == "SP组装" and item["reason"] == "目标格是公式" for item in result["skipped"])


def _pin_sources(monkeypatch, inbox, output, master):
    monkeypatch.setattr(config, "SOURCE_DIR", str(inbox))
    monkeypatch.setattr(config, "OUT_DIR", str(output))
    monkeypatch.setattr(main.config, "require_sources", lambda: {
        "master": str(master), "mes": "mes.xlsx", "tuyin": "tuyin.xlsx", "qlbg": None,
    })


def test_historical_rerun_stops_before_writer(monkeypatch, tmp_path, minimal_master):
    inbox = tmp_path / "inbox"
    output = tmp_path / "output"
    inbox.mkdir()
    output.mkdir()
    master = inbox / "中宇产能表20260819.xlsx"
    shutil.copy2(minimal_master, master)
    before = file_sha256(master)
    called = {"writer": False}
    _pin_sources(monkeypatch, inbox, output, master)
    monkeypatch.setattr(main, "export_copy", lambda *_args, **_kwargs: called.update(writer=True))

    with pytest.raises(ExportConflict, match="当前主表日期"):
        validate_export_date(date(2026, 8, 18), master)

    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-18", "targets": {}})
    assert response.status_code == 409
    assert called["writer"] is False
    assert file_sha256(master) == before
    assert not (output / "中宇产能表20260819.xlsx").exists()
    assert not (inbox / "中宇产能表20260818.xlsx").exists()


def test_null_row_creates_no_next_day_files(monkeypatch, tmp_path, minimal_master, complete_rows):
    inbox = tmp_path / "inbox"
    output = tmp_path / "output"
    inbox.mkdir()
    output.mkdir()
    master = inbox / "中宇产能表20260818.xlsx"
    shutil.copy2(minimal_master, master)
    before = file_sha256(master)
    rows = [dict(row) for row in complete_rows]
    rows[-1]["value"] = None
    _pin_sources(monkeypatch, inbox, output, master)
    monkeypatch.setattr(main, "assemble_rows", lambda *_args, **_kwargs: rows)

    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-18", "targets": {}})
    assert response.status_code == 422
    assert file_sha256(master) == before
    assert not (output / "中宇产能表20260819.xlsx").exists()
    assert not (inbox / "中宇产能表20260819.xlsx").exists()


def test_missing_sources_return_400(monkeypatch):
    def missing():
        raise FileNotFoundError("inbox 目录缺少源文件：中宇产能表*.xlsx")

    monkeypatch.setattr(main.config, "require_sources", missing)
    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-18", "targets": {}})
    assert response.status_code == 400
    assert "缺少源文件" in response.json()["error"]

