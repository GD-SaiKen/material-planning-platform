# -*- coding: utf-8 -*-
"""生成总表副本(写 11 行实算 + 5 日格上色,绝不碰公式,绝不改原表)。

安全红线:
  1) shutil.copy 原总表到 输出/,原文件零改动。
  2) 以 data_only=False 打开副本(保留公式)。
  3) 只写 11 个目标格: 产出块 SP/BC/LP 日列、齐料块 涂装/印刷 日列、
     齐料块 注塑/注塑涂/注塑组/五金/精机/外采 累计列。
  4) 写前检查:目标格当前值若含 '=' 一律跳过(防误伤公式)。
  5) 上色:仅当日量(日列)按 值≥目标→黄、否则→红;累计列(6 前工序)不上色。
"""
import os
import shutil

import openpyxl
from openpyxl.styles import PatternFill

from . import config
from .kaohe import locate_blocks

# 11 行实算的写回目标:(行名 → 块类型, 用哪一列)
# 日列 = daily_col(当日 E:K), 累计列 = cum_col(当日 R:X)
实算写回 = {
    "SP组装": {"block": "zuzhuang", "col": "daily"},
    "BC组装": {"block": "zuzhuang", "col": "daily"},
    "LP组装": {"block": "zuzhuang", "col": "daily"},
    "涂装": {"block": "qianzhi", "col": "daily"},
    "印刷": {"block": "qianzhi", "col": "daily"},
    "注塑": {"block": "qianzhi", "col": "cum"},
    "注塑（涂装）": {"block": "qianzhi", "col": "cum"},
    "注塑（组装）": {"block": "qianzhi", "col": "cum"},
    "五金（压铸，冲压）": {"block": "qianzhi", "col": "cum"},
    "精机": {"block": "qianzhi", "col": "cum"},
    "外采": {"block": "qianzhi", "col": "cum"},
}

FILL_OK = PatternFill(start_color=config.FILL_OK, end_color=config.FILL_OK, fill_type="solid")
FILL_BAD = PatternFill(start_color=config.FILL_BAD, end_color=config.FILL_BAD, fill_type="solid")


def export_copy(target_date, rows, sources=None):
    """按 11 行实算写回副本 + 5 日格上色。返回 {path, written, skipped, success}。

    rows: assemble_rows 的返回值(11 行结果对象)。sources 缺省时从 inbox 解析。
    """
    sources = sources or config.require_sources()
    master = sources["master"]

    os.makedirs(config.OUT_DIR, exist_ok=True)
    out_name = f"中宇产能表_{target_date.isoformat()}_自动填.xlsx"
    out_path = os.path.join(config.OUT_DIR, out_name)

    # 1. 复制原件 → 副本(绝不改原表)
    shutil.copy2(master, out_path)

    # 2. 打开副本(保留公式)
    wb = openpyxl.load_workbook(out_path, data_only=False)
    try:
        ws = wb["日考核"]
        locate = locate_blocks(ws, target_date)
        qianzhi = locate.get("qianzhi") or {"rows": {}, "daily_col": 0, "cum_col": 0}
        zuzhuang = locate.get("zuzhuang") or {"rows": {}, "daily_col": 0, "cum_col": 0}

        row_by_name = {r["name"]: r for r in rows}

        written = []
        skipped = []
        for name, spec in 实算写回.items():
            row = row_by_name.get(name)
            value = row.get("value") if row else None
            if value is None:
                skipped.append({"name": name, "reason": "无数据", "cell": None})
                continue
            block = zuzhuang if spec["block"] == "zuzhuang" else qianzhi
            r = block["rows"].get(name)
            col = block["daily_col"] if spec["col"] == "daily" else block["cum_col"]
            if not r or not col:
                skipped.append({"name": name, "reason": "未定位到格", "cell": None})
                continue

            cell = ws.cell(r, col)
            coord = f"{openpyxl.utils.get_column_letter(col)}{r}"
            # 3. 公式防护:目标格若含 '=' 跳过
            cur = cell.value
            if isinstance(cur, str) and cur.startswith("="):
                skipped.append({"name": name, "reason": "目标格是公式", "cell": coord})
                continue
            cell.value = value
            # 5. 上色:仅日列(SP/BC/LP/涂装/印刷),累计列(6 前工序)不参与
            if spec["col"] == "daily":
                target = row.get("target")
                if target is not None and target > 0:
                    cell.fill = FILL_OK if value >= target else FILL_BAD
            written.append({"name": name, "cell": coord, "value": value})

        wb.save(out_path)
    finally:
        wb.close()

    return {
        "path": out_path,
        "written": written,
        "skipped": skipped,
        "success": len(written) == 11,
    }
