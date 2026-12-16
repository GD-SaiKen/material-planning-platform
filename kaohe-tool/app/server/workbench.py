"""计划工作台：读取已经同步的看板，按工单追加独立的跟进记录。"""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from . import config


@lru_cache(maxsize=2)
def _read_board(path, file_version):
    html = path.read_text(encoding="utf-8")
    decoder = json.JSONDecoder()

    def field(name):
        match = re.search(r"^(?:let|var)\s+" + name + r"\s*=\s*", html, re.MULTILINE)
        if not match:
            raise ValueError("日欠料看板缺少数据字段 " + name)
        return decoder.raw_decode(html, match.end())[0]

    return {"source": field("SRC"), "date": field("DATA_DATE"), "orders": field("D"),
            "items": field("S"), "revision": hashlib.sha256(html.encode("utf-8")).hexdigest()}


def snapshot(cfg):
    path = Path(cfg["outdir"]) / "kanban" / config.KANBAN_BOARD_NAME
    try:
        stat = path.stat()
        return _read_board(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
    except FileNotFoundError:
        return {"source": "", "date": "", "orders": [], "items": [], "revision": ""}


def _database():
    os.makedirs(config.STATE_DIR, exist_ok=True)
    conn = sqlite3.connect(os.path.join(config.STATE_DIR, "workbench.sqlite3"))
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, work_order TEXT NOT NULL,
        target TEXT NOT NULL, author TEXT NOT NULL, expected TEXT NOT NULL,
        note TEXT NOT NULL, created TEXT NOT NULL, revision TEXT NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS feedback_order ON feedback(work_order, id)")
    return conn


def history(order):
    with closing(_database()) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT target, author, expected, note, created FROM feedback "
            "WHERE work_order=? ORDER BY id DESC", (order,))]


def append(cfg, payload):
    if not isinstance(payload, dict):
        raise ValueError("请提交跟进记录")

    def value(key, limit):
        raw = payload.get(key, "")
        if not isinstance(raw, str) or len(raw) > limit:
            raise ValueError("跟进字段格式或长度有误")
        return raw.strip()

    order, target = value("order", 150), value("target", 150)
    author, note = value("author", 60), value("note", 1000)
    expected, request_id = value("expected", 10), value("requestId", 80)
    revision = value("revision", 64)
    if not (order and author and note and re.fullmatch(r"[a-zA-Z0-9-]{12,80}", request_id)):
        raise ValueError("请填写工单、登记人和跟进情况")
    if expected:
        if date.fromisoformat(expected).isoformat() != expected:
            raise ValueError("预计日期格式应为 YYYY-MM-DD")
    values = (order, target, author, expected, note, revision)
    with closing(_database()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute("SELECT work_order, target, author, expected, note, revision "
                                "FROM feedback WHERE request_id=?", (request_id,)).fetchone()
        if previous is not None:
            if tuple(previous) != values:
                raise ValueError("提交标识已使用，请重新打开工单")
            return
        board = snapshot(cfg)
        if revision != board["revision"]:
            raise ValueError("看板已经更新，请刷新工作台后核对工单")
        if sum(row["工单号"] == order for row in board["orders"]) != 1:
            raise ValueError("工单缺失或重号，请先核对来源")
        targets = {"车间 · 印刷", "车间 · 涂装"}
        targets.update("跟进人 · " + row["人员"] for row in board["items"]
                       if row["工单号"] == order and row.get("人员"))
        if target not in targets:
            raise ValueError("请选择该工单已有跟进人或涂印车间")
        conn.execute("INSERT INTO feedback "
                     "(work_order,target,author,expected,note,revision,request_id,created) "
                     "VALUES (?,?,?,?,?,?,?,?)",
                     values + (request_id, datetime.now().isoformat(timespec="seconds")))
