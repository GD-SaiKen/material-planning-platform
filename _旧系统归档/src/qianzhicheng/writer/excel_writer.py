"""编排写入: 打开基准表 → 刷新订单明细 → 写日考核4格 → 保存。
这是全流程中唯一会改文件的地方,所有危险操作集中于此。
"""

import shutil
from datetime import date
from pathlib import Path
from typing import Optional

import openpyxl

from .backup import backup_original, self_check, rollback
from .whitelist import WhitelistWriter, FILL_YELLOW, FILL_RED

import re

from ..compute.dingdan_merge import MergedRow, MergeStats, SKIP
from ..compute.dabiao import 判定


def generate(
    master_path: Path,
    output_path: Path,
    archive_dir: Path,
    dingdan_merged: list[MergedRow],
    merge_stats: MergeStats,
    rikaohe_writes: dict[str, int | None],  # 部门 → 产出数(None=不写)
    rikaohe_col: int,  # 前制程块日期列号
    rikaohe_locate: dict,  # locate_date_all_blocks 的返回值
    target_date: date,
) -> dict:
    """执行完整写入流程,返回报告数据。

    rikaohe_writes: e.g. {'SP组装': 5412, 'BC组装': 560, 'LP组装': 450, '涂装': 7601}
    """
    # 1. 备份
    backup_path = backup_original(master_path, archive_dir)

    # 2. 复制到 output
    shutil.copy2(str(master_path), str(output_path))

    try:
        # 3. 以 data_only=False 打开(保公式)
        wb = openpyxl.load_workbook(str(output_path), data_only=False)

        # 4. 记下日考核行数和公式数 + 订单明细公式数(作为自检基线)
        ws_rk = wb["日考核"]
        expected_rk_rows = ws_rk.max_row
        expected_formulas = sum(
            1 for row in ws_rk.iter_rows()
            for c in row
            if isinstance(c.value, str) and c.value.startswith("=")
        )
        ws_dd = wb["订单明细"]
        expected_dd_formulas = sum(
            1 for row in ws_dd.iter_rows()
            for c in row
            if isinstance(c.value, str) and c.value.startswith("=")
        )

        # 5. 刷新订单明细
        # 保存尾部图例区(data_end_row之后,含备料前置期参考表等)
        tail_rows = _read_tail(ws_dd, dingdan_merged)
        _refresh_dingdan(ws_dd, dingdan_merged, merge_stats)
        _write_tail(ws_dd, dingdan_merged, tail_rows)

        # 6. 写日考核
        writer = WhitelistWriter()
        qianzhi = rikaohe_locate.get("qianzhi", {})
        zuzhuang = rikaohe_locate.get("zuzhuang", {})
        zz_col = zuzhuang.get("col", rikaohe_col)
        qz_col = qianzhi.get("col", rikaohe_col)

        # 组装3行(写组装块)
        for dept in ("SP组装", "BC组装", "LP组装"):
            val = rikaohe_writes.get(dept)
            if val is None:
                continue
            row = zuzhuang.get("rows", {}).get(dept)
            if not row:
                continue
            writer.allow(row, zz_col)
            target_val = _read_target(ws_rk, row)
            cell = ws_rk.cell(row, zz_col)
            writer.write_value(cell, row, zz_col, val)
            if target_val is not None and target_val > 0:
                color = "FFFF00" if 判定(val, target_val) else "FF0000"
                writer.write_fill(cell, row, zz_col, color)

        # 涂装1行(写前制程块)
        tz_val = rikaohe_writes.get("涂装")
        if tz_val is not None:
            tz_row = qianzhi.get("rows", {}).get("涂装")
            if tz_row:
                writer.allow(tz_row, qz_col)
                target_val = _read_target(ws_rk, tz_row)
                cell = ws_rk.cell(tz_row, qz_col)
                writer.write_value(cell, tz_row, qz_col, tz_val)
                if target_val is not None and target_val > 0:
                    color = "FFFF00" if 判定(tz_val, target_val) else "FF0000"
                    writer.write_fill(cell, tz_row, qz_col, color)

        # 7. 保存
        wb.save(str(output_path))
        wb.close()

        # 8. 自检
        check = self_check(
            output_path,
            expected_formulas=expected_formulas,
            expected_rikaohe_rows=expected_rk_rows or 740,
            expected_dingdan_rows=len(dingdan_merged),
            expected_dingdan_formulas=expected_dd_formulas,
        )

        all_pass = all(
            check.get(k, False)
            for k in ["文件可打开", "公式数不减少", "日考核行数不减少", "订单明细行数正确"]
        )
        if not all_pass:
            rollback(output_path, backup_path)
            return {
                "success": False,
                "error": f"自检失败: {check}",
                "check": check,
                "backup_path": str(backup_path),
            }

        return {
            "success": True,
            "check": check,
            "backup_path": str(backup_path),
            "写入摘要": writer.summary(),
            "订单明细变更": {
                "刷新": merge_stats.refreshed,
                "新增": merge_stats.added,
                "保留": merge_stats.kept,
            },
        }

    except Exception as e:
        rollback(output_path, backup_path)
        return {
            "success": False,
            "error": str(e),
            "backup_path": str(backup_path),
        }


def _refresh_dingdan(ws, merged: list[MergedRow], stats: MergeStats):
    """重写订单明细全部数据行。
    SKIP 格(col55/56)不写入 ← 保留原公式不碰。
    新行和需刷新行: 第1-54列写值; col55/56 生成公式(新行)或跳过。
    """
    new_total = len(merged)

    # 读取第3行原公式模板(用于新行生成)
    f55_template = str(ws.cell(3, 55).value or "")
    f56_template = str(ws.cell(3, 56).value or "")
    col55_is_formula = f55_template.startswith("=")
    col56_is_formula = f56_template.startswith("=")

    for i, mr in enumerate(merged):
        row_num = 3 + i
        for ci in range(56):
            val = mr.values[ci] if ci < len(mr.values) else None
            if val is SKIP:
                continue
            if val is not None:
                ws.cell(row_num, ci + 1).value = val

        # 生成col55/56公式: 所有行统一重生成, 避免行序变动后公式错位
        if mr.source in ("added", "refreshed", "kept"):
            if col55_is_formula:
                gen = _gen_formula(f55_template, row_num)
                ws.cell(row_num, 55).value = gen
            if col56_is_formula:
                gen = _gen_formula(f56_template, row_num)
                ws.cell(row_num, 56).value = gen

    # 清除多余旧行
    old_total = ws.max_row - 2
    if new_total < old_total:
        for r in range(3 + new_total, ws.max_row + 1):
            for c in range(1, ws.max_column + 1):
                if c in (55, 56):
                    continue
                ws.cell(r, c).value = None


def _gen_formula(template: str, row_num: int) -> str:
    """从第3行公式模板生成目标行号的公式。替换字母后的行号。"""
    if not template.startswith("="):
        return template
    return re.sub(r"([A-Z]+)3(?!\d)", r"\g<1>" + str(row_num), template)


def _read_target(ws, row: int) -> int | None:
    """读 D 列目标值。"""
    v = ws.cell(row, 4).value
    if isinstance(v, (int, float)):
        return int(v)
    return None


def _read_tail(ws, merged: list[MergedRow]) -> list[tuple[int, list]]:
    """读取订单明细数据区之后的尾部行(图例/备注区),含公式原文。
    返回: [(原行号, [1-56列值]), ...]
    """
    old_end = max((m.old_row_num for m in merged if m.old_row_num), default=2)
    sheet_end = ws.max_row
    if old_end >= sheet_end:
        return []
    result = []
    for r in range(old_end + 1, sheet_end + 1):
        row_data = []
        for c in range(1, 57):
            row_data.append(ws.cell(r, c).value)
        if any(v is not None for v in row_data):
            result.append((r, row_data))
    return result


def _write_tail(ws, merged: list[MergedRow], tail_rows: list[tuple[int, list]]):
    """将尾部行写到新数据区之后,并修正A列公式中的行号偏移。"""
    if not tail_rows:
        return
    new_start = 3 + len(merged)
    old_start = tail_rows[0][0]
    offset = new_start - old_start
    for i, (old_r, row_data) in enumerate(tail_rows):
        target_r = new_start + i
        for c in range(56):
            v = row_data[c]
            if v is not None:
                ws.cell(target_r, c + 1).value = _adjust_formula(v, offset, old_start)


def _adjust_formula(value, offset: int, min_row: int):
    """将公式中 >= min_row 的行号引用偏移 offset。非公式原样返回。"""
    if not isinstance(value, str) or not value.startswith("="):
        return value

    def _shift(m):
        col = m.group(1)
        row = int(m.group(2))
        if row >= min_row:
            return f"{col}{row + offset}"
        return m.group(0)

    return re.sub(r"([A-Z]+)(\d+)", _shift, value)
