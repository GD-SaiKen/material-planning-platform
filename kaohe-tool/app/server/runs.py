# -*- coding: utf-8 -*-
"""运行记录（JSONL）。

每次运行追加一行；只存文件名与摘要，不存工作簿内容，不存完整 traceback。
超过保留上限时用临时文件原子替换，避免写坏。
"""
from __future__ import annotations

import json
import os
import threading
import time

from . import config

_LOCK = threading.Lock()


def _basename(path):
    return str(path or "").replace("\\", "/").rsplit("/", 1)[-1]


def make_entry(module, ok, elapsed, files=None, outputs=None,
               error="", warnings=None, extra=None):
    entry = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "module": module,
        "ok": bool(ok),
        "elapsed": round(float(elapsed or 0.0), 1),
        "files": [_basename(f) for f in (files or []) if f],
        "outputs": [_basename(o) for o in (outputs or []) if o],
        "error": str(error or "")[:500],
        "warnings": len(warnings or []),
    }
    if extra:
        for key, value in extra.items():
            if key not in entry:
                entry[key] = value
    return entry


def _read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [line.rstrip("\n") for line in f if line.strip()]
    except (IOError, OSError):
        return []


def append(entry, path=None, keep=None):
    """追加一行；超过 keep 条时只保留最新的。返回写入后的总行数。"""
    path = path or config.RUNS_PATH
    keep = keep or config.MAX_RUNS
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except (IOError, OSError):
        pass

    with _LOCK:
        lines = _read_lines(path)
        lines.append(json.dumps(entry, ensure_ascii=False))
        if len(lines) > keep:
            lines = lines[-keep:]
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
        return len(lines)


def append_upload(name, size, sha256, target_dir, client="", module="", path=None):
    """上传审计：只记元数据（文件名/大小/hash/目录/客户端），不记文件内容。"""
    entry = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "name": str(name or ""),
        "size": int(size or 0),
        "sha256": str(sha256 or ""),
        "dir": str(target_dir or ""),
        "client": str(client or ""),
        "module": str(module or ""),
    }
    return append(entry, path=path or config.UPLOADS_PATH, keep=config.MAX_UPLOADS)


def read_uploads(limit=100, path=None):
    """按时间倒序返回最近的上传记录。"""
    return read(module=None, limit=limit, path=path or config.UPLOADS_PATH)


def read(module=None, limit=50, path=None):
    """按时间倒序返回最近 limit 条；module 为空表示不过滤。"""
    path = path or config.RUNS_PATH
    limit = max(1, int(limit or 50))
    items = []
    for line in reversed(_read_lines(path)):
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        if module and item.get("module") != module:
            continue
        items.append(item)
        if len(items) >= limit:
            break
    return items
