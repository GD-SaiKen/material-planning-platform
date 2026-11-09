# -*- coding: utf-8 -*-
"""引擎结果 JSON 的写出与表格裁剪。"""
import json
import os

MAX_ROWS = 200


def table(table_id, title, columns, rows, empty="暂无数据", note=""):
    """统一表格结构；超过 MAX_ROWS 只保留前 MAX_ROWS 行并标记截断。"""
    rows = list(rows or [])
    kept = rows[:MAX_ROWS]
    return {
        "id": table_id,
        "title": title,
        "columns": columns,
        "rows": kept,
        "total": len(rows),
        "truncated": len(rows) > len(kept),
        "empty": empty,
        "note": note,
    }


def warning(text, level="warn"):
    return {"level": level, "text": text}


def output(path):
    return {"name": os.path.basename(path), "path": os.path.abspath(path)}


def write(path, payload):
    payload = dict(payload or {})
    payload.setdefault("ok", True)
    payload.setdefault("tables", [])
    payload.setdefault("warnings", [])
    payload.setdefault("outputs", [])
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)
