# -*- coding: utf-8 -*-
"""统一视图契约：所有模块共用一套字段，前端只写一个渲染器。

{
  "ok": bool, "module": str, "title": str, "error": str, "elapsed": float,
  "summary": {"kpis": [{label, value, unit, note, type, tone}]},
  "facts": {...},
  "tables": [{id, title, columns:[{key,label,type}], rows:[...],
              total, truncated, empty, note}],
  "warnings": [{level, text}],
  "outputs": [{name, size, url}],
  "log": str, "preview": bool
}
"""
from __future__ import annotations

from urllib.parse import quote

MAX_ROWS = 200

_TONES = ("default", "success", "warn", "danger", "info")


def _text(value):
    return "" if value is None else str(value)


def _kpis(result):
    raw = result.get("kpis")
    if not raw:
        summary = result.get("summary")
        raw = summary.get("kpis") if isinstance(summary, dict) else None
    out = []
    for item in raw or []:
        if not isinstance(item, dict) or not item.get("label"):
            continue
        tone = item.get("tone") or "default"
        out.append({
            "label": _text(item.get("label")),
            "value": item.get("value"),
            "unit": _text(item.get("unit")),
            "note": _text(item.get("note")),
            "type": _text(item.get("type") or "int"),
            "tone": tone if tone in _TONES else "default",
        })
    return out


def _columns(raw):
    out = []
    for item in raw or []:
        if isinstance(item, str):
            out.append({"key": item, "label": item, "type": "text"})
        elif isinstance(item, dict) and item.get("key"):
            out.append({
                "key": item["key"],
                "label": _text(item.get("label") or item["key"]),
                "type": _text(item.get("type") or "text"),
            })
    return out


def _table(raw, index):
    rows = [r for r in (raw.get("rows") or []) if isinstance(r, dict)]
    kept = rows[:MAX_ROWS]
    return {
        "id": _text(raw.get("id") or ("t%d" % index)),
        "title": _text(raw.get("title") or ("表 %d" % index)),
        "columns": _columns(raw.get("columns")),
        "rows": kept,
        "total": int(raw.get("total") or len(rows)),
        "truncated": bool(raw.get("truncated")) or len(rows) > len(kept),
        "empty": _text(raw.get("empty") or "暂无数据"),
        "note": _text(raw.get("note")),
    }


def _warnings(result, module):
    out = []
    for item in result.get("warnings") or []:
        if isinstance(item, str):
            out.append({"level": "warn", "text": item})
        elif isinstance(item, dict) and item.get("text"):
            level = item.get("level") or "warn"
            out.append({"level": level if level in ("info", "warn", "error") else "warn",
                        "text": _text(item["text"])})
    return out


def _outputs(result, module):
    out = []
    for item in result.get("outputs") or []:
        name = _text(item.get("name")) if isinstance(item, dict) else _text(item)
        if not name:
            continue
        out.append({
            "name": name,
            "size": item.get("size") if isinstance(item, dict) else None,
            "url": "/api/download?module=%s&name=%s" % (quote(module), quote(name)),
        })
    return out


def normalize(result, elapsed=0.0, module="", title="", log=""):
    result = result if isinstance(result, dict) else {}
    tables = [_table(raw, i + 1) for i, raw in enumerate(result.get("tables") or [])
              if isinstance(raw, dict)]
    return {
        "ok": bool(result.get("ok")),
        "module": module,
        "title": title or _text(result.get("title")),
        "error": _text(result.get("error")),
        "elapsed": round(float(elapsed or result.get("elapsed") or 0.0), 1),
        "summary": {"kpis": _kpis(result)},
        "facts": result.get("facts") if isinstance(result.get("facts"), dict) else {},
        "tables": tables,
        "warnings": _warnings(result, module),
        "outputs": _outputs(result, module),
        "log": (log or "")[-4000:],
        "preview": bool(result.get("preview")),
    }
