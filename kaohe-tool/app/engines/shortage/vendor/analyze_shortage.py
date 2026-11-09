#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""前车间欠料分析 —— 注塑件欠料跟进表 → 涂装/组装分列汇总 + 处理方案。

用法：
    python analyze_shortage.py --src 注塑件欠料跟进20261106.xlsx
    python analyze_shortage.py --src xxx.xlsx --date 2026-11-06 --out 欠料分析_涂装与组装分开_20261106.xlsx

口径（与《欠料分析_涂装与组装分开_20261104》一致）：
    * 涂装类 = 欠料信息A列；组装类 = 欠料信息B列
    * 欠料是累计值：同一料号取最大值，不累加
    * 处理方案 = 毛坯结存 + 排产（上模日期/计划数/未生产）组合判断，7 类
    * 记录值区间按**机种**分别记录（2026-11-06 起）
表结构一律按表头文字识别，不写死行号/列号。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from collections import Counter, OrderedDict, defaultdict

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.cell_range import CellRange

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATE = os.path.join(HERE, "..", "assets", "模板_欠料分析_涂装与组装分开.xlsx")
QQ = "#,##0"
NCOL = 13
MAX_MODEL_LINES = 3          # 记录值区间最多列几个机种
CATS = ["毛坯加工", "毛坯加工+待上模", "毛坯不足+排产", "毛坯不足无排产",
        "已过上模日", "未到上模日", "无来源"]

CAT_DESC = {
    "毛坯加工": "有毛坯且够，直接安排加工",
    "毛坯加工+待上模": "有毛坯且够，但排产还有未生产的，需同步上模",
    "毛坯不足+排产": "毛坯不够，缺的部分靠排产",
    "毛坯不足无排产": "毛坯不够又没排产，最急需补",
    "已过上模日": "无毛坯，上模日期已过仍未生产",
    "未到上模日": "无毛坯，还没到上模日期，盯上模时间",
    "无来源": "无毛坯无排产，需补料或改单",
}

# 模板里没有这些分类时用的兜底配色（与模板同色系）
FALLBACK_STYLE = {
    "毛坯加工": ("FFE2EFDA", "FF000000", False),
    "毛坯加工+待上模": ("FFE2EFDA", "FF000000", False),
    "毛坯不足+排产": ("FFFFF2CC", "FF000000", False),
    "毛坯不足无排产": ("FFFFF2CC", "FF000000", False),
    "已过上模日": ("FFFFC7CE", "FF9C0006", True),
    "未到上模日": ("FFDDEBF7", "FF1F4E78", True),
    "无来源": ("FFF8CBAD", "FF833C00", True),
}


def f(n):
    return f"{int(round(n)):,}"


def md(d):
    return d.strftime("%m/%d") if d else "—"


# --------------------------------------------------------------------------- #
# 1. 结构识别
# --------------------------------------------------------------------------- #
def find_sheet(wb, keyword):
    for ws in wb.worksheets:
        if keyword in ws.title:
            return ws
    raise SystemExit(f"找不到包含「{keyword}」的工作表，现有：{wb.sheetnames}")


def header_row(ws, must_have, max_scan=12):
    """返回 (表头行号, {表头文字: 列号})。"""
    for r in range(1, min(max_scan, ws.max_row) + 1):
        cells = {}
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if isinstance(v, str) and v.strip():
                cells[re.sub(r"\s+", "", v)] = c
        if all(any(k in name for name in cells) for k in must_have):
            return r, cells
    raise SystemExit(f"在 {ws.title} 前 {max_scan} 行找不到表头：{must_have}")


def col_of(cells, *aliases):
    """先精确匹配表头，再退化为包含匹配（避免「客户」命中「客户交期」）。"""
    for a in aliases:
        for name, c in cells.items():
            if name == a:
                return c
    for a in aliases:
        for name, c in cells.items():
            if a in name:
                return c
    return None


# --------------------------------------------------------------------------- #
# 2. 读源数据
# --------------------------------------------------------------------------- #
TOKEN_SPLIT = re.compile(r"[\n\r,]+")


def read_shortage(wb):
    ws = find_sheet(wb, "欠料明细")
    hr, cells = header_row(ws, ["工单号", "欠料信息"])
    c_mat_a = col_of(cells, "欠料信息A")
    c_mat_b = col_of(cells, "欠料信息B")
    c_order = col_of(cells, "工单号")
    c_cust = col_of(cells, "客户")
    c_model = col_of(cells, "机种")
    if not (c_mat_a and c_mat_b):
        raise SystemExit("欠料明细表头里找不到「欠料信息A / 欠料信息B」")

    recs = {"涂装": [], "组装": []}
    bad = []
    for r in range(hr + 1, ws.max_row + 1):
        order = str(ws.cell(r, c_order).value or "").strip() if c_order else ""
        cust = str(ws.cell(r, c_cust).value or "").strip() if c_cust else ""
        model = str(ws.cell(r, c_model).value or "").strip() if c_model else ""
        for col, key in ((c_mat_a, "涂装"), (c_mat_b, "组装")):
            v = ws.cell(r, col).value
            if v is None:
                continue
            for tok in TOKEN_SPLIT.split(str(v)):
                s = tok.strip()
                if not s:
                    continue
                mat = s.split("---")[0].strip()
                nums = re.findall(r"-?\d[\d,]*", s[len(mat):])
                if not mat or not nums:
                    bad.append({"类": key, "行": r, "原文": s})
                    continue
                recs[key].append({
                    "mat": mat,
                    "qty": abs(int(nums[-1].replace(",", ""))),
                    "order": order,
                    "cust": cust,
                    "model": model or "未填机种",
                })
    return recs, bad


def read_stock(wb):
    ws = find_sheet(wb, "毛胚")
    hr, cells = header_row(ws, ["料号", "结存"])
    c_code = col_of(cells, "料号")
    c_name = col_of(cells, "料名", "品名")
    c_stock = col_of(cells, "结存")
    stock, name = {}, {}
    for r in range(hr + 1, ws.max_row + 1):
        k = ws.cell(r, c_code).value
        if not k:
            continue
        k = str(k).strip()
        v = ws.cell(r, c_stock).value
        stock[k] = v if isinstance(v, (int, float)) else 0
        if c_name and ws.cell(r, c_name).value:
            name[k] = str(ws.cell(r, c_name).value).strip()
    return stock, name


def read_schedule(wb):
    ws = find_sheet(wb, "排产")
    hr, cells = header_row(ws, ["子品号", "上模日期"])
    c_code = col_of(cells, "子品号")
    c_name = col_of(cells, "子品名", "品名")
    c_up = col_of(cells, "上模日期", "上模")
    c_plan = col_of(cells, "计划数", "计划")
    c_unp = col_of(cells, "未生产")
    sch = {}
    for r in range(hr + 1, ws.max_row + 1):
        k = ws.cell(r, c_code).value
        if not k:
            continue
        up = ws.cell(r, c_up).value if c_up else None
        if isinstance(up, dt.datetime):
            up = up.date()
        elif isinstance(up, str):
            m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", up)
            up = dt.date(*map(int, m.groups())) if m else None
        sch[str(k).strip()] = {
            "name": str(ws.cell(r, c_name).value or "").strip() if c_name else "",
            "up": up,
            "plan": ws.cell(r, c_plan).value or 0 if c_plan else 0,
            "unp": ws.cell(r, c_unp).value or 0 if c_unp else 0,
        }
    return sch


# --------------------------------------------------------------------------- #
# 3. 分组 + 处理方案
# --------------------------------------------------------------------------- #
def build(recs, stock_map, name_map, sch_map, today):
    groups = OrderedDict()
    for rec in recs:
        g = groups.setdefault(rec["mat"], {"vals": [], "models": OrderedDict(),
                                           "orders": [], "custs": []})
        g["vals"].append(rec["qty"])
        g["models"].setdefault(rec["model"], []).append(rec["qty"])
        if rec["order"] and rec["order"] not in g["orders"]:
            g["orders"].append(rec["order"])
        if rec["cust"] and rec["cust"] not in g["custs"]:
            g["custs"].append(rec["cust"])

    rows = []
    for mat, g in groups.items():
        need = max(g["vals"])
        st = int(stock_map.get(mat) or 0)
        sch = sch_map.get(mat)
        unp = int(sch["unp"]) if sch else 0
        planq = int(sch["plan"]) if sch else 0
        up = sch["up"] if sch else None
        late = bool(up and up < today)
        days = (today - up).days if late else 0

        if st > 0 and st >= need:
            if unp > 0:
                cat = "毛坯加工+待上模"
                tail = f"已过上模日仍未生产，逾期 {days} 天" if late else "未到上模日"
                text = f"毛坯加工 {f(need)} 个；另有排产 {f(unp)} 个待上模（{md(up)} 上模，{tail}）"
            else:
                cat, text = "毛坯加工", f"毛坯请安排加工 {f(need)} 个"
        elif st > 0:
            short = need - st
            if unp > 0:
                cat = "毛坯不足+排产"
                text = (f"毛坯全部加工 {f(st)} 个，仍缺 {f(short)}；"
                        f"排产 {f(unp)} 个已过上模日未生产（{md(up)} 上模，逾期 {days} 天）")
            else:
                cat = "毛坯不足无排产"
                text = f"毛坯不足：结存 {f(st)} 个，缺 {f(short)}，无排产，需确认补料"
        else:
            if unp > 0 and late:
                cat = "已过上模日"
                text = f"已过上模日：{md(up)} 应上模，逾期 {days} 天，未生产 {f(unp)}（无毛坯）"
            elif unp > 0:
                cat = "未到上模日"
                text = f"未到上模日：{md(up)} 上模，计划 {f(planq)}，未生产 {f(unp)}（无毛坯）"
            elif sch and planq:
                cat, text = "无来源", "无毛坯，排产已生产完，需确认入库"
            else:
                cat, text = "无来源", "无毛坯、无排产，需确认补料或改单"

        # 记录值区间：按机种分别记录，多机种按最大欠料量排序取前 N 个
        model_rows = sorted(g["models"].items(), key=lambda kv: (-max(kv[1]), kv[0]))
        lines, drop = [], False
        for model, vals in model_rows[:MAX_MODEL_LINES]:
            mn, mx = min(vals), max(vals)
            lines.append(f"{model} {f(mn)}" if mn == mx else f"{model} {f(mn)}~{f(mx)}")
        if len(model_rows) > MAX_MODEL_LINES:
            lines.append(f"共 {len(model_rows)} 个机种")
        for model, vals in g["models"].items():          # 回落按机种各自判断
            run = -1
            for x in vals:
                if x < run:
                    drop = True
                run = max(run, x)

        note = []
        if drop and len(g["vals"]) > 1:
            note.append("记录值有回落（表未按上线日期排序），取最大值")
        name = name_map.get(mat, "")
        if not name:
            note.append("毛胚/排产两表均无名称")

        orders, custs = g["orders"], g["custs"]
        rows.append({
            "mat": mat, "name": name, "cnt": len(orders) or len(g["vals"]), "need": need,
            "cat": cat, "text": text, "stock": st if st > 0 else None,
            "sch_txt": (f"{md(up)} 上模 / 计划 {f(planq)} / 未生产 {f(unp)}" if sch else "—"),
            "gap": max(need - st, 0),
            "order_txt": "、".join(orders[:3]) + (f"等{len(orders)}单" if len(orders) > 3 else ""),
            "cust_txt": "、".join(custs[:3]) + ("等" if len(custs) > 3 else ""),
            "range": "\n".join(lines),
            "note": "；".join(note),
        })
    rows.sort(key=lambda x: (-x["need"], x["mat"]))
    return rows


# --------------------------------------------------------------------------- #
# 4. 写表
# --------------------------------------------------------------------------- #
def cat_of(text):
    if text.startswith("毛坯") and "另有排产" in text:
        return "毛坯加工+待上模"
    if text.startswith("毛坯") and "仍缺" in text:
        return "毛坯不足+排产"
    if text.startswith("毛坯不足"):
        return "毛坯不足无排产"
    if text.startswith("毛坯"):
        return "毛坯加工"
    if text.startswith("已过上模日"):
        return "已过上模日"
    if text.startswith("未到上模日"):
        return "未到上模日"
    return "无来源"


def write_sheet(ws, rows, title, note_extra, nrec):
    hdr_st = [copy_style(ws.cell(4, c)) for c in range(1, NCOL + 1)]
    dat_st = [copy_style(ws.cell(5, c)) for c in range(1, NCOL + 1)]
    bt_st = copy_style(ws.cell(123, 1))
    bul_st = copy_style(ws.cell(124, 1))
    top_st = copy_style(ws.cell(132, 1))

    cat_style = {}
    for r in range(5, ws.max_row + 1):
        v = ws.cell(r, 6).value
        if not v:
            continue
        c = cat_of(str(v))
        if c not in cat_style:
            cat_style[c] = (copy_style(ws.cell(r, 6), fill=True),
                            copy_style(ws.cell(r, 6), font=True))

    for m in [str(x) for x in ws.merged_cells.ranges]:
        ws.unmerge_cells(m)
    if ws.max_row >= 5:
        ws.delete_rows(5, ws.max_row - 4)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NCOL)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=NCOL)
    ws.row_dimensions[1].height = 26.1
    ws.row_dimensions[2].height = 45.95

    total = sum(r["need"] for r in rows)
    ws["A1"].value = title
    ws["A2"].value = (
        f"「处理方案」由毛坯与排产组合判断：有毛坯→安排加工；毛坯不足或无毛坯→看**上模日期**，"
        f"早于 {note_extra['day']} 且未生产→\"已过上模日\"，晚于今天→\"未到上模日\"；两者皆无→无来源。"
        f"欠料为累计值，同一料号取最大值、不累加；**记录值区间按机种分别记录**。"
        f"共 {len(rows)} 个料号、{nrec} 条记录，累计欠料 {f(total)} 件。"
    )
    ws.cell(4, 12).value = "记录值区间\n（按机种）"
    ws.column_dimensions["L"].width = 27

    r = 5
    for i, d in enumerate(rows, 1):
        vals = [i, d["mat"], d["name"], d["cnt"], d["need"], d["text"],
                d["stock"] if d["stock"] else "—", d["sch_txt"], d["gap"],
                d["order_txt"], d["cust_txt"], d["range"], d["note"]]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c)
            cell.value = v
            cell._style = dat_st[c - 1]
        for c, fmt in ((4, "0"), (5, QQ), (7, QQ), (9, QQ)):
            ws.cell(r, c).number_format = fmt
        st = cat_style.get(d["cat"]) or fallback(d["cat"])
        ws.cell(r, 6).fill = st[0]
        ws.cell(r, 6).font = st[1]
        n_line = d["range"].count("\n") + 1
        ws.row_dimensions[r].height = max(36, min(15 * n_line + 10, 100))
        r += 1

    last = r - 1
    ws.auto_filter.ref = f"A4:M{last}"

    cnt = Counter(d["cat"] for d in rows)
    r = last + 2
    ws.cell(r, 1).value = f"处理方案分布（共 {len(rows)} 个料号）"
    ws.cell(r, 1)._style = bt_st
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NCOL)
    ws.row_dimensions[r].height = 14.25
    for c in CATS:
        if not cnt[c]:
            continue
        r += 1
        ws.cell(r, 1).value = f"· {c}：{cnt[c]} 个 —— {CAT_DESC[c]}"
        ws.cell(r, 1)._style = bul_st
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NCOL)

    top10 = sum(d["need"] for d in rows[:10]) / total if total else 0
    no_src = [d["mat"] for d in rows if d["cat"] == "无来源"]
    r += 2
    ws.cell(r, 1).value = "本表小结"
    ws.cell(r, 1)._style = bt_st
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NCOL)
    ws.row_dimensions[r].height = 14.25
    bullets = [
        f"1. {len(rows)} 个料号累计欠料 {f(total)} 件，前 10 名占 {top10:.0%}。",
        f"2. 「已过上模日」{cnt['已过上模日']} 个、「未到上模日」{cnt['未到上模日']} 个，"
        f"这两类合计 {cnt['已过上模日'] + cnt['未到上模日']} 个料号完全靠排产补缺口，是最需要盯上模进度的部分。",
        f"3. 「无来源」{len(no_src)} 个" + (f"（{'、'.join(no_src[:6])}）。" if no_src else "。"),
        f"4. 「毛坯加工」类（含还需上模的）合计 {cnt['毛坯加工'] + cnt['毛坯加工+待上模']} 个，可直接下加工计划，不必等采购。",
    ]
    for b in bullets:
        r += 1
        ws.cell(r, 1).value = b
        ws.cell(r, 1)._style = top_st
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NCOL)
        ws.row_dimensions[r].height = 26.1
    return cnt, total


def copy_style(cell, fill=False, font=False):
    from copy import copy as _c
    if fill:
        return _c(cell.fill)
    if font:
        return _c(cell.font)
    return _c(cell._style)


def fallback(cat):
    bg, fg, bold = FALLBACK_STYLE[cat]
    return (PatternFill("solid", start_color=bg),
            Font(name="宋体", size=10, bold=bold, color=fg))


def write_compare(ws, data, cnt, need, overlap, prev_note):
    def row_by_label(label):
        for r in range(1, ws.max_row + 1):
            v = ws.cell(r, 1).value
            if isinstance(v, str) and v.strip().startswith(label):
                return r
        return None

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["E"].width = 20
    for r in range(3, 14):
        if not any(str(m).startswith(f"E{r}:") for m in ws.merged_cells.ranges):
            try:
                ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
            except Exception:
                pass

    head = row_by_label("指标")
    if head:
        ws.cell(head, 2).value = "欠涂装（M列）"
        ws.cell(head, 3).value = "欠组装（N列）"

    n_t, n_a = len(data["涂装"]), len(data["组装"])
    need_t, need_a = sum(d["need"] for d in data["涂装"]), sum(d["need"] for d in data["组装"])
    pairs = [
        ("欠料料号数", n_t, n_a, n_t + n_a,
         "两个清单完全互斥" if not overlap else f"基本互斥：{len(overlap)} 个料号两边都有"),
        ("累计欠料合计", need_t, need_a, need_t + need_a, "各料号取最大值后相加"),
        ("其中：毛坯加工", cnt["涂装"]["毛坯加工"], cnt["组装"]["毛坯加工"], None, None),
        ("其中：毛坯加工+待上模", cnt["涂装"]["毛坯加工+待上模"], cnt["组装"]["毛坯加工+待上模"], None, None),
        ("其中：毛坯不足+排产", cnt["涂装"]["毛坯不足+排产"], cnt["组装"]["毛坯不足+排产"], None, None),
        ("其中：毛坯不足无排产", cnt["涂装"]["毛坯不足无排产"], cnt["组装"]["毛坯不足无排产"], None, None),
        ("其中：已过上模日", cnt["涂装"]["已过上模日"], cnt["组装"]["已过上模日"], None, None),
        ("其中：未到上模日", cnt["涂装"]["未到上模日"], cnt["组装"]["未到上模日"], None, None),
        ("其中：无来源", cnt["涂装"]["无来源"], cnt["组装"]["无来源"], None, None),
    ]
    for label, b, c, tot, note in pairs:
        r = row_by_label(label)
        if not r:
            continue
        ws.cell(r, 2).value = b
        ws.cell(r, 3).value = c
        ws.cell(r, 4).value = tot if tot is not None else (b or 0) + (c or 0)
        if note:
            ws.cell(r, 5).value = note
        if label.startswith("累计欠料"):
            for col in (2, 3, 4):
                ws.cell(r, col).number_format = QQ
    r = row_by_label("前10名占比")
    if r:
        for col, data_key, nd in ((2, "涂装", need_t), (3, "组装", need_a)):
            top10 = sum(d["need"] for d in data[data_key][:10]) / nd if nd else 0
            ws.cell(r, col).value = f"{top10:.0%}"
            ws.cell(r, col).number_format = "General"

    anchor = row_by_label("结论与处理建议")
    if not anchor:
        return
    for m in [str(x) for x in ws.merged_cells.ranges]:
        if CellRange(m).min_row > anchor:
            ws.unmerge_cells(m)
    for r in range(anchor + 1, ws.max_row + 1):
        ws.cell(r, 1).value = None

    top10_t = sum(d["need"] for d in data["涂装"][:10]) / need_t if need_t else 0
    top10_a = sum(d["need"] for d in data["组装"][:10]) / need_a if need_a else 0
    big, small = ("组装", "涂装") if need_a > need_t else ("涂装", "组装")
    no_src = sorted({d["mat"] for d in data["涂装"] + data["组装"] if d["cat"] == "无来源"})
    conc = [
        f"1. {'两类互不重叠' if not overlap else '两类基本互斥'}：涂装 {n_t} 个料号、组装 {n_a} 个料号"
        + ("，没有料号同时出现在两张清单里，要分开跟。" if not overlap
           else f"，其中 {'、'.join(sorted(overlap))} 在 A/B 两列都有欠料，两边都要跟、注意别重复统计。"),
        f"2. {big}缺口更集中（累计 {f(max(need_a, need_t))} 件，前 10 名占 {max(top10_a, top10_t):.0%}），"
        f"{small}为 {f(min(need_a, need_t))} 件、前 10 名占 {min(top10_a, top10_t):.0%}。",
        f"3. 「已过上模日」涂装 {cnt['涂装']['已过上模日']} 个、组装 {cnt['组装']['已过上模日']} 个"
        f" —— 上模日期已过、仍未生产，属于排产已经掉队，要当天确认设备/模具。",
        f"4. 「未到上模日」涂装 {cnt['涂装']['未到上模日']} 个、组装 {cnt['组装']['未到上模日']} 个"
        f" —— 只要按上模日期上机就能补上，重点是盯上模时间不要被插单挤掉。",
        f"5. 「毛坯加工」类（含还需上模的）合计 "
        f"{cnt['涂装']['毛坯加工'] + cnt['组装']['毛坯加工'] + cnt['涂装']['毛坯加工+待上模'] + cnt['组装']['毛坯加工+待上模']} 个，"
        f"可直接下加工计划，不必等采购。",
        f"6. 「无来源」{len(no_src)} 个"
        + (f"（{'、'.join(no_src[:6])}），既没毛坯也没排产，需确认补料或改单。" if no_src else "。"),
    ]
    if prev_note:
        conc.append(f"7. {prev_note}")
    style = copy_style(ws.cell(anchor + 1, 1))
    for i, txt in enumerate(conc):
        r = anchor + 1 + i
        ws.cell(r, 1)._style = style
        ws.cell(r, 1).value = txt
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)


# --------------------------------------------------------------------------- #
# 5. main
# --------------------------------------------------------------------------- #
def main(argv=None):
    ap = argparse.ArgumentParser(description="前车间欠料分析：涂装/组装分列汇总")
    ap.add_argument("--src", required=True, help="注塑件欠料跟进YYYYMMDD.xlsx")
    ap.add_argument("--out", help="输出路径，默认与源同目录、名 欠料分析_涂装与组装分开_YYYYMMDD.xlsx")
    ap.add_argument("--date", help="以哪天为今天（默认取 --src 文件名里的 8 位日期，否则系统今天）")
    ap.add_argument("--template", default=DEFAULT_TEMPLATE, help="版式模板")
    ap.add_argument("--prev-note", help="追加到结论第 7 条的文字（如「无来源从 3 个升到 33 个」）")
    a = ap.parse_args(argv)

    if not os.path.exists(a.src):
        raise SystemExit(f"源文件不存在：{a.src}")
    m = re.search(r"(20\d{6})", os.path.basename(a.src))
    if a.date:
        today = dt.date.fromisoformat(a.date)
        stamp = today.strftime("%Y%m%d")
    elif m:
        stamp = m.group(1)
        today = dt.datetime.strptime(stamp, "%Y%m%d").date()
    else:
        today = dt.date.today()
        stamp = today.strftime("%Y%m%d")
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.src)),
                                f"欠料分析_涂装与组装分开_{stamp}.xlsx")

    src = openpyxl.load_workbook(a.src, data_only=True)
    recs, bad = read_shortage(src)
    stock, names = read_stock(src)
    sch = read_schedule(src)
    for k, v in sch.items():
        if v["name"] and k not in names:
            names[k] = v["name"]

    data = {k: build(recs[k], stock, names, sch, today)
            for k in ("涂装", "组装")}
    overlap = {d["mat"] for d in data["涂装"]} & {d["mat"] for d in data["组装"]}

    if not os.path.exists(a.template):
        raise SystemExit(f"模板不存在：{a.template}")
    shutil.copyfile(a.template, out)
    wb = openpyxl.load_workbook(out)

    cnt, need = {}, {}
    specs = [("欠涂装", "涂装", "欠料信息A列"), ("欠组装", "组装", "欠料信息B列")]
    for sheet_kw, key, colname in specs:
        ws = find_sheet(wb, sheet_kw)
        title = f"{'涂装' if key == '涂装' else '组装'}类欠料料号汇总（源：注塑件欠料跟进{stamp} · {colname}）"
        cnt[key], need[key] = write_sheet(
            ws, data[key], title,
            {"day": f"{today.month}/{today.day}"}, len(recs[key]))

    write_compare(find_sheet(wb, "对比"), data, cnt, need, overlap, a.prev_note)
    wb.save(out)

    FIELD = {
        "mat": "mat", "name": "name", "times": "cnt", "need": "need",
        "cat": "cat", "text": "text", "stock": "stock", "gap": "gap",
        "sch": "sch_txt", "orders": "order_txt", "customers": "cust_txt",
        "range": "range", "note": "note",
    }

    def _rows(items):
        out = []
        for i, d in enumerate(items):
            row = {"rank": i + 1}
            for platform_key, script_key in FIELD.items():
                row[platform_key] = d.get(script_key, "")
            out.append(row)
        return out

    summary = {
        "ok": True,
        "out": out,
        "date": today.isoformat(),
        "料号数": {k: len(v) for k, v in data.items()},
        "记录数": {k: len(v) for k, v in recs.items()},
        "累计欠料": {k: sum(d["need"] for d in v) for k, v in data.items()},
        "分类": cnt,
        "重叠料号": sorted(overlap),
        "解析失败": bad[:10],
        "解析失败数": len(bad),
        "rows": {k: _rows(v) for k, v in data.items()},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
