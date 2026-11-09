# -*- coding: utf-8 -*-
"""
每日欠回复更新 —— 从「采购欠料日回复YYYYMMDD.xlsx」抽出未回复/逾期的欠料，
写入「欠回复跟进表.xlsx」，统计日期取运行当天（或 --date 指定）。

口径（与源台账「回复统计」一致）：
    欠回复 = 未回复(空白) + 回复异常(源台账判定的未复) + 逾期未回厂(回复日期 < 统计日期)
    已回复 = 交期回复是大写 OK，或回复日期 >= 统计日期
    回复率 = 已回复 ÷ 欠料款数

用法：
    python update_no_reply.py                 # 自动找最新源文件，统计日期=今天
    python update_no_reply.py --inbox D:/kaohe/data/inbox
    python update_no_reply.py --source "...xlsx" --date 2026-11-07
    python update_no_reply.py --dry-run       # 只算不写
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
from collections import defaultdict

try:
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print(json.dumps({"ok": False, "reason": "缺少 openpyxl，请先 pip install openpyxl"}, ensure_ascii=False))
    sys.exit(2)

DEFAULT_INBOX = r"D:\kaohe\data\inbox"
DEFAULT_OUT = r"D:\kaohe\data\欠回复跟进\欠回复跟进表.xlsx"
SRC_PATTERN = "采购欠料日回复*.xlsx"

SRC_SHEET = "欠料回复NEW"
STAT_SHEET = "回复统计"

S_DETAIL = "欠回复明细"
S_PERSON = "按人汇总"
S_TREND = "日趋势"
S_NOTE = "说明"

ST_EMPTY = "未回复"
ST_ABN = "回复异常"
ST_OVER = "逾期未回厂"

DETAIL_HEADERS = [
    ("序号", 6), ("统计日期", 12), ("数据日期", 12), ("采购员", 10), ("品号", 20),
    ("品名", 24), ("客户", 16), ("工厂机种", 14), ("累计欠料", 10), ("库存", 9),
    ("在途", 9), ("厂商名", 16), ("上线日期", 12), ("计划", 9),
    ("交期回复", 12), ("回复状态", 14), ("逾期天数", 9), ("距上线天数", 11), ("备注", 18),
]
PERSON_HEADERS = [
    ("统计日期", 12), ("数据日期", 12), ("采购员", 10), ("欠料款数", 10), ("已回复", 9),
    ("未复（回复异常）", 14), ("逾期未回厂", 12), ("欠回复合计", 11), ("回复率", 9),
    ("源台账齐套率", 13), ("较前一日变化", 13),
]
TREND_HEADERS = [
    ("统计日期", 12), ("数据日期", 12), ("欠料款数", 10), ("已回复", 9), ("未复", 9),
    ("逾期", 9), ("欠回复合计", 11), ("回复率", 9), ("较前日变化", 11), ("源文件", 40),
]

THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=11)
FILL_OVER = PatternFill("solid", fgColor="FFF2CC")
FILL_ABN = PatternFill("solid", fgColor="FCE4E4")
FILL_EMPTY = PatternFill("solid", fgColor="F2F2F2")


# ---------------------------------------------------------------- 工具

def to_date(v):
    """把单元格值转成 date，转不了返回 None。"""
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        s = v.strip()
        m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", s)
        if m:
            try:
                return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
    return None


def source_date_from_name(path):
    m = re.search(r"(20\d{6})", os.path.basename(path))
    if not m:
        return None
    s = m.group(1)
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))


def pick_source(inbox):
    cands = glob.glob(os.path.join(inbox, SRC_PATTERN))
    cands = [c for c in cands if not os.path.basename(c).startswith("~$")]
    if not cands:
        return None
    def key(p):
        d = source_date_from_name(p)
        return (d or dt.date(1900, 1, 1), os.path.getmtime(p))
    return max(cands, key=key)


# ---------------------------------------------------------------- 读源数据

def read_source(path, today):
    wb = openpyxl.load_workbook(path, data_only=True)
    if SRC_SHEET not in wb.sheetnames:
        raise RuntimeError(f"源文件缺少工作表「{SRC_SHEET}」，实际有：{wb.sheetnames}")
    ws = wb[SRC_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise RuntimeError(f"「{SRC_SHEET}」是空表")
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    need = ["品号", "采购员", "交期回复", "累计欠料"]
    miss = [n for n in need if n not in header]
    if miss:
        raise RuntimeError(f"「{SRC_SHEET}」表头缺少 {miss}，实际表头：{header}")
    ix = {h: i for i, h in enumerate(header) if h}

    def g(r, name):
        i = ix.get(name)
        return r[i] if i is not None and i < len(r) else None

    detail, person = [], defaultdict(lambda: {"total": 0, "ok": 0, "abn": 0, "over": 0})
    for r in rows[1:]:
        if not r or not r[ix["品号"]]:
            continue
        who = str(g(r, "采购员") or "").strip() or "（未指派）"
        raw = g(r, "交期回复")
        d = to_date(raw)
        st, over_days = None, None
        if d is not None:
            if d < today:
                st, over_days = ST_OVER, (today - d).days
            else:
                st = None  # 已回复，不属欠回复
        elif raw is not None and str(raw).strip().upper() == "OK":
            st = None
        elif str(raw or "").strip() == "":
            st = ST_EMPTY
        else:
            st = ST_ABN
        a = person[who]
        a["total"] += 1
        if st is None:
            a["ok"] += 1
        elif st == ST_OVER:
            a["over"] += 1
        else:
            a["abn"] += 1
        if st is None:
            continue
        online = to_date(g(r, "上线日期"))
        detail.append({
            "采购员": who,
            "品号": str(g(r, "品号") or "").strip(),
            "品名": str(g(r, "品名") or "").strip(),
            "客户": str(g(r, "客户") or "").strip(),
            "工厂机种": str(g(r, "工厂机种") or "").strip(),
            "累计欠料": num(g(r, "累计欠料")),
            "库存": num(g(r, "库存")),
            "在途": num(g(r, "在途")),
            "厂商名": str(g(r, "厂商名") or "").strip(),
            "上线日期": online,
            "计划": g(r, "计划"),
            "交期回复": d or raw,
            "回复状态": st,
            "逾期天数": over_days,
            "距上线天数": (online - today).days if online else None,
            "备注": "",
        })
    # 排序：逾期 → 回复异常 → 未回复；同类里逾期天数大的在前
    order = {ST_OVER: 0, ST_ABN: 1, ST_EMPTY: 2}
    detail.sort(key=lambda x: (order[x["回复状态"]], -(x["逾期天数"] or 0), x["采购员"], x["品号"]))
    return detail, person, header


def num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return v


def read_stat_sheet(path):
    """从源台账「回复统计」取每人 齐套率，用于汇总页参照列。"""
    out = {}
    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except Exception:
        return out
    if STAT_SHEET not in wb.sheetnames:
        return out
    ws = wb[STAT_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return out
    hdr_row = i_rate = None
    for i, r in enumerate(rows[:6]):
        for j, c in enumerate(r):
            s = str(c).strip() if c is not None else ""
            if s == "姓名" and hdr_row is None:
                hdr_row = i
            if "齐套率" in s:
                i_rate = j
    if hdr_row is None or i_rate is None:
        return out
    for r in rows[hdr_row + 1:]:
        if not r or r[0] is None:
            continue
        who = re.sub(r"\d+$", "", str(r[0]).strip())
        if not who or who == "采购部":
            continue
        v = r[i_rate] if i_rate < len(r) else None
        if isinstance(v, str) and v.strip().endswith("%"):
            try:
                v = float(v.strip().rstrip("%")) / 100
            except ValueError:
                continue
        if isinstance(v, (int, float)):
            out[who] = float(v)
    return out


# ---------------------------------------------------------------- 写表

def ensure_workbook(path):
    if os.path.exists(path):
        return openpyxl.load_workbook(path)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in (S_DETAIL, S_PERSON, S_TREND, S_NOTE):
        wb.create_sheet(name)
    return wb


def style_header(ws, headers, row=1):
    for i, (h, w) in enumerate(headers, start=1):
        c = ws.cell(row=row, column=i, value=h)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    ws.auto_filter.ref = f"A{row}:{get_column_letter(len(headers))}{row}"
    ws.row_dimensions[row].height = 26


def load_history(ws, ncol):
    """读回已有行（A 列为统计日期），用于按日期整段替换。"""
    hist = []
    for r in ws.iter_rows(min_row=2, max_col=ncol, values_only=True):
        if r[0] is None and all(v is None for v in r):
            continue
        hist.append(list(r))
    return hist


def write_rows(ws, headers, rows, date_fmt="yyyy-mm-dd"):
    ws.delete_rows(2, ws.max_row)
    for i, row in enumerate(rows, start=2):
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=v)
            c.border = BORDER
            c.font = Font(size=10)
            c.alignment = Alignment(vertical="center",
                                    horizontal="left" if isinstance(v, str) else "center",
                                    wrap_text=False)
            if isinstance(v, (dt.date, dt.datetime)):
                c.number_format = date_fmt


def write_note(wb, info):
    ws = wb[S_NOTE]
    ws.delete_rows(1, ws.max_row)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 70
    rows = [
        ("每日欠回复跟进表", ""),
        ("", ""),
        ("当前日期（自动）", None),
        ("最近更新（静态）", None),
        ("最近源文件", info["source"]),
        ("数据日期", info["data_date"]),
        ("", ""),
        ("—— 口径定义 ——", ""),
        ("欠回复", "未回复（空白）+ 回复异常（源台账判定：回复 OK 但实际欠料或未回复）+ 逾期未回厂（回复日期早于统计日期）"),
        ("已回复", "交期回复为大写 OK（以入库为准），或回复日期 ≥ 统计日期"),
        ("回复率", "已回复 ÷ 欠料款数"),
        ("逾期天数", "统计日期 − 交期回复日期，仅逾期行有值"),
        ("距上线天数", "上线日期 − 统计日期，负数表示上线日已过"),
        ("", ""),
        ("—— 使用说明 ——", ""),
        ("每日更新", "双击技能目录 run.bat，或在工作对话里说「每日欠回复更新」"),
        ("可重复执行", "同一天重复运行会整体替换该日数据，不会重复追加"),
        ("补录某天", "run.bat --date 2026-11-06 --source \"采购欠料日回复20261106.xlsx\""),
        ("", ""),
        ("—— 注意 ——", ""),
        ("1", "回复格式只能是「日期」或大写「OK」，其他文本一律按回复异常处理"),
        ("2", "统计日期取运行当天；数据日期取源文件名里的 8 位日期，两者不同时说明用的是前一天的源表"),
        ("3", "回复 OK 以实际入库为准，本表不校验库存与在途"),
    ]
    for i, (a, b) in enumerate(rows, start=1):
        ws.cell(row=i, column=1, value=a).font = TITLE_FONT if i == 1 else Font(size=10, bold=(b == ""))
        if b is not None:
            ws.cell(row=i, column=2, value=b).font = Font(size=10)
            ws.cell(row=i, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    # 自动日期
    c = ws.cell(row=3, column=2, value="=TODAY()")
    c.number_format = "yyyy-mm-dd"
    c.font = Font(size=10, bold=True, color="1F4E78")
    d = ws.cell(row=4, column=2, value=info["run_date"])
    d.number_format = "yyyy-mm-dd"
    ws.cell(row=1, column=1).font = Font(bold=True, size=13, color="1F4E78")


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="采购欠料日回复YYYYMMDD.xlsx 的完整路径")
    ap.add_argument("--inbox", default=DEFAULT_INBOX, help=f"源文件目录（默认 {DEFAULT_INBOX}）")
    ap.add_argument("--out", default=DEFAULT_OUT, help=f"跟进表路径（默认 {DEFAULT_OUT}）")
    ap.add_argument("--date", help="统计日期 YYYY-MM-DD（默认今天）")
    ap.add_argument("--dry-run", action="store_true", help="只计算不写文件")
    args = ap.parse_args()

    stat_date = dt.date.fromisoformat(args.date) if args.date else dt.date.today()

    src = args.source or pick_source(args.inbox)
    if not src:
        print(json.dumps({"ok": False, "reason": f"{args.inbox} 下没有找到「{SRC_PATTERN}」，今天还没放文件"},
                         ensure_ascii=False))
        return 1
    if not os.path.exists(src):
        print(json.dumps({"ok": False, "reason": f"源文件不存在：{src}"}, ensure_ascii=False))
        return 1

    data_date = source_date_from_name(src)
    try:
        detail, person, _hdr = read_source(src, stat_date)
    except PermissionError:
        print(json.dumps({"ok": False, "reason": f"源文件被占用，请先关闭 Excel：{src}"}, ensure_ascii=False))
        return 1
    rates = read_stat_sheet(src)
    # 台账里出现但本次没欠料记录的采购员也补 0 行，保持人员齐全
    for who in rates:
        person.setdefault(who, {"total": 0, "ok": 0, "abn": 0, "over": 0})

    tot = {"total": sum(p["total"] for p in person.values()),
           "ok": sum(p["ok"] for p in person.values()),
           "abn": sum(p["abn"] for p in person.values()),
           "over": sum(p["over"] for p in person.values())}
    tot["no_reply"] = tot["abn"] + tot["over"]

    # ---- 历史（同日替换）
    wb = ensure_workbook(args.out)
    for name, hdrs in ((S_DETAIL, DETAIL_HEADERS), (S_PERSON, PERSON_HEADERS), (S_TREND, TREND_HEADERS)):
        ws = wb[name]
        if ws.max_row <= 1:
            style_header(ws, hdrs)
    hist_detail = load_history(wb[S_DETAIL], len(DETAIL_HEADERS))
    hist_person = load_history(wb[S_PERSON], len(PERSON_HEADERS))
    hist_trend = load_history(wb[S_TREND], len(TREND_HEADERS))
    key = stat_date
    hist_detail = [r for r in hist_detail if to_date(r[1]) != key]
    hist_person = [r for r in hist_person if to_date(r[0]) != key]
    hist_trend = [r for r in hist_trend if to_date(r[0]) != key]

    # ---- 明细行
    new_detail = []
    for i, d in enumerate(detail, start=1):
        new_detail.append([
            i, stat_date, data_date, d["采购员"], d["品号"], d["品名"], d["客户"], d["工厂机种"],
            d["累计欠料"], d["库存"], d["在途"], d["厂商名"], d["上线日期"], d["计划"],
            d["交期回复"], d["回复状态"], d["逾期天数"], d["距上线天数"], d["备注"],
        ])
    all_detail = sorted(hist_detail + new_detail, key=lambda r: (to_date(r[1]) or dt.date(1900, 1, 1), r[0] or 0))
    for i, r in enumerate(all_detail, start=1):
        r[0] = i

    # ---- 按人汇总
    new_person = []
    for who in sorted(person, key=lambda k: (-(person[k]["abn"] + person[k]["over"]), k)):
        p = person[who]
        no_reply = p["abn"] + p["over"]
        new_person.append([
            stat_date, data_date, who, p["total"], p["ok"], p["abn"], p["over"], no_reply,
            (p["ok"] / p["total"]) if p["total"] else None, rates.get(who), None,
        ])
    all_person = hist_person + new_person

    # ---- 日趋势
    prev_trend = sorted([r for r in hist_trend if (to_date(r[0]) or dt.date(1900, 1, 1)) < stat_date],
                        key=lambda r: to_date(r[0]))
    prev_no_reply = prev_trend[-1][6] if prev_trend else None
    delta = (tot["no_reply"] - prev_no_reply) if isinstance(prev_no_reply, (int, float)) else None
    new_trend = [[stat_date, data_date, tot["total"], tot["ok"], tot["abn"], tot["over"],
                  tot["no_reply"], (tot["ok"] / tot["total"]) if tot["total"] else None,
                  delta, os.path.basename(src)]]
    all_trend = sorted(hist_trend + new_trend, key=lambda r: to_date(r[0]) or dt.date(1900, 1, 1))

    # 补齐「较前一日变化」
    all_person.sort(key=lambda r: (to_date(r[0]) or dt.date(1900, 1, 1), r[2]))
    prev_by_person = {}
    for r in all_person:
        d0 = to_date(r[0])
        if d0 == stat_date:
            r[10] = (r[7] - prev_by_person[r[2]]) if r[2] in prev_by_person else None
        else:
            prev_by_person[r[2]] = r[7]

    def _s(v):
        return v.strftime("%Y-%m-%d") if isinstance(v, (dt.date, dt.datetime)) else v

    detail_rows = [
        {"采购员": r[3], "品号": r[4], "客户": r[6], "累计欠料": r[8],
         "交期回复": _s(r[14]), "回复状态": r[15],
         "逾期天数": r[16], "距上线天数": r[17]}
        for r in new_detail
    ]
    person_rows = [
        {"采购员": r[2], "欠料款数": r[3], "已回复": r[4], "未复": r[5],
         "逾期": r[6], "欠回复": r[7]}
        for r in new_person
    ]

    summary = {
        "ok": True,
        "统计日期": stat_date.isoformat(),
        "数据日期": data_date.isoformat() if data_date else None,
        "源文件": src,
        "输出": args.out,
        "欠料款数": tot["total"],
        "已回复": tot["ok"],
        "未复": tot["abn"],
        "逾期": tot["over"],
        "欠回复合计": tot["no_reply"],
        "回复率": round(tot["ok"] / tot["total"], 4) if tot["total"] else None,
        "较前日": delta,
        "按人": {r[2]: {"欠回复": r[7], "未复": r[5], "逾期": r[6]} for r in new_person},
        "明细": detail_rows,
        "按人明细": person_rows,
        "dry_run": args.dry_run,
    }

    if args.dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    ws = wb[S_DETAIL]
    ws.delete_rows(2, ws.max_row)
    write_rows(ws, DETAIL_HEADERS, all_detail)
    # 状态着色
    fill_map = {ST_OVER: FILL_OVER, ST_ABN: FILL_ABN, ST_EMPTY: FILL_EMPTY}
    for i, r in enumerate(all_detail, start=2):
        st = r[15]
        if st in fill_map:
            ws.cell(row=i, column=16).fill = fill_map[st]
        for j in (9, 10, 11):
            ws.cell(row=i, column=j).number_format = "#,##0"
    ws.freeze_panes = "A2"

    ws = wb[S_PERSON]
    ws.delete_rows(2, ws.max_row)
    write_rows(ws, PERSON_HEADERS, all_person)
    for i, r in enumerate(all_person, start=2):
        for j in (9, 10):
            ws.cell(row=i, column=j).number_format = "0.0%"
        ws.cell(row=i, column=4).number_format = "0"
        if to_date(r[0]) == stat_date:
            for j in range(1, len(PERSON_HEADERS) + 1):
                ws.cell(row=i, column=j).font = Font(size=10, bold=True)
    ws.freeze_panes = "A2"

    ws = wb[S_TREND]
    ws.delete_rows(2, ws.max_row)
    write_rows(ws, TREND_HEADERS, all_trend)
    for i, r in enumerate(all_trend, start=2):
        ws.cell(row=i, column=8).number_format = "0.0%"
        if to_date(r[0]) == stat_date:
            for j in range(1, len(TREND_HEADERS) + 1):
                ws.cell(row=i, column=j).font = Font(size=10, bold=True)
    ws.freeze_panes = "A2"

    write_note(wb, {"source": src, "data_date": data_date, "run_date": dt.date.today()})

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    wb.save(args.out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
