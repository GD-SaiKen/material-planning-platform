from datetime import date
from pathlib import Path

import pytest

from server.export_guard import (
    ExportConflict,
    IncompleteExport,
    promote_output_atomic,
    promotion_destination,
    validate_export_date,
    validate_promotion_paths,
    validate_rows,
    validate_write_result,
)


def test_rejects_historical_export_against_latest_master(tmp_path):
    master = tmp_path / "中宇产能表20260819.xlsx"
    master.write_bytes(b"master")
    with pytest.raises(ExportConflict, match="当前主表日期"):
        validate_export_date(date(2026, 8, 18), master)


def test_rejects_destination_equal_to_master(tmp_path):
    master = tmp_path / "中宇产能表20260819.xlsx"
    master.write_bytes(b"master")
    with pytest.raises(ExportConflict, match="输入主表同名"):
        validate_promotion_paths(master, master)


def test_rejects_existing_next_master(tmp_path):
    master = tmp_path / "中宇产能表20260819.xlsx"
    destination = tmp_path / "中宇产能表20260820.xlsx"
    master.write_bytes(b"master")
    destination.write_bytes(b"existing")
    with pytest.raises(ExportConflict, match="已经存在"):
        validate_promotion_paths(master, destination)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "none", "text"])
def test_rejects_incomplete_rows(complete_rows, mutation):
    rows = [dict(row) for row in complete_rows]
    if mutation == "missing":
        rows.pop()
    elif mutation == "duplicate":
        rows[-1]["name"] = rows[0]["name"]
    elif mutation == "none":
        rows[-1]["value"] = None
    else:
        rows[-1]["value"] = "一千"
    with pytest.raises(IncompleteExport):
        validate_rows(rows)


def test_destination_uses_next_calendar_day(tmp_path):
    assert promotion_destination(tmp_path, date(2026, 8, 19)).name == "中宇产能表20260820.xlsx"


def test_rejects_incomplete_writer_result(complete_rows):
    result = {"success": False, "written": [], "skipped": complete_rows}
    with pytest.raises(IncompleteExport, match="核心格"):
        validate_write_result(result)


def test_rejects_missing_ready_daily_write(complete_rows):
    written = [
        {"name": row["name"], "cell": "A1", "value": row["value"]}
        for row in complete_rows
    ]
    result = {"success": True, "written": written, "skipped": []}
    with pytest.raises(IncompleteExport, match="必需写入"):
        validate_write_result(result)


def test_atomic_promotion_preserves_bytes(tmp_path):
    output = tmp_path / "output.xlsx"
    destination = tmp_path / "inbox" / "中宇产能表20260820.xlsx"
    output.write_bytes(b"verified workbook")
    promoted = promote_output_atomic(output, destination)
    assert promoted == destination
    assert destination.read_bytes() == b"verified workbook"
    assert not list(destination.parent.glob("*.tmp"))
