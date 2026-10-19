from datetime import date

from fastapi.testclient import TestClient

from server import config, main


def test_export_rejects_historical_date(monkeypatch, tmp_path):
    master = tmp_path / "中宇产能表20260819.xlsx"
    master.write_bytes(b"master")
    monkeypatch.setattr(config, "SOURCE_DIR", str(tmp_path))
    monkeypatch.setattr(main.config, "require_sources", lambda: {
        "master": str(master), "mes": "mes.xlsx", "tuyin": "tuyin.xlsx", "qlbg": None,
    })
    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-18", "targets": {}})
    assert response.status_code == 409
    assert "当前主表日期" in response.json()["error"]


def test_export_rejects_null_row_without_calling_writer(monkeypatch, tmp_path, complete_rows):
    master = tmp_path / "中宇产能表20260819.xlsx"
    master.write_bytes(b"master")
    rows = [dict(row) for row in complete_rows]
    rows[6]["value"] = None
    called = {"writer": False}
    monkeypatch.setattr(main.config, "require_sources", lambda: {
        "master": str(master), "mes": "mes.xlsx", "tuyin": "tuyin.xlsx", "qlbg": None,
    })
    monkeypatch.setattr(main, "assemble_rows", lambda *_args, **_kwargs: rows)
    monkeypatch.setattr(main, "export_copy", lambda *_args, **_kwargs: called.update(writer=True))
    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-19", "targets": {}})
    assert response.status_code == 422
    assert called["writer"] is False


def test_export_recomputes_and_promotes_server_rows(monkeypatch, tmp_path, complete_rows):
    inbox = tmp_path / "inbox"
    output = tmp_path / "output"
    inbox.mkdir(); output.mkdir()
    master = inbox / "中宇产能表20260819.xlsx"
    master.write_bytes(b"master")
    candidate = output / "中宇产能表20260820.xlsx"
    candidate.write_bytes(b"server-computed")
    monkeypatch.setattr(config, "SOURCE_DIR", str(inbox))
    monkeypatch.setattr(config, "OUT_DIR", str(output))
    monkeypatch.setattr(main.config, "require_sources", lambda: {
        "master": str(master), "mes": "mes.xlsx", "tuyin": "tuyin.xlsx", "qlbg": None,
    })
    monkeypatch.setattr(main, "assemble_rows", lambda *_args, **_kwargs: complete_rows)
    monkeypatch.setattr(main, "export_copy", lambda *_args, **_kwargs: {
        "path": str(candidate),
        "success": True,
        "written": (
            [{"name": row["name"], "cell": "A1", "value": row["value"]} for row in complete_rows]
            + [{"name": row["name"] + "(日)", "cell": "B1", "value": row["value"]} for row in complete_rows[:6]]
        ),
        "skipped": [], "orders_fold": None, "week": {"created": False},
    })
    with TestClient(main.app) as client:
        response = client.post("/api/export", json={"date": "2026-08-19", "targets": {}})
    assert response.status_code == 200
    assert (inbox / "中宇产能表20260820.xlsx").read_bytes() == b"server-computed"


def test_export_request_rejects_rows_field():
    with TestClient(main.app) as client:
        response = client.post("/api/export", json={
            "date": "2026-08-19", "targets": {}, "rows": [{"name": "SP组装", "value": 999999}],
        })
    assert response.status_code == 422
