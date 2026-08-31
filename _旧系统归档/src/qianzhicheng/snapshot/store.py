"""每日快照存储(SQLite)。为二期一切分析能力做地基。"""

import sqlite3
import json
from datetime import date
from pathlib import Path


DB_PATH = Path(__file__).parent.parent.parent.parent / "data" / "snapshots.db"


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_snapshot (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_date TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            rikaohe_data TEXT,      -- JSON: {部门: {值, 目标, 达标}}
            mes_output TEXT,         -- JSON: {SP: int, BC: int, LP: int}
            dingdan_stats TEXT,      -- JSON: {刷新, 新增, 保留, 总}
            qlbg_count INTEGER,
            warnings TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_snapshot(
    target_date: date,
    rikaohe_grid: dict,
    mes_output: dict[str, int],
    dingdan_summary: dict,
    qlbg_count: int,
    warnings: list[str],
) -> None:
    init_db()
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
        "INSERT INTO daily_snapshot (target_date, rikaohe_data, mes_output, dingdan_stats, qlbg_count, warnings) VALUES (?,?,?,?,?,?)",
        (
            target_date.isoformat(),
            json.dumps(rikaohe_grid, ensure_ascii=False, default=str),
            json.dumps(mes_output, ensure_ascii=False),
            json.dumps(dingdan_summary, ensure_ascii=False),
            qlbg_count,
            json.dumps(warnings, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()


def recent_snapshots(days: int = 30) -> list[dict]:
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.execute(
        "SELECT target_date, created_at, mes_output, dingdan_stats FROM daily_snapshot ORDER BY id DESC LIMIT ?",
        (days,),
    )
    rows = [
        {"target_date": r[0], "created_at": r[1], "mes_output": r[2], "dingdan_stats": r[3]}
        for r in cur.fetchall()
    ]
    conn.close()
    return rows
