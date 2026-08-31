"""订单明细三路合并(纯函数)。

以工单号为键:
  1. QLBG + 订单明细 都有 → QLBG 刷新 1-45 列, 46-54 列原样保留, 55/56=SKIP
  2. 只在 QLBG     → 新行, 1-45 列来自 QLBG, 46-54 列留空, 55/56=SKIP
  3. 只在 订单明细   → 1-54 列原样保留, 55/56=SKIP

col55/56 是公式(自制欠料/外购欠料),写入时跳过,保留原公式或生成新公式。

返回: (新行列表, 变更统计)
"""

from dataclasses import dataclass, field
from typing import Any, Optional

from ..sources.qlbg_raw import map_qlbg_to_dingdan_cols


# 哨兵值: 写入时跳过该格(不改变原文件内容)
SKIP = object()


@dataclass
class MergeStats:
    refreshed: int = 0    # QLBG ↔ 订单明细 刷新(第1类)
    added: int = 0        # 仅 QLBG 新增(第2类)
    kept: int = 0         # 仅订单明细 保留(第3类)
    qty_blanks: int = 0   # 95 处预计产量空白
    col46_56_preserved: int = 0  # 保留列逐格确认数
    warnings: list[str] = field(default_factory=list)


@dataclass
class MergedRow:
    工单号: str
    values: list  # 1-56 列(0-indexed list, 即 values[0]=col1..values[55]=col56)
    source: str  # 'refreshed' | 'added' | 'kept'
    old_row_num: int = 0  # 原订单明细行号(新增为0)
    qty_was_blank: bool = False  # 预计产量 QLBG 有但订单明细空


def merge(qlbg_rows: list[dict], dingdan_rows, col_map: dict[int, int] | None = None) -> tuple[list[MergedRow], MergeStats]:
    """执行三路合并。返回(新行列表, 统计)。"""
    if col_map is None:
        col_map = map_qlbg_to_dingdan_cols()

    stats = MergeStats()

    # 建索引
    qlbg_by_gh: dict[str, dict] = {}
    for r in qlbg_rows:
        gh = r["_gongdan"]
        qlbg_by_gh[gh] = r

    dd_by_gh: dict[str, Any] = {}
    for r in dingdan_rows:
        dd_by_gh[r.工单号] = r

    # 订单明细 col12(预计产量) 在 values list 中 index=11
    QTY_IDX = 11

    result: list[MergedRow] = []

    # 第1类: 两表都有 → QLBG 刷新 1-45, 保留 46-54, 55/56=SKIP
    for gh, qr in qlbg_by_gh.items():
        if gh in dd_by_gh:
            dr = dd_by_gh[gh]
            new_vals = [None] * 56

            # 1-45 列来自 QLBG
            for qc in range(1, 46):
                dc = col_map.get(qc, qc)
                if 1 <= dc <= 56:
                    new_vals[dc - 1] = qr.get(qc)

            # 46-54 列原样保留(手工维护区)
            for dc in range(46, 55):
                if dc - 1 < len(dr.raw_values):
                    new_vals[dc - 1] = dr.raw_values[dc - 1]
                    stats.col46_56_preserved += 1

            # 55/56 跳过(公式,不碰)
            new_vals[54] = SKIP
            new_vals[55] = SKIP

            # 检测预计产量空白
            qty_blank = False
            if qr.get(16) is not None and dr.raw_values[QTY_IDX] is None:
                stats.qty_blanks += 1
                qty_blank = True

            result.append(MergedRow(
                工单号=gh, values=new_vals, source="refreshed",
                old_row_num=dr.row_num, qty_was_blank=qty_blank,
            ))
            stats.refreshed += 1

    # 第2类: 只在 QLBG → 新行, 1-45 来自 QLBG, 46-54 留空, 55/56=SKIP
    for gh, qr in qlbg_by_gh.items():
        if gh not in dd_by_gh:
            new_vals = [None] * 56
            for qc in range(1, 46):
                dc = col_map.get(qc, qc)
                if 1 <= dc <= 56:
                    new_vals[dc - 1] = qr.get(qc)
            new_vals[54] = SKIP
            new_vals[55] = SKIP
            result.append(MergedRow(
                工单号=gh, values=new_vals, source="added",
            ))
            stats.added += 1

    # 第3类: 只在订单明细 → 整行原样保留(55/56=SKIP,不写公式格的缓存值)
    for gh, dr in dd_by_gh.items():
        if gh not in qlbg_by_gh:
            vals = list(dr.raw_values)  # 复制
            while len(vals) < 56:
                vals.append(None)
            vals[54] = SKIP
            vals[55] = SKIP
            result.append(MergedRow(
                工单号=gh, values=vals, source="kept",
                old_row_num=dr.row_num,
            ))
            stats.kept += 1

    if stats.qty_blanks > 0:
        stats.warnings.append(
            f"{stats.qty_blanks} 处「预计产量」在 QLBG 有值但订单明细为空,已暂留空,请核实"
        )

    # 按原行号排序: 已有行回到原位, 新增行(old_row_num=0)追加到尾部
    result.sort(key=lambda m: (m.old_row_num == 0, m.old_row_num))

    return result, stats
