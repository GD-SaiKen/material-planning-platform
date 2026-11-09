# -*- coding: utf-8 -*-
"""工作目录扫描与源文件识别。

识别规则（与使用说明一致）：
  master  中宇产能表*.xlsx，文件名里的 8 位日期决定写入哪一天
  qlbg    QLBG*.xlsx         欠料，按工单号覆盖订单明细
  tuyin   齐套涂印*.xlsx     涂装 / 印刷齐套数
  mes     其余 .xlsx         按首行表头（生产日期/工作中心/当班完工）识别，
                             所以文件名可以是一串随机 hash

本模块只读文件系统，不写文件、不启动进程，便于单元测试。
"""
from __future__ import annotations

import os
import re
import time

DATE_RE = re.compile(r"(20\d{6})")
MES_HEADERS = ("生产日期", "工作中心", "当班完工")

SLOTS = (
    {"key": "master", "label": "中宇产能表", "note": "底稿 · 决定写入哪一天"},
    {"key": "qlbg", "label": "QLBG 欠料", "note": "欠料 · 覆盖订单明细"},
    {"key": "tuyin", "label": "齐套涂印 V2", "note": "涂装 / 印刷齐套数"},
    {"key": "mes", "label": "MES 投产", "note": "当班完工 · 按内容识别"},
)
SLOT_KEYS = tuple(s["key"] for s in SLOTS)


def file_info(path):
    """给前端的文件描述。stat 失败也返回结构，避免一个坏文件拖垮整次扫描。"""
    name = os.path.basename(path)
    match = DATE_RE.search(name)
    try:
        st = os.stat(path)
        return {
            "name": name,
            "path": path,
            "size": st.st_size,
            "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
            "date": match.group(1) if match else "",
        }
    except (IOError, OSError):
        return {"name": name, "path": path, "size": 0, "mtime": "", "date": match.group(1) if match else ""}


def _is_workbook(name):
    return name.lower().endswith((".xlsx", ".xlsm")) and not name.startswith("~$")


def list_candidates(workdir):
    """列出四个槽位的候选文件，按“日期新 -> 修改时间新”排序。"""
    empty = {"master": [], "qlbg": [], "tuyin": [], "mes": []}
    try:
        names = os.listdir(workdir)
    except (IOError, OSError):
        return empty

    items = [file_info(os.path.join(workdir, n)) for n in names if _is_workbook(n)]
    if not items:
        return empty

    def pick(prefix):
        matched = [x for x in items if x["name"].startswith(prefix)]
        return sorted(matched, key=lambda x: (x["date"], x["mtime"]), reverse=True)

    master = pick("中宇产能表")
    qlbg = pick("QLBG")
    tuyin = pick("齐套涂印")

    used = set(x["path"] for x in master + qlbg + tuyin)
    others = [x for x in items if x["path"] not in used]
    mes = sorted(others, key=lambda x: x["mtime"], reverse=True)

    return {"master": master, "qlbg": qlbg, "tuyin": tuyin, "mes": mes}


def is_mes_file(path):
    """按首行表头识别 MES 投产表；任何异常都当作“不是”，不向上抛。"""
    if not path or not os.path.isfile(path):
        return False
    try:
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[wb.sheetnames[0]]
            row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
        finally:
            wb.close()
        headers = [str(x) for x in row if x]
        return all(key in headers for key in MES_HEADERS)
    except Exception:
        return False


def guess_out_name(master_path):
    """产物名 = 底稿文件名日期 + 1 天。

    与引擎的默认命名一致；放在这里是为了扫描阶段就能告诉用户“会生成哪一天的表”。
    """
    if not master_path:
        return ""
    match = DATE_RE.search(os.path.basename(master_path))
    if not match:
        return ""
    try:
        day = time.strptime(match.group(1), "%Y%m%d")
        nxt = time.localtime(time.mktime(day) + 86400)
        return "中宇产能表%s.xlsx" % time.strftime("%Y%m%d", nxt)
    except (ValueError, OverflowError, OSError):
        return ""


def master_date(master_path):
    """底稿文件名里的日期，返回 YYYY-MM-DD；识别不到返回空串。"""
    if not master_path:
        return ""
    match = DATE_RE.search(os.path.basename(master_path))
    if not match:
        return ""
    raw = match.group(1)
    return "%s-%s-%s" % (raw[0:4], raw[4:6], raw[6:8])


def scan(workdir):
    """一次扫描的完整结果：候选、默认选中的文件、槽位就绪状态。"""
    candidates = list_candidates(workdir)
    picked = {key: (candidates[key][0]["path"] if candidates[key] else "") for key in SLOT_KEYS}
    slots = []
    for spec in SLOTS:
        chosen = picked[spec["key"]]
        slots.append({
            "key": spec["key"],
            "label": spec["label"],
            "note": spec["note"],
            "ready": bool(chosen),
            "file": chosen,
        })
    master = picked.get("master", "")
    return {
        "dir": workdir,
        "candidates": candidates,
        "picked": picked,
        "slots": slots,
        "masterDate": master_date(master),
        "outputName": guess_out_name(master),
        "readyCount": sum(1 for s in slots if s["ready"]),
        "readyTotal": len(slots),
    }
