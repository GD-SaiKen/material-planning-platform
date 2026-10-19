from datetime import date
from pathlib import Path

from server import config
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

