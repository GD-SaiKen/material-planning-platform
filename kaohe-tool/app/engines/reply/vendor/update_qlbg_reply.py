# -*- coding: utf-8 -*-
"""
采购日欠料回复更新 —— 把「采购欠料日回复YYYYMMDD.xlsx」的回复，写进
「QLBG按人员RENA - 欠料」表的各采购员「回复确认」列，输出文件按当天日期命名。

匹配键：来源 `齐套回复NEW.作业单`  ↔  目标 `销售订单序号` 列（1:1，两侧唯一）
写入门槛：该采购员在该订单的品号列不是 "OK"（="OK" 表示该采购员无欠料）
无欠料格位：A/B 无欠料明细 → `回复确认` 留空（11-11 口径，不再写 OK；--mark-ok 可回到 11-09~10 的 OK 口径）
           底稿欠料信息有明细但源说无欠料 → 保留现状，列为冲突告警
手写块清理：罗萍/刘七妹/精机 A/B 空白 → 回复确认清成空白；A/B 有明细且多个不同日期 → 只留最晚写成 M月D日
预计产量（11-16 起）：P 列 = 原预计产量 − MES「投产」表该工单累计当班完工（最低 0），合计行同步重算
涂装印刷回复（11-16 起）：按销售订单序号把涂装回复/印刷回复写进 AY/AZ，`不涂`/`不印` → `OK`；
                       `AX 涂装印刷是否齐套 = 是`（已入库）→ AY/AZ 一律 `OK`；
                       右侧新增「涂装印刷回复明细」列保留原文（被齐套规则覆盖的追加说明括号）
完成工单剔除（11-18 起）：已不欠料（11 块欠料信息A/B 全空）且车间已完成全部投料
                       （MES 累计投产 ≥ 扣减前原预计产量 >0）的工单不再显示在报告里——
                       主表行直接删除、附表衔接环节同口径跳过（--keep-done 可关掉）
输出命名：QLBG按人员RENA - 欠料YYYYMMDD.xlsx

用法：
    python update_qlbg_reply.py                                   # 自动找源/底稿/MES/涂印表，日期=今天
    python update_qlbg_reply.py --source "采购欠料日回复20261113.xlsx"
    python update_qlbg_reply.py --master "QLBG按人员RENA.xlsx" --date 2026-11-07
    python update_qlbg_reply.py --mes "MES.xlsx" --tuyin "涂装印刷欠料回复11-16.xlsx"
    python update_qlbg_reply.py --no-mes --no-tuyin                 # 只更新采购回复（旧行为）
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

# MES：预计产量扣减 & 涂装印刷回复
MES_PATTERN = "MES*.xlsx"
MES_SHEET = "投产"
TUYIN_PATTERN = "*涂装印刷*.xlsx"
TUYIN_SHEET = "订单明细"
DETAIL_HDR = "涂装印刷回复明细"
TP_WORDS = {"涂装": "不涂", "印刷": "不印"}

# 不欠料工单附表：扣减预计产量后衔接进欠料表（11-16 起）
FU_PATTERN = "QLBG按人员不欠料工单*.xlsx"

# 外购件待检明细（11-17 起）：品号在欠料明细里出现的，在其 A/B 格内追加「待检{品号}检{数量}」
DQ_PATTERN = "*待检明细*.xlsx"

# 品号列里表示「该采购员此单无欠料」的占位值
NO_SHORTAGE = {"OK", "", "-", "--", "---", "无", "/"}

# ------------------------------------------------------------------ 手写块清理
# 罗萍/刘七妹/精机这三块是手写的，每天自动做一轮清理（2026-11-11 口径）：
#   ① A/B 无欠料明细 → 回复确认清成空白（OK/日期/状态词/带修 都清，用户 11-11 拍板）
#   ② A/B 有欠料明细、回复确认里有多个不同日期（如 注11/5，毛11/9）→ 只留最晚一个，写成 M月D日
# A/B 有明细时：带「修/俢」不动、单日期不动、状态词（在涂装/损耗/已入/随线）不动。

REPAIR_CH = ("修", "俢")


def find_dates(text, year):
    """把文本里出现的日期全部解析成 (年,月,日)，供判断个数与取最晚。"""
    out = []
    y_rex = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")           # 2026-11-06
    for m in y_rex.finditer(text):
        try:
            out.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    md_rex = re.compile(r"(?<!\d)(\d{1,2})[月/\-](\d{1,2})日?(?!\d)")  # 11月6日 / 11/6 / 11-6
    for m in md_rex.finditer(text):
        try:
            mo, d = int(m.group(1)), int(m.group(2))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                out.append((year, mo, d))
        except ValueError:
            pass
    return out


def clean_handwritten(ws, blocks, skip_names, data_rows):
    """返回 (清空格数, 归一最晚日期格数)。skip_names = 8 个采购员（脚本负责），其余块是手写块。"""
    year = dt.date.today().year
    clear_n = date_n = 0
    for name, b in blocks.items():
        if name in skip_names:
            continue
        for r in data_rows:
            s_cell = ws.cell(row=r, column=b["reply"])
            s = "" if s_cell.value is None else str(s_cell.value).strip()
            a = ws.cell(row=r, column=b["info_a"]).value
            bb = ws.cell(row=r, column=b["info_b"]).value
            ab_empty = (a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == "")
            if ab_empty:
                # ① 没欠料明细 → 回复确认一律清空
                if s:
                    s_cell.value = None
                    clear_n += 1
                continue
            # ② 有欠料明细：带修/单日期/状态词不动，多个不同日期只留最晚
            if not s or any(ch in s for ch in REPAIR_CH):
                continue
            dates = find_dates(s, year)
            if len(set(dates)) > 1:
                y, mo, d = max(dates)
                s_cell.value = f"{mo}月{d}日"
                date_n += 1
    return clear_n, date_n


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
    stat = defaultdict(lambda: {"cells": 0, "with_pin": 0, "empty_reply": 0, "ok": 0})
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
                # 该采购员此单无欠料明细，源表用 OK 占位
                stat[who]["ok"] += 1
                rec[who] = {"has_shortage": False, "reply": rep}
                continue
            stat[who]["with_pin"] += 1
            if rep is None or str(rep).strip() == "":
                stat[who]["empty_reply"] += 1
                rep = None
            rec[who] = {"has_shortage": True, "reply": rep}
        if rec:
            data[o] = rec
    return data, all_orders, [p[0] for p in pairs], dict(stat)


def col_of(ws, hdr_row, title):
    """按表头名取列号；没有返回 None。"""
    for c in range(1, ws.max_column + 1):
        v = ws.cell(row=hdr_row, column=c).value
        if v is not None and str(v).strip() == title:
            return c
    return None


def to_num(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s in ("", "-", "--", "/"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def fmt_num(x):
    return int(x) if float(x).is_integer() else round(float(x), 2)


def find_mes(inbox):
    cands = clean(glob.glob(os.path.join(inbox, MES_PATTERN)))
    return max(cands, key=os.path.getmtime) if cands else None


def find_tuyin(inbox):
    cands = clean(glob.glob(os.path.join(inbox, TUYIN_PATTERN)))
    return max(cands, key=os.path.getmtime) if cands else None


def find_fu(inbox, exclude=None):
    cands = clean(glob.glob(os.path.join(inbox, FU_PATTERN)))
    if exclude:
        cands = [c for c in cands if os.path.abspath(c) != os.path.abspath(exclude)]
    return max(cands, key=os.path.getmtime) if cands else None


def find_dq(inbox):
    cands = clean(glob.glob(os.path.join(inbox, DQ_PATTERN)))
    return max(cands, key=os.path.getmtime) if cands else None


# ---------------------------------------------- 不欠料工单附表：扣减 + 衔接

def _find_header(rows, must):
    """在前几行里找同时含 must 各表头的行，返回 (表头list, 行号)。"""
    for idx, r in enumerate(rows[:6]):
        cells = [str(x).strip() if x is not None else "" for x in r]
        if all(m in cells for m in must):
            return cells, idx
    return None, 0


def link_non_shortage(ws, hdr_row, order_col, fu_path, mes_qty, tp, outdir, stat_date, dry_run):
    """① 附表 Q 预计产量 = 原值 − MES 累计投产（同口径，最低 0），另存扣减版；
    ② 把附表工单按表头名衔接到欠料表（插在合计行之前），欠料信息/回复确认留空，
       AX 取附表「涂装印刷是否齐套」，AY/AZ/BA 按涂装印刷口径（含齐套=是→OK）。
    已在欠料表里的工单跳过不重复衔接。返回统计 dict。"""
    hdrs = [str(ws.cell(row=hdr_row, column=c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col = {h: i + 1 for i, h in enumerate(hdrs) if h}
    last = hdr_row
    for r in range(hdr_row + 1, ws.max_row + 1):
        if ws.cell(row=r, column=order_col).value not in (None, ""):
            last = r
    total_row = last + 1
    p_col = col.get("预计产量")
    old_total = ws.cell(row=total_row, column=p_col).value if p_col else None

    wb_f = openpyxl.load_workbook(fu_path)
    ws_f = wb_f.worksheets[0]
    frows = list(ws_f.iter_rows(values_only=True))
    fh, fidx = _find_header(frows, ["销售订单序号", "预计产量"])
    if fh is None:
        raise RuntimeError("附表没找到表头（需同时含「销售订单序号 / 预计产量」）")
    fcol = {h: i for i, h in enumerate(fh) if h}
    i_g, i_q = fcol["销售订单序号"], fcol["预计产量"]
    i_wo = fcol.get("工单号")

    existing = {str(ws.cell(row=r, column=order_col).value).strip()
                for r in range(hdr_row + 1, last + 1) if ws.cell(row=r, column=order_col).value}

    hit = nohit = changed = zero = over = skipped = forced = done_skip = 0
    old_sum = new_sum = 0.0
    done_wos = []
    todo = []
    for ri, r in enumerate(frows[fidx + 1:], start=fidx + 2):   # ri = Excel 实际行号
        g = r[i_g] if i_g < len(r) else None
        if g is None or str(g).strip() == "":
            continue
        g = str(g).strip()
        wo = str(r[i_wo]).strip() if (i_wo is not None and i_wo < len(r) and r[i_wo] is not None) else ""
        q = to_num(r[i_q] if i_q < len(r) else None)
        old_sum += q
        cum = mes_qty.get(wo)
        if cum is None:
            nohit += 1
            nq = q
        else:
            hit += 1
            nq = max(q - cum, 0.0)
            if q - cum < 0: over += 1
            if nq == 0 and q: zero += 1
        nq = fmt_num(nq)
        new_sum += nq
        if nq != fmt_num(q):
            changed += 1
            cell = ws_f.cell(row=ri, column=i_q + 1)
            cell.value = nq                            # 样式原样保留
        # 2026-11-18：已不欠料且车间已完成全部投料（MES 累计投产 ≥ 原预计产量 >0）
        # → 不再衔接进欠料报告（扣减版附表仍保留该行，便于核对）
        if cum is not None and q > 0 and cum >= q:
            done_skip += 1
            if len(done_wos) < 20:
                done_wos.append(wo or g)
            continue
        if g in existing:
            skipped += 1
            continue
        todo.append((ri, g, nq))
    fu_out = os.path.join(outdir, f"QLBG按人员不欠料工单{stat_date:%Y%m%d}.xlsx")
    if not dry_run:
        wb_f.save(fu_out)

    # 衔接
    seq_col = col.get("序号")
    seq = max((to_num(ws.cell(row=r, column=seq_col).value) for r in range(hdr_row + 1, last + 1)
               if seq_col and isinstance(ws.cell(row=r, column=seq_col).value, (int, float))), default=0)
    copy_headers = [h for h in ("需求来源", "订单日期", "车间", "类别", "销售订单序号", "工单号",
                                "客户交期", "上线日期", "客户", "客户品名", "机种", "工单品号", "计划码",
                                "涂装印刷是否齐套") if h in col and h in fcol]
    coat_col, print_col = col.get("涂装回复"), col.get("印刷回复")
    detail_col = (print_col + 1) if print_col else None
    n = len(todo)
    if n:
        ws.insert_rows(total_row, n)
        REF = last                                    # 样式参照行（插行后位置不变）
        ref_style = {c: ws.cell(row=REF, column=c)._style for c in range(1, ws.max_column + 1)}
        ref_h = ws.row_dimensions[REF].height
        for k, (fr, g, nq) in enumerate(todo):
            r = total_row + k
            seq += 1
            for c in range(1, ws.max_column + 1):
                ws.cell(row=r, column=c)._style = ref_style[c]
            ws.row_dimensions[r].height = ref_h
            if seq_col:
                ws.cell(row=r, column=seq_col).value = int(seq)
            for h in copy_headers:
                v = ws_f.cell(row=fr, column=fcol[h] + 1).value
                ws.cell(row=r, column=col[h]).value = v
            ws.cell(row=r, column=p_col).value = nq
            if coat_col and print_col:
                ax = ws.cell(row=r, column=col["涂装印刷是否齐套"]).value if "涂装印刷是否齐套" in col else None
                is_ready = str(ax or "").strip() == "是"
                m_raw, n_raw = tp.get(g, (None, None)) if tp else (None, None)
                m_v, n_v = tp_norm(m_raw, "涂装"), tp_norm(n_raw, "印刷")
                if is_ready and (m_v, n_v) != ("OK", "OK"):
                    forced += 1
                    m_v = n_v = "OK"
                ws.cell(row=r, column=coat_col).value = m_v
                ws.cell(row=r, column=print_col).value = n_v
                if detail_col:
                    parts = []
                    if tp_text(m_raw): parts.append(f"涂装：{tp_text(m_raw)}")
                    if tp_text(n_raw): parts.append(f"印刷：{tp_text(n_raw)}")
                    if parts:
                        text = "；".join(parts)
                        if is_ready and (tp_text(m_raw), tp_text(n_raw)) != ("OK", "OK"):
                            text += "（齐套=是：已入库，记OK）"
                        ws.cell(row=r, column=detail_col).value = text
    # 合计行 P 重算（含衔接行）
    new_total_row = total_row + n
    if p_col and isinstance(old_total, (int, float)):
        tot = sum(ws.cell(row=r, column=p_col).value or 0
                  for r in range(hdr_row + 1, new_total_row)
                  if isinstance(ws.cell(row=r, column=p_col).value, (int, float)))
        ws.cell(row=new_total_row, column=p_col).value = fmt_num(tot)
    else:
        tot = None
    return {
        "可用": True, "附表文件": os.path.basename(fu_path), "附表单数": hit + nohit,
        "MES有记录": hit, "无记录保留原值": nohit, "扣减改动行数": changed, "扣成0": zero,
        "附表Q合计": fmt_num(old_sum), "附表新Q合计": fmt_num(new_sum),
        "衔接新行": n, "跳过(已在欠料表)": skipped,
        "已完成投料跳过": done_skip, "已完成投料跳过样例": done_wos,
        "序号范围": f"{int(seq - n + 1)}~{int(seq)}" if n and seq_col else None,
        "合计行": new_total_row, "原合计": old_total, "衔接后合计": fmt_num(tot) if tot is not None else None,
        "齐套=是强制OK": forced, "附表产物": fu_out,
    }


# ------------------------------------------------------------------ 外购件待检标注

DQ_LINE = re.compile(r"^(\S+?)---欠料-(\d+)$")


def read_dq(path):
    """有到货待入库待检明细 → ({品号: 待检数量合计}, meta)。表头行需含「品号 / 到货数量」。"""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    hdr, hdr_idx = _find_header(rows, ["品号", "到货数量"])
    if hdr is None:
        raise RuntimeError("待检明细表头里没找到「品号 / 到货数量」")
    i_pn, i_qty = hdr.index("品号"), hdr.index("到货数量")
    i_st = hdr.index("质检状态") if "质检状态" in hdr else None
    dq = defaultdict(float)
    n = 0
    st_dist = defaultdict(int)
    for r in rows[hdr_idx + 1:]:
        pn = r[i_pn] if i_pn < len(r) else None
        if pn is None or str(pn).strip() == "":
            continue
        n += 1
        if i_st is not None:
            st_dist[str(r[i_st]).strip() if r[i_st] is not None else "空"] += 1
        dq[str(pn).strip()] += to_num(r[i_qty] if i_qty < len(r) else None)
    return dict(dq), {"记录数": n, "品号数": len(dq), "状态分布": dict(st_dist)}


def rewrite_daijian_text(text, dq):
    """文本处理：对格内文本里 `品号---欠料-数量` 的行，若品号在待检明细 dq 里，
    在该行正下方插入 `待检{到货数量合计}`（如 `待检1085`）。

    转换规则：输入行 `待检512163-001G59G77检1085`（旧标注）→
      `512163-001G59G77---欠料-200`（原欠料行，保持不动）+ `待检1085`（新标注，只写数量）。
    品号/数量字段从 `---欠料-` 行与 dq 提取拼接；行尾逗号不算内容；
    该欠料行下已有同样待检行则跳过（幂等，可重复执行）。
    返回 (新文本, 插入行数, 命中品号 set)。
    """
    lines = text.split("\n")
    res = []
    ins = 0
    hit = set()
    for idx, line in enumerate(lines):
        res.append(line)
        seg = line.strip().rstrip(",，").strip()
        m = DQ_LINE.match(seg)
        if not m or m.group(1) not in dq:
            continue
        pn = m.group(1)
        hit.add(pn)
        todo_line = f"待检{fmt_num(dq[pn])}"
        nxt = lines[idx + 1].strip() if idx + 1 < len(lines) else ""
        if nxt == todo_line:                                   # 幂等：已有同样待检行
            continue
        res.append(todo_line)
        ins += 1
    return "\n".join(res), ins, hit


def apply_daijian(ws, hdr_row, order_col, blocks, dq):
    """在欠料信息A/B格里做外购件待检标注（转换规则见 rewrite_daijian_text）：
    品号出现在欠料明细里的欠料行正下方插入「待检{到货数量合计}」，
    只插入不改原欠料行；配不上品号的不标、只进统计。返回统计 dict。"""
    anno = cells_done = 0
    matched_pns = set()
    unmatched_pns = set(dq)
    for r in range(hdr_row + 1, ws.max_row + 1):
        if ws.cell(row=r, column=order_col).value in (None, ""):
            continue
        for _who, b in blocks.items():
            for cc in (b["info_a"], b["info_b"]):
                cell = ws.cell(row=r, column=cc)
                if cell.value is None or str(cell.value).strip() == "":
                    continue
                text = str(cell.value)
                new_text, ins, hit = rewrite_daijian_text(text, dq)
                if ins:
                    old_style = cell._style
                    cell.value = new_text
                    cell._style = old_style
                    cells_done += 1
                    anno += ins
                matched_pns.update(hit)
                unmatched_pns.difference_update(hit)
    return {"可用": True, "标注格位": cells_done, "标注行数": anno,
            "标注品号数": len(matched_pns), "未匹配品号数": len(unmatched_pns),
            "未匹配样例": sorted(unmatched_pns)[:10]}


def apply_daijian_reply(ws, hdr_row, order_col, blocks, dq, stat_date):
    """待检满足 → 回复当天（11-17 口径，欠料数是累计欠料）：
    A/B 格里**所有** `品号---欠料-N` 行的品号都在待检明细里且 待检数量 ≥ 欠料数量 时，
    该采购员这一行的「回复确认」若为「回复异常」则改写为当天日期；
    已有日期回复的以采购员答复为准、空白（未回复）不动、任一品号不满足的也保持原回复。
    返回统计 dict。"""
    changed = 0
    rows_info = []
    for r in range(hdr_row + 1, ws.max_row + 1):
        if ws.cell(row=r, column=order_col).value in (None, ""):
            continue
        for _who, b in blocks.items():
            cell = ws.cell(row=r, column=b["reply"])
            if str(cell.value or "").strip() != "回复异常":
                continue
            covered = True
            total = 0
            for cc in (b["info_a"], b["info_b"]):
                for ln in str(ws.cell(row=r, column=cc).value or "").split("\n"):
                    m = DQ_LINE.match(ln.strip().rstrip(",，").strip())
                    if not m:
                        continue
                    total += 1
                    pn, n = m.group(1), to_num(m.group(2))
                    if pn not in dq or dq[pn] < n:
                        covered = False
            if total and covered:
                cell.value = stat_date
                cell.number_format = "yyyy-mm-dd"
                changed += 1
                if len(rows_info) < 10:
                    rows_info.append({"行": r, "销售订单序号": str(ws.cell(row=r, column=order_col).value)})
    return {"待检满足改当天": changed, "改当天样例": rows_info}


# ------------------------------------------------------------------ MES：预计产量

def read_mes_tou(path):
    """MES「投产」表 → {工单号: 累计当班完工}。

    尾部有 11 行是透视表小计（生产日期写成整数 10、工序名称为空），必须跳过，
    否则会把小计当成产量重复扣减。
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if MES_SHEET not in wb.sheetnames:
        raise RuntimeError(f"MES 缺少工作表「{MES_SHEET}」，实际有：{wb.sheetnames}")
    rows = list(wb[MES_SHEET].iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise RuntimeError("MES「投产」是空表")
    hdr = None
    hdr_idx = 0
    for idx, r in enumerate(rows[:6]):
        cells = [str(x).strip() if x is not None else "" for x in r]
        if "工单号" in cells and "当班完工" in cells:
            hdr, hdr_idx = cells, idx
            break
    if hdr is None:
        raise RuntimeError("MES「投产」表头里没找到「工单号 / 当班完工」")
    i_wo, i_done = hdr.index("工单号"), hdr.index("当班完工")
    i_op = hdr.index("工序名称") if "工序名称" in hdr else None

    agg = defaultdict(float)
    skipped = 0
    for r in rows[hdr_idx + 1:]:
        if i_op is not None and (r[i_op] is None or str(r[i_op]).strip() == ""):
            skipped += 1
            continue
        wo = r[i_wo] if i_wo < len(r) else None
        if wo is None or str(wo).strip() == "":
            continue
        agg[str(wo).strip()] += to_num(r[i_done] if i_done < len(r) else None)
    return dict(agg), {"工单数": len(agg), "跳过的无工序行": skipped}


def apply_yield(ws, hdr_row, order_col, data_rows, wo_col, mes_qty):
    """P 预计产量 = 原值 − MES 累计投产（最低 0）；合计行同步重算。"""
    prod_col = col_of(ws, hdr_row, "预计产量")
    if prod_col is None:
        return {"可用": False, "原因": "底稿没有「预计产量」列"}
    if wo_col is None:
        return {"可用": False, "原因": "底稿没有「工单号 / 需求来源」列"}

    changed = hit = no_rec = over = 0
    old_sum = new_sum = 0.0
    samples = []
    last_row = hdr_row
    for r in data_rows:
        o = ws.cell(row=r, column=order_col).value
        if o is None or str(o).strip() == "":
            continue
        last_row = r
        wo = str(ws.cell(row=r, column=wo_col).value or "").strip()
        p_old = to_num(ws.cell(row=r, column=prod_col).value)
        old_sum += p_old
        cum = mes_qty.get(wo)
        if cum is None:
            no_rec += 1
            new = p_old
        else:
            hit += 1
            new = p_old - cum
            if new < 0:
                over += 1
                new = 0
        new = fmt_num(new)
        new_sum += new
        if new != fmt_num(p_old):
            changed += 1
            if len(samples) < 8:
                samples.append({"行": r, "工单号": wo, "原": fmt_num(p_old),
                                "MES累计投产": fmt_num(cum or 0), "新": new})
            cell = ws.cell(row=r, column=prod_col)
            old_style = cell._style
            cell.value = new
            cell._style = old_style

    total_row = last_row + 1
    t_old = ws.cell(row=total_row, column=prod_col).value
    total_info = {"合计行": total_row, "原合计": t_old, "新合计": fmt_num(new_sum)}
    if isinstance(t_old, (int, float)):
        ws.cell(row=total_row, column=prod_col).value = fmt_num(new_sum)
    else:
        total_info["备注"] = "合计行不是数值，未改动"
    total_info["原合计与明细相符"] = isinstance(t_old, (int, float)) and abs(to_num(t_old) - old_sum) < 0.5
    return {
        "可用": True, "预计产量列": get_column_letter(prod_col),
        "有MES记录": hit, "无MES记录(保留原值)": no_rec, "扣成负数记0": over,
        "改动行数": changed, "明细原合计": fmt_num(old_sum), "明细新合计": fmt_num(new_sum),
        "合计行": total_info, "样例": samples,
    }


# ------------------------------------------------------------------ 涂装印刷回复

def read_tuyin(path):
    """涂装印刷欠料回复表 → {销售订单序号: (涂装原文, 印刷原文)}。"""
    wb = openpyxl.load_workbook(path, data_only=True)
    if TUYIN_SHEET not in wb.sheetnames:
        raise RuntimeError(f"涂装印刷表缺少工作表「{TUYIN_SHEET}」，实际有：{wb.sheetnames}")
    ws = wb[TUYIN_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    hdr = None
    hdr_idx = 0
    for idx, r in enumerate(rows[:8]):
        cells = [str(x).strip() if x is not None else "" for x in r]
        if "销售订单序号" in cells and "涂装回复" in cells:
            hdr, hdr_idx = cells, idx
            break
    if hdr is None:
        raise RuntimeError("涂装印刷表没找到表头（需含「销售订单序号 / 涂装回复」）")
    i_o, i_m = hdr.index("销售订单序号"), hdr.index("涂装回复")
    i_n = hdr.index("印刷回复") if "印刷回复" in hdr else None
    data = {}
    for r in rows[hdr_idx + 1:]:
        o = r[i_o] if i_o < len(r) else None
        if o is None or str(o).strip() == "":
            continue
        m = r[i_m] if i_m < len(r) else None
        n = r[i_n] if (i_n is not None and i_n < len(r)) else None
        data[str(o).strip()] = (m, n)
    return data


def tp_text(v):
    """原文写成人看的文字：日期 → M月D日，其余原样。"""
    if v is None:
        return ""
    if isinstance(v, (dt.date, dt.datetime)):
        return f"{v.month}月{v.day}日"
    return str(v).strip()


def tp_norm(v, side):
    """归一：不涂/不印 → OK；日期 → M月D日；空 → None。"""
    s = tp_text(v)
    if s == "":
        return None
    if s == TP_WORDS[side] or s.upper() == "OK":
        return "OK"
    return s


def apply_tuyin(ws, hdr_row, order_col, data_rows, tp):
    """把涂装回复/印刷回复写进 AY/AZ，并在右侧新增「涂装印刷回复明细」列。

    11-16 追加规则：`涂装印刷是否齐套 = 是` 表示该物料已入库，涂装/印刷回复一律写成 `OK`
    （覆盖源表里的日期；明细列仍保留源表原文，便于回溯）。
    """
    coat_col = col_of(ws, hdr_row, "涂装回复")
    print_col = col_of(ws, hdr_row, "印刷回复")
    ready_col = col_of(ws, hdr_row, "涂装印刷是否齐套")
    if coat_col is None or print_col is None:
        # 50 列新导出没有「涂装回复 / 印刷回复」表头：在表尾（AX 右侧）自动新建
        anchor = ready_col or ws.max_column
        ref_style = ws.cell(row=hdr_row, column=anchor)._style
        ref_width = ws.column_dimensions[get_column_letter(anchor)].width or 12
        nxt = ws.max_column + 1
        for title in ("涂装回复", "印刷回复"):
            if col_of(ws, hdr_row, title) is None:
                c = ws.cell(row=hdr_row, column=nxt)
                c.value = title
                c._style = ref_style
                ws.column_dimensions[get_column_letter(nxt)].width = ref_width
                nxt += 1
        coat_col = col_of(ws, hdr_row, "涂装回复")
        print_col = col_of(ws, hdr_row, "印刷回复")
        if coat_col is None or print_col is None:
            return {"可用": False, "原因": "底稿没有「涂装回复 / 印刷回复」列且自动建列失败"}

    detail_col = print_col + 1
    exist_hdr = str(ws.cell(row=hdr_row, column=detail_col).value or "").strip()
    if detail_col <= ws.max_column and exist_hdr and exist_hdr != DETAIL_HDR:
        ws.insert_cols(detail_col)
    hdr_cell = ws.cell(row=hdr_row, column=detail_col)
    if str(hdr_cell.value or "").strip() != DETAIL_HDR:
        src_style = ws.cell(row=hdr_row, column=print_col)
        hdr_cell.value = DETAIL_HDR
        hdr_cell._style = src_style._style
        ws.column_dimensions[get_column_letter(detail_col)].width = \
            ws.column_dimensions[get_column_letter(print_col)].width or 12

    coat_ok = print_ok = detail_n = matched = ready_n = forced = 0
    words = []
    forced_rows = []
    for r in data_rows:
        o = ws.cell(row=r, column=order_col).value
        if o is None or str(o).strip() == "":
            continue
        key = str(o).strip()
        is_ready = ready_col is not None and str(ws.cell(row=r, column=ready_col).value or "").strip() == "是"
        if is_ready:
            ready_n += 1
        if key not in tp and not is_ready:
            continue
        has_src = key in tp
        if has_src:
            matched += 1
        m_raw, n_raw = tp.get(key, (None, None))
        m_v, n_v = tp_norm(m_raw, "涂装"), tp_norm(n_raw, "印刷")
        # 齐套=是 → 已入库，涂装/印刷回复一律 OK
        if is_ready and (m_v, n_v) != ("OK", "OK"):
            forced += 1
            if len(forced_rows) < 10:
                forced_rows.append({"行": r, "销售订单序号": key, "原涂装": m_v, "原印刷": n_v})
            m_v = n_v = "OK"
        ref_style = ws.cell(row=r, column=(ready_col or coat_col - 1))._style   # 参照「涂装印刷是否齐套」的格式
        for cc in (coat_col, print_col):
            cell = ws.cell(row=r, column=cc)
            cell.value = m_v if cc == coat_col else n_v
            cell._style = ref_style
        if m_v:
            coat_ok += 1
        if n_v:
            print_ok += 1
        if tp_text(m_raw) == TP_WORDS["涂装"] or tp_text(n_raw) == TP_WORDS["印刷"]:
            words.append(key)
        parts = []
        if tp_text(m_raw):
            parts.append(f"涂装：{tp_text(m_raw)}")
        if tp_text(n_raw):
            parts.append(f"印刷：{tp_text(n_raw)}")
        if parts:
            detail_n += 1
            dcell = ws.cell(row=r, column=detail_col)
            text = "；".join(parts)
            if is_ready and (tp_text(m_raw), tp_text(n_raw)) != ("OK", "OK"):
                text += "（齐套=是：已入库，记OK）"
            dcell.value = text
            dcell._style = ref_style
    return {
        "可用": True, "涂装列": get_column_letter(coat_col), "印刷列": get_column_letter(print_col),
        "明细列": get_column_letter(detail_col),
        "匹配订单": matched, "涂装回复非空": coat_ok, "印刷回复非空": print_ok,
        "明细非空": detail_n, "不涂/不印标OK": len(words),
        "齐套=是(已入库)": ready_n, "齐套=是强制OK改动": forced, "强制OK样例": forced_rows,
    }


# ------------------------------------------------------------------ 主流程

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", help="底稿：QLBG按人员RENA - 欠料 系列表")
    ap.add_argument("--source", help="采购欠料日回复YYYYMMDD.xlsx 的完整路径")
    ap.add_argument("--inbox", default=DEFAULT_INBOX, help=f"源文件目录（默认 {DEFAULT_INBOX}）")
    ap.add_argument("--outdir", default=DEFAULT_OUTDIR, help=f"产物目录（默认 {DEFAULT_OUTDIR}）")
    ap.add_argument("--date", help="更新日期 YYYY-MM-DD（默认今天，用于文件名与 A1 标注）")
    ap.add_argument("--no-clear", action="store_true", help="写之前不清空目标回复列（默认先清后写，避免残留旧值）")
    ap.add_argument("--mark-ok", action="store_true",
                    help="（兼容 11-09~10 口径）给「无欠料」格位写 OK；默认 11-11 起留空")
    ap.add_argument("--no-clean-handwritten", action="store_true",
                    help="不清理罗萍/刘七妹/精机手写块（默认清理：A/B 空白有日期→OK；多日期取最晚；带修不动）")
    ap.add_argument("--write-unpaired", action="store_true",
                    help="（兼容旧口径）A/B 无欠料明细但台账有回复时也照写；默认 11-11 起留空、只报数")
    ap.add_argument("--mes", help="MES 文件（取「投产」表累计当班完工扣减预计产量）；默认在 inbox 取最新 MES*.xlsx")
    ap.add_argument("--tuyin", help="涂装印刷欠料回复表；默认在 inbox 取最新 *涂装印刷*.xlsx")
    ap.add_argument("--no-mes", action="store_true", help="不扣减预计产量")
    ap.add_argument("--no-tuyin", action="store_true", help="不写涂装回复/印刷回复/明细列")
    ap.add_argument("--fu", help="不欠料工单附表（扣减预计产量后衔接进欠料表）；默认在 inbox 取最新 QLBG按人员不欠料工单*.xlsx")
    ap.add_argument("--no-fu", action="store_true", help="不处理不欠料工单附表（不扣减、不衔接）")
    ap.add_argument("--dq", help="有到货待入库待检明细（品号出现在欠料明细里的，A/B 格内追加「待检品号检数量」）；默认在 inbox 取最新 *待检明细*.xlsx")
    ap.add_argument("--no-dq", action="store_true", help="不做外购件待检标注")
    ap.add_argument("--keep-done", action="store_true",
                    help="（兼容 11-17 及以前口径）保留已不欠料且已完成全部投料的工单，不剔除")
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

    warns = []
    data_rows_all = range(hdr_row + 1, ws.max_row + 1)

    # 原预计产量快照（MES 扣减前），供「已完成投料剔除」判定（2026-11-18 口径）
    p_col_snap = col_of(ws, hdr_row, "预计产量")
    wo_col_snap = col_of(ws, hdr_row, "工单号")
    p_orig = {}
    if p_col_snap and wo_col_snap:
        for r in range(hdr_row + 1, ws.max_row + 1):
            wv = ws.cell(row=r, column=wo_col_snap).value
            if wv is None or str(wv).strip() == "":
                continue
            p_orig[str(wv).strip()] = to_num(ws.cell(row=r, column=p_col_snap).value)

    # ---- ① 预计产量：原值 − MES 累计当班完工（11-16 口径）----
    mes_qty = {}
    mes_path = None if args.no_mes else (args.mes or find_mes(args.inbox))
    yield_info = {"可用": False, "原因": "未提供 MES（--no-mes）"}
    if mes_path:
        if os.path.exists(mes_path):
            try:
                mes_qty, mes_meta = read_mes_tou(mes_path)
                wo_col = col_of(ws, hdr_row, "工单号") or col_of(ws, hdr_row, "需求来源")
                yield_info = apply_yield(ws, hdr_row, order_col, data_rows_all, wo_col, mes_qty)
                yield_info["MES文件"] = os.path.basename(mes_path)
                yield_info["MES工单数"] = mes_meta["工单数"]
                yield_info["MES跳过行"] = mes_meta["跳过的无工序行"]
                if yield_info.get("可用") and yield_info["有MES记录"] == 0:
                    warns.append("MES 里没有任何底稿工单的投产记录，预计产量未变动，请确认 MES 文件是否选对")
                elif yield_info.get("可用"):
                    warns.append(f"{yield_info['无MES记录(保留原值)']} 单在 MES 无投产记录，预计产量保留原值")
            except Exception as e:                                   # noqa: BLE001
                yield_info = {"可用": False, "原因": f"MES 读取失败：{e}"}
                warns.append(f"MES 读取失败：{e}")
        else:
            yield_info = {"可用": False, "原因": f"MES 文件不存在：{mes_path}"}

    # ---- ② 涂装回复 / 印刷回复 / 明细列（11-16 口径）----
    tp_path = None if args.no_tuyin else (args.tuyin or find_tuyin(args.inbox))
    tuyin_info = {"可用": False, "原因": "未提供涂装印刷回复表（--no-tuyin）"}
    tp = None
    if tp_path:
        if os.path.exists(tp_path):
            try:
                tp = read_tuyin(tp_path)
                tuyin_info = apply_tuyin(ws, hdr_row, order_col, data_rows_all, tp)
                tuyin_info["源文件"] = os.path.basename(tp_path)
                if tuyin_info.get("可用"):
                    lack = len(row_of) - tuyin_info["匹配订单"]
                    if lack:
                        warns.append(f"{lack} 单在涂装印刷回复表里找不到，涂装/印刷回复留空")
            except Exception as e:                                   # noqa: BLE001
                tuyin_info = {"可用": False, "原因": f"涂装印刷表读取失败：{e}"}
                warns.append(f"涂装印刷表读取失败：{e}")
        else:
            tuyin_info = {"可用": False, "原因": f"涂装印刷文件不存在：{tp_path}"}


    written = defaultdict(int)
    ok_written = defaultdict(int)
    ok_conflict = defaultdict(int)
    cleared = 0
    unpaired = defaultdict(int)
    unpaired_total = 0
    reply_fmt = "yyyy-mm-dd"

    # 只处理来源里出现过的订单：先把这些列的旧值清掉，再按来源写回，
    # 避免「昨天有回复、今天欠料清了」留下残值。
    for o in all_orders:
        r = row_of.get(o)
        if r is None:
            continue
        rec = data.get(o, {})
        for who in used:
            b = blocks[who]
            cell = ws.cell(row=r, column=b["reply"])
            item = rec.get(who)
            a = ws.cell(row=r, column=b["info_a"]).value
            bb = ws.cell(row=r, column=b["info_b"]).value
            pair_ok = not ((a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == ""))

            # ① 源表该采购员此单无欠料明细 → 回复确认留空（11-11 口径）
            if item is not None and not item["has_shortage"]:
                if pair_ok:
                    # 底稿还有欠料明细，两边口径不一致：保留现状、只记告警
                    ok_conflict[who] += 1
                    continue
                if args.mark_ok:
                    if cell.value not in (None, "") and str(cell.value).strip().upper() != "OK":
                        cleared += 1
                    cell.value = "OK"
                    ok_written[who] += 1
                else:
                    if cell.value not in (None, ""):
                        cleared += 1
                        cell.value = None
                continue

            # ② 有欠料明细 → 写采购回复（回复为空的格位留空 = 未回复）
            val = item["reply"] if item else None
            if val is None:
                if not args.no_clear and cell.value not in (None, ""):
                    cleared += 1
                    cell.value = None
                continue
            if not pair_ok:
                # A/B 无欠料明细：11-11 口径一律留空，台账回复只在告警里报数
                unpaired_total += 1
                if args.write_unpaired:
                    if not args.no_clear and cell.value not in (None, ""):
                        cleared += 1
                    cell.value = val
                    if isinstance(val, (dt.date, dt.datetime)):
                        cell.number_format = reply_fmt
                    written[who] += 1
                else:
                    unpaired[who] += 1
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

    # 手写块清理（罗萍/刘七妹/精机）：A/B 空白→清空，多日期取最晚，带修不动
    hw_clear = hw_date = 0
    if not args.no_clean_handwritten:
        hw_clear, hw_date = clean_handwritten(ws, blocks, set(used),
                                              range(hdr_row + 1, ws.max_row + 1))

    # 8 个采购员列的 OK 残留清扫（11-11 起不再主动写 OK；A/B 有明细的 OK 是台账
    # 「已入库」的真实回复，必须保留，只清 A/B 无明细却标着 OK 的历史残留）
    ok_residue = 0
    if not args.mark_ok:
        for who in used:
            b = blocks[who]
            for r in range(hdr_row + 1, ws.max_row + 1):
                cell = ws.cell(row=r, column=b["reply"])
                if cell.value is None or str(cell.value).strip().upper() != "OK":
                    continue
                a = ws.cell(row=r, column=b["info_a"]).value
                bb = ws.cell(row=r, column=b["info_b"]).value
                ab_empty = (a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == "")
                if ab_empty:
                    cell.value = None
                    ok_residue += 1

    # ---- ③ 不欠料工单附表：扣减预计产量 + 衔接进欠料表（11-16 口径）----
    fu_path = None if args.no_fu else (args.fu or find_fu(args.inbox, exclude=master))
    fu_info = {"可用": False, "原因": "未提供不欠料工单附表（--no-fu）"}
    if fu_path:
        if os.path.exists(fu_path):
            try:
                fu_info = link_non_shortage(ws, hdr_row, order_col, fu_path,
                                            mes_qty, tp, args.outdir, stat_date, args.dry_run)
                if fu_info.get("可用"):
                    if fu_info["无记录保留原值"]:
                        warns.append(f"附表 {fu_info['无记录保留原值']} 单在 MES 无投产记录，预计产量保留原值")
                    if fu_info["衔接新行"]:
                        warns.append(f"已衔接 {fu_info['衔接新行']} 个不欠料工单进欠料表"
                                     f"（序号 {fu_info['序号范围']}，衔接后合计 {fu_info['衔接后合计']}）")
                    if fu_info["跳过(已在欠料表)"]:
                        warns.append(f"附表 {fu_info['跳过(已在欠料表)']} 单已在欠料表，跳过不重复衔接")
            except Exception as e:                                   # noqa: BLE001
                fu_info = {"可用": False, "原因": f"附表衔接失败：{e}"}
                warns.append(f"不欠料工单附表处理失败：{e}")
        else:
            fu_info = {"可用": False, "原因": f"附表文件不存在：{fu_path}"}

    # ---- ④ 外购件待检标注（11-17 口径）----
    dq_path = None if args.no_dq else (args.dq or find_dq(args.inbox))
    dq_info = {"可用": False, "原因": "未提供待检明细（--no-dq）"}
    if dq_path:
        if os.path.exists(dq_path):
            try:
                dq, dq_meta = read_dq(dq_path)
                dq_info = apply_daijian(ws, hdr_row, order_col, blocks, dq)
                dq_info["源文件"] = os.path.basename(dq_path)
                dq_info["待检记录数"] = dq_meta["记录数"]
                dq_info["待检品号数"] = dq_meta["品号数"]
                dq_info.update(apply_daijian_reply(ws, hdr_row, order_col, blocks, dq, stat_date))
                if dq_info.get("可用") and dq_info["未匹配品号数"]:
                    warns.append(f"{dq_info['未匹配品号数']} 个待检品号在当天欠料表里没有对应行，未标注")
                if dq_info.get("待检满足改当天"):
                    warns.append(f"待检满足累计欠料的 {dq_info['待检满足改当天']} 处「回复异常」已改回复为当天 {stat_date:%Y-%m-%d}")
            except Exception as e:                                   # noqa: BLE001
                dq_info = {"可用": False, "原因": f"待检明细读取失败：{e}"}
                warns.append(f"待检明细读取失败：{e}")
        else:
            dq_info = {"可用": False, "原因": f"待检明细文件不存在：{dq_path}"}

    # ---- ⑤ 剔除已不欠料且车间已完成全部投料的工单（2026-11-18 口径）----
    # 条件：11 个人员块「欠料信息A/B」全部为空（已不欠料），且 MES 累计投产 ≥ 扣减前原预计产量（>0）。
    # 主表行直接删除；附表衔接环节已在 link_non_shortage 里按同口径跳过。
    drop_info = {"可用": False}
    if getattr(args, "keep_done", False):
        drop_info = {"可用": False, "原因": "--keep-done：保留已全部投料的不欠料工单（旧口径）"}
    elif not mes_qty:
        drop_info = {"可用": False, "原因": "未提供 MES（--no-mes），无法判定投料完成，未剔除"}
    else:
        try:
            wo_col5 = col_of(ws, hdr_row, "工单号")
            p_col5 = col_of(ws, hdr_row, "预计产量")
            seq_col5 = col_of(ws, hdr_row, "序号")
            last5 = hdr_row
            for r in range(hdr_row + 1, ws.max_row + 1):
                if ws.cell(row=r, column=order_col).value not in (None, ""):
                    last5 = r
            drop_rows, drop_wos = [], []
            for r in range(hdr_row + 1, last5 + 1):
                gv = ws.cell(row=r, column=order_col).value
                if gv in (None, ""):
                    continue
                wv = ws.cell(row=r, column=wo_col5).value if wo_col5 else None
                wo = str(wv).strip() if wv is not None else ""
                ab_empty = True
                for _who, b in blocks.items():
                    a = ws.cell(row=r, column=b["info_a"]).value
                    bb = ws.cell(row=r, column=b["info_b"]).value
                    if not ((a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == "")):
                        ab_empty = False
                        break
                if not ab_empty:
                    continue
                po = p_orig.get(wo, 0.0)
                cum = mes_qty.get(wo)
                if cum is not None and po > 0 and cum >= po:
                    drop_rows.append(r)
                    drop_wos.append(wo)
            for r in sorted(drop_rows, reverse=True):
                ws.delete_rows(r)                     # 每单恰占一行（待检标注是格内换行，不占行）
            new_last = last5 - len(drop_rows)
            if drop_rows and seq_col5:                # 序号重排（只在真的删了行时才动）
                sn = 0
                for r in range(hdr_row + 1, new_last + 1):
                    if ws.cell(row=r, column=order_col).value in (None, ""):
                        continue
                    sn += 1
                    ws.cell(row=r, column=seq_col5).value = sn
            # 合计行 P 重算（无合计行的导出自动跳过）
            if drop_rows and p_col5 and new_last + 1 <= ws.max_row:
                trow5 = new_last + 1
                has_total = any(ws.cell(row=trow5, column=c).value not in (None, "")
                                for c in range(1, min(ws.max_column, 60) + 1))
                if has_total:
                    tot5 = sum(ws.cell(row=r, column=p_col5).value or 0
                               for r in range(hdr_row + 1, new_last + 1)
                               if isinstance(ws.cell(row=r, column=p_col5).value, (int, float)))
                    ws.cell(row=trow5, column=p_col5).value = fmt_num(tot5)
            drop_info = {
                "可用": True,
                "口径": "欠料信息A/B 全空（已不欠料）且 MES 累计投产 ≥ 原预计产量（>0）",
                "MES文件": os.path.basename(mes_path) if mes_path else "",
                "主表剔除单数": len(drop_wos), "主表剔除工单": drop_wos[:20],
                "衔接环节同口径跳过": fu_info.get("已完成投料跳过", 0) if fu_info.get("可用") else 0,
                "剔除后订单行数": new_last - hdr_row,
            }
            n_done = len(drop_wos) + (drop_info["衔接环节同口径跳过"] or 0)
            if n_done:
                warns.append(f"已剔除 {n_done} 个「已不欠料且已完成全部投料」的工单"
                             f"（主表 {len(drop_wos)} + 衔接跳过 {drop_info['衔接环节同口径跳过']}），不再显示在报告中")
        except Exception as e:                                   # noqa: BLE001
            drop_info = {"可用": False, "原因": f"已完成投料剔除失败：{e}"}
            warns.append(f"已完成投料剔除失败：{e}")

    # 底稿版式体检
    if name_date(master) is None:
        warns.append(f"底稿文件名没有 8 位日期，可能是临时导出：{os.path.basename(master)}")
    prev = [p for p in glob.glob(os.path.join(args.outdir, OUT_PREFIX + "*.xlsx"))
            if os.path.abspath(p) != os.path.abspath(out_path)]
    if prev:
        prev_path = pick_latest(prev)
        try:
            pws = openpyxl.load_workbook(prev_path, read_only=True).worksheets[0]
            # 注意：read_only 模式下逐格 .cell() 是 O(n²) 的 XML 重解析（685 行要跑几分钟），
            # 必须一次性 iter_rows 取整列。
            p_rows = sum(1 for (v,) in pws.iter_rows(min_col=order_col, max_col=order_col, values_only=True)
                         if v not in (None, ""))
            if p_rows and len(row_of) != p_rows:
                warns.append(f"底稿订单行数 {len(row_of)} 与上次产物 {p_rows} 不一致"
                             f"（{os.path.basename(prev_path)}），请确认底稿是否选对")
        except Exception:
            pass
    if unmatched:
        warns.append(f"{len(unmatched)} 个作业单在底稿里找不到，可能是底稿版次较旧")
    if sum(ok_conflict.values()):
        warns.append(f"{sum(ok_conflict.values())} 格源表说无欠料、底稿却有欠料明细，"
                     f"已保留明细未改动，请人工核对")

    # 铁律自检：A/B 空白 → 回复确认必空
    rule_bad = 0
    for _who, b in blocks.items():
        for r in range(hdr_row + 1, ws.max_row + 1):
            s = ws.cell(row=r, column=b["reply"]).value
            if s is None or str(s).strip() == "":
                continue
            a = ws.cell(row=r, column=b["info_a"]).value
            bb = ws.cell(row=r, column=b["info_b"]).value
            if (a is None or str(a).strip() == "") and (bb is None or str(bb).strip() == ""):
                rule_bad += 1
    if rule_bad:
        warns.append(f"铁律违规 {rule_bad} 格：A/B 空白但回复确认有值")

    # A1 标注更新日期与数据来源
    if not args.dry_run:
        a1 = ws.cell(row=1, column=1)
        notes = [f"更新日期 {stat_date:%Y-%m-%d}｜数据来源 {os.path.basename(src)}"]
        if yield_info.get("可用"):
            notes.append(f"预计产量扣 MES 累计投产（{yield_info.get('MES文件', '')}）")
        if tuyin_info.get("可用"):
            notes.append(f"涂印回复取自 {tuyin_info.get('源文件', '')}")
        if fu_info.get("可用") and fu_info.get("衔接新行"):
            notes.append(f"衔接不欠料工单 {fu_info['衔接新行']} 单（{os.path.basename(fu_path)}）")
        if dq_info.get("可用") and dq_info.get("标注格位"):
            notes.append(f"外购件待检标注 {dq_info['标注行数']} 行（{os.path.basename(dq_path)}）")
        if drop_info.get("可用") and (drop_info.get("主表剔除单数") or drop_info.get("衔接环节同口径跳过")):
            n_all = drop_info["主表剔除单数"] + (drop_info.get("衔接环节同口径跳过") or 0)
            notes.append(f"剔除已完成投料的不欠料工单 {n_all} 单"
                         f"（{drop_info.get('MES文件') or 'MES'} 累计投产≥预计产量）")
        a1.value = "｜".join(notes)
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
        "无欠料标OK": sum(ok_written.values()) if args.mark_ok else 0,
        "按人标OK": dict(ok_written) if args.mark_ok else {},
        "清除OK残留": ok_residue,
        "冲突未动(源无欠料/底稿有明细)": sum(ok_conflict.values()),
        "冲突明细": dict(ok_conflict),
        "手写块清空": hw_clear,
        "手写块归一最晚日期": hw_date,
        "回复确认列合计非空": sum(written.values()) + (sum(ok_written.values()) if args.mark_ok else 0),
        "覆盖旧值": cleared,
        "目标欠料信息为空却有回复": unpaired_total,
        "未配对留空": dict(unpaired) if not args.write_unpaired else "（--write-unpaired 已照写）",
        "预计产量(MES扣减)": yield_info,
        "涂装印刷回复": tuyin_info,
        "不欠料工单衔接": fu_info,
        "外购件待检": dq_info,
        "已完成投料剔除": drop_info,
        "铁律违规(A/B空但回复非空)": rule_bad,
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
