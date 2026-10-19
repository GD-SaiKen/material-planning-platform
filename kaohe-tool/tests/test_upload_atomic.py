import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from server import config, main


def test_invalid_xlsx_does_not_replace_existing(monkeypatch, tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    existing = inbox / "中宇产能表20260819.xlsx"
    existing.write_bytes(b"original")
    monkeypatch.setattr(config, "UPLOAD_DIR", str(inbox))
    with TestClient(main.app) as client:
        response = client.post(
            "/api/upload",
            files={"files": (existing.name, b"not-a-zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert response.status_code == 200
    assert response.json()["errors"][0]["name"] == existing.name
    assert existing.read_bytes() == b"original"
    assert not list(inbox.glob("*.upload"))


def _xlsx_bytes():
    stream = io.BytesIO()
    workbook = Workbook()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def test_valid_xlsx_replaces_existing(monkeypatch, tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    existing = inbox / "中宇产能表20260819.xlsx"
    existing.write_bytes(b"original")
    payload = _xlsx_bytes()
    monkeypatch.setattr(config, "UPLOAD_DIR", str(inbox))
    with TestClient(main.app) as client:
        response = client.post(
            "/api/upload",
            files={"files": (existing.name, payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert response.status_code == 200
    assert response.json()["overwritten"] == [existing.name]
    assert existing.read_bytes() == payload


def test_one_invalid_file_rejects_entire_batch(monkeypatch, tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    existing = inbox / "中宇产能表20260819.xlsx"
    existing.write_bytes(b"original")
    monkeypatch.setattr(config, "UPLOAD_DIR", str(inbox))
    with TestClient(main.app) as client:
        response = client.post(
            "/api/upload",
            files=[
                ("files", (existing.name, _xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
                ("files", ("MES.xlsx", b"invalid", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ],
        )
    assert response.status_code == 200
    assert existing.read_bytes() == b"original"
    assert response.json()["saved"] == []
    assert response.json()["overwritten"] == []
