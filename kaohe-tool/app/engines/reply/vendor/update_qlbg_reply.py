# -*- coding: utf-8 -*-
"""
采购日欠料回复更新 —— 把「采购欠料日回复YYYYMMDD.xlsx」的回复，写进
「QLBG按人员RENA - 欠料」表的各采购员「回复确认」列，输出文件按当天日期命名。

匹配键：来源 `齐套回复NEW.作业单`  ↔  目标 `销售订单序号` 列（1:1，两侧唯一）
写入门槛：该采购员在该订单的品号列不是 "OK"（="OK" 表示该采购员无欠料）
输出命名：QLBG按人员RENA - 欠料YYYYMMDD.xlsx

用法：
    python update_qlbg_reply.py                                   # 自动找源与底稿，日期=今天
    python update_qlbg_reply.py --source "采购欠料日回复20261106.xlsx"
    python update_qlbg_reply.py --master "QLBG按人员RENA - 欠料.xlsx" --date 2026-11-07
    python update_qlbg_reply.py --dry-run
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
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
except ImportError:
    print(json.dumps({"ok": False, "reason": "缺少 openpyxl，请先 pip install openpyxl"}, ensure_ascii=False))
    sys.exit(2)

DEFAULT_INBOX = r"D:\kaohe\data\inbox"
DEFAULT_OUTDIR = r"D:\kaohe\data\欠料回复"
MASTER_PATTERN = "QLBG按人员RENA*.xlsx"
SRC_PATTERN = "采购欠料日回复*.xlsx"
SRC_SHEET = "齐套回复NEW"
OUT_PREFIX = "QLBG按人员RENA - 欠料"

# 品号列里表示「该采购员此单无欠料」的占位值
NO_SHORTAGE = {"OK", "", "-", "--", "---", "无", "/"}


# ------------------------------------------------------------------ 工具

def name_date(path):
    m = re.search(r"(20\d{6})", os.path.basename(path))
    if not m:
        return None
    s = m.group(1)
    try:
        return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    except ValueError:
        return None


def clean(p):
    return [p for p in p if p and not os.path.basename(p).startswith("~$")]


def pick_latest(cands):
    cands = clean(cands)
    if not cands:
        return None
    return max(cands, key=lambda p: (name_date(p) or dt.date(1900, 1, 1), os.path.getmtime(p)))


def find_source(inbox):
    return pick_latest(glob.glob(os.path.join(inbox, SRC_PATTERN)))


def find_master(inbox, outdir, exclude=None):
    cands = glob.glob(os.path.join(inbox, MASTER_PATTERN)) + glob.glob(os.path.join(outdir, MASTER_PATTERN))
    if exclude:
        cands = [c for c in cands if os.path.abspath(c) != os.path.abspath(exclude)]
    return pick_latest(cands)


def to_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", v.strip())
        if m:
            try:
                return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
    return None


# ------------------------------------------------------------------ 结构识别

def detect_layout(ws):
    """从表里认出表头行、销售订单序号列、以及各采购员的三个列块。"""
    hdr_row = None
    for r in range(1, min(ws.max_row, 12) + 1):
        vals = [str(ws.cell(row=r, column=c).value or "").strip() for c in range(1, ws.max_column + 1)]
        if "销售订单序号" in vals and "回复确认" in vals:
            hdr_row = r
            break
    if hdr_row is None:
        raise RuntimeError("没找到表头行（需同时含「销售订单序号」和「回复确认」）")

    hdrs = [str(ws.cell(row=hdr_row, column=c).value or "").strip() for c in range(1, ws.max_column + 1)]
    order_col = hdrs.index("销售订单序号") + 1
    name_row = hdr_row - 1

    blocks = {}
    for c in range(1, ws.max_column - 1):
        nm = ws.cell(row=name_row, column=c).value
        if nm is None or str(nm).strip() == "":
            continue
        trio = [str(ws.cell(row=hdr_row, column=c + k).value or "").strip() for k in (0, 1, 2)]
        if trio == ["欠料信息A", "欠料信息B", "回复确认"]:
            blocks[str(nm).strip()] = {"start": c, "info_a": c, "info_b": c + 1, "reply": c + 2}
    if not blocks:
        raise RuntimeError(f"没识别到采购员列块（表头行 {hdr_row}，姓名行 {name_row}）")
    return hdr_row, order_col, blocks


def read_source(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    if SRC_SHEET not in wb.sheetnames:
        raise RuntimeError(f"源文件缺少工作表「{SRC_SHEET}」，实际有：{wb.sheetnames}")
    ws = wb[SRC_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise RuntimeError(f"「{SRC_SHEET}」是空表")
    hdr = [str(h).strip() if h is not None else "" for h in rows[0]]
    if "作业单" not in hdr:
        raise RuntimeError(f"「{SRC_SHEET}」缺少「作业单」列，实际表头：{hdr}")
    i_order = hdr.index("作业单")

    # 采购员列 = 「回复X」左边的姓名列
    pairs = []
    for j, h in enumerate(hdr):
        if h.startswith("回复") and j > 0:
            who = re.sub(r"\d+$", "", hdr[j - 1].strip())
            if who and who != "回复":
                pairs.append((who, j - 1, j))
    if not pairs:
        raise RuntimeError(f"「{SRC_SHEET}」没找到「采购员 + 回复X」列对，表头：{hdr}")

    data = {}
    all_orders = []
    stat = defaultdict(lambda: {"cells": 0, "with_pin": 0, "empty_reply": 0})
    for r in rows[1:]:
        if not r or r[i_order] in (None, ""):
            continue
        o = str(r[i_order]).strip()
        all_orders.append(o)
        rec = {}
        for who, jp, jr in pairs:
            pin = r[jp] if jp < len(r) else None
            rep = r[jr] if jr < len(r) else None
            pin_s = str(pin).strip() if pin is not None else ""
            if pin_s.upper() in NO_SHORTAGE:
                continue          # 该采购员此单无欠料
            stat[who]["with_pin"] += 1
            if rep is None or str(rep).strip() == "":
                stat[who]["empty_reply"] += 1
                continue
            rec[who] = rep
        if rec:
            data[o] = rec
    return data, all_orders, [p[0] for p in pairs], dict(stat)


# ------------------------------------------------------------------ 主流程

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", help="底稿：QLBG按人员RENA - 欠料 系列表")
    ap.add_argument("--source", help="采购欠料日回复YYYYMMDD.xlsx 的完整路径")
    ap.add_argument("--inbox", default=DEFAULT_INBOX, help=f"源文件目录（默认 {DEFAULT_INBOX}）")
    ap.add_argument("--outdir", default=DEFAULT_OUTDIR, help=f"产物目录（默认 {DEFAULT_OUTDIR}）")
    ap.add_argument("--date", help="更新日期 YYYY-MM-DD（默认今天，用于文件名与 A1 标注）")
    ap.add_argument("--no-clear", action="store_true", help="写之前不清空目标回复列（默认先清后写，避免残留旧值）")
    ap.add_argument("--skip-unpaired", action="store_true", help="目标该采购员欠料信息为空时不写（还原 11-07 手工口径）")
    ap.add_argument("--dry-run", action="store_true", help="只算不写文件")
    args = ap.parse_args()

    stat_date = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    out_name = f"{OUT_PREFIX}{stat_date:%Y%m%d}.xlsx"
    out_path = os.path.join(args.outdir, out_name)

    src = args.source or find_source(args.inbox)
    if not src or not os.path.exists(src):
        print(json.dumps({"ok": False, "reason": f"{args.inbox} 下没有「{SRC_PATTERN}」，今天还没放文件"},
                         ensure_ascii=False))
        return 1
    master = args.master or find_master(args.inbox, args.outdir, exclude=out_path)
    if not master or not os.path.exists(master):
        print(json.dumps({"ok": False, "reason": f"没找到底稿「{MASTER_PATTERN}」，请用 --master 指定"},
                         ensure_ascii=False))
        return 1

    try:
        data, all_orders, buyers, src_stat = read_source(src)
    except PermissionError:
        print(json.dumps({"ok": False, "reason": f"源文件被占用，请先关闭 Excel：{src}"}, ensure_ascii=False))
        return 1

    try:
        wb = openpyxl.load_workbook(master)
    except PermissionError:
        print(json.dumps({"ok": False, "reason": f"底稿被占用，请先关闭 Excel：{master}"}, ensure_ascii=False))
        return 1

    ws = wb.worksheets[0]
    hdr_row, order_col, blocks = detect_layout(ws)

    # 目标：作业单 -> 行号
    row_of = {}
    for r in range(hdr_row + 1, ws.max_row + 1):
        v = ws.cell(row=r, column=order_col).value
        if v is None or str(v).strip() == "":
            continue
        row_of[str(v).strip()] = r

    used = [b for b in buyers if b in blocks]
    missing_blocks = [b for b in buyers if b not in blocks]

    written = defaultdict(int)
    cleared = 0
    unpaired = defaultdict(int)
    unpaired_total = 0
    reply_fmt = "yyyy-mm-dd"

    # 只处理来源里出现过的订单：先把这 8 个列的旧值清掉，再按来源写回，
    # 避免「昨天有回复、今天欠料清了」留下残值。
    for o in all_orders:
        r = row_of.get(o)
        if r is None:
            continue
        rec = data.get(o, {})
        for who in used:
            b = blocks[who]
            cell = ws.cell(row=r, column=b["reply"])
            val = rec.get(who)
            if val is None:
                if not args.no_clear and cell.value not in (None, ""):
                    cleared += 1
                    cell.value = None
                continue
            a = ws.cell(row=r, column=b["info_a"]).value
            bb = ws.cell(row=r, column=b["info_b"]).value
            pair_ok = not ((a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == ""))
            if not pair_ok:
                unpaired_total += 1
                unpaired[who] += 1          # 统计用：不受 --skip-unpaired 影响
                if args.skip_unpaired:
                    continue
            if not args.no_clear and cell.value not in (None, ""):
                cleared += 1
            cell.value = val
            if isinstance(val, (dt.date, dt.datetime)):
                cell.number_format = reply_fmt
            written[who] += 1

    # 订单级对齐情况
    src_orders = set(all_orders)
    unmatched = [o for o in all_orders if o not in row_of]
    kept = sum(1 for o in row_of if o not in src_orders)

    # 底稿版式体检
    warns = []
    if name_date(master) is None:
        warns.append(f"底稿文件名没有 8 位日期，可能是临时导出：{os.path.basename(master)}")
    prev = [p for p in glob.glob(os.path.join(args.outdir, OUT_PREFIX + "*.xlsx"))
            if os.path.abspath(p) != os.path.abspath(out_path)]
    if prev:
        prev_path = pick_latest(prev)
        try:
            pws = openpyxl.load_workbook(prev_path, read_only=True).worksheets[0]
            p_rows = 0
            for r in range(1, pws.max_row + 1):
                v = pws.cell(row=r, column=order_col).value
                if v not in (None, ""):
                    p_rows += 1
            if p_rows and len(row_of) != p_rows:
                warns.append(f"底稿订单行数 {len(row_of)} 与上次产物 {p_rows} 不一致"
                             f"（{os.path.basename(prev_path)}），请确认底稿是否选对")
        except Exception:
            pass
    if unmatched:
        warns.append(f"{len(unmatched)} 个作业单在底稿里找不到，可能是底稿版次较旧")

    # A1 标注更新日期
    if not args.dry_run:
        a1 = ws.cell(row=1, column=1)
        a1.value = f"更新日期 {stat_date:%Y-%m-%d}｜数据来源 {os.path.basename(src)}"
        a1.font = Font(size=9, color="808080", italic=True)

    summary = {
        "ok": True,
        "更新日期": stat_date.isoformat(),
        "输出文件": out_path,
        "底稿": master,
        "源文件": src,
        "识别列块": {k: get_column_letter(v["reply"]) for k, v in blocks.items()},
        "来源采购员": buyers,
        "目标缺列块": missing_blocks,
        "底稿尺寸": f"{ws.max_row}行×{ws.max_column}列",
        "底稿订单行数": len(row_of),
        "匹配订单": len(src_orders & set(row_of)),
        "来源订单数": len(src_orders),
        "来源订单未匹配": len(unmatched),
        "目标订单未被来源覆盖": kept,
        "写入单元格": sum(written.values()),
        "按人写入": dict(written),
        "按人未配对": dict(unpaired),
        "覆盖旧值": cleared,
        "目标欠料信息为空却有回复": unpaired_total,
        "未配对跳过": dict(unpaired) if args.skip_unpaired else "（未启用 --skip-unpaired，已照写）",
        "警告": warns,
        "dry_run": args.dry_run,
    }
    if unmatched:
        summary["未匹配样例"] = unmatched[:10]

    if args.dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    os.makedirs(args.outdir, exist_ok=True)
    try:
        wb.save(out_path)
    except PermissionError:
        print(json.dumps({"ok": False, "reason": f"输出文件被占用，请先关闭 Excel：{out_path}"}, ensure_ascii=False))
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
