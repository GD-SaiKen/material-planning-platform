"""系统产出 vs 真实总表 逐格对比。

仅用于开发期自证与交付演示,不进入日常流程。
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CompareResult:
    label: str = ""
    total: int = 0
    match: int = 0
    mismatch: int = 0
    system_empty: int = 0  # 系统留空,真实有值
    details: list[dict] = field(default_factory=list)


def compare(output_path: str | Path, real_path: str | Path) -> dict:
    """逐格对比两个总表,返回分类汇总。"""
    import openpyxl

    wb_sys = openpyxl.load_workbook(str(output_path), data_only=True)
    wb_real = openpyxl.load_workbook(str(real_path), data_only=True)

    results = {}

    # 1. 日考核
    rk = _compare_sheet(
        wb_sys["日考核"], wb_real["日考核"],
        "日考核",
        skip_formula_cells=False,
    )
    results["日考核"] = rk

    # 2. 订单明细
    dd = _compare_sheet(
        wb_sys["订单明细"], wb_real["订单明细"],
        "订单明细",
        skip_formula_cells=True,  # col55/56 是公式,data_only 值来自缓存,不参与对比
    )
    results["订单明细"] = dd

    wb_sys.close()
    wb_real.close()
    return results


def _compare_sheet(ws_sys, ws_real, label: str, skip_formula_cells: bool = False) -> CompareResult:
    r = CompareResult(label=label)
    max_row = max(ws_sys.max_row, ws_real.max_row)
    max_col = max(ws_sys.max_column, ws_real.max_column)

    for row in range(1, max_row + 1):
        for col in range(1, max_col + 1):
            vs = ws_sys.cell(row, col).value
            vr = ws_real.cell(row, col).value

            # 跳过都为空的行
            if vs is None and vr is None:
                continue

            r.total += 1

            # 系统留空,真实有值 → 预期差异
            if vs is None and vr is not None:
                r.system_empty += 1
                if len(r.details) < 30:
                    r.details.append({
                        "row": row, "col": col,
                        "coord": f"{chr(64+col)}{row}" if col <= 26 else f"col{col}r{row}",
                        "system": None, "real": str(vr)[:40],
                        "type": "system_empty",
                    })
                continue

            # 系统有值,真实为空 → 意外
            if vs is not None and vr is None:
                r.mismatch += 1
                if len(r.details) < 30:
                    r.details.append({
                        "row": row, "col": col,
                        "coord": f"{chr(64+col)}{row}" if col <= 26 else f"col{col}r{row}",
                        "system": str(vs)[:40], "real": None,
                        "type": "extra",
                    })
                continue

            # 都有值,比较
            sv = str(vs).strip()
            rv = str(vr).strip()
            if sv == rv:
                r.match += 1
            else:
                r.mismatch += 1
                if len(r.details) < 50:
                    r.details.append({
                        "row": row, "col": col,
                        "coord": f"{chr(64+col)}{row}" if col <= 26 else f"col{col}r{row}",
                        "system": str(vs)[:40], "real": str(vr)[:40],
                        "type": "mismatch",
                    })

    return r


def summary_text(results: dict) -> str:
    """生成可读的对比摘要。"""
    lines = []
    for key, r in results.items():
        lines.append(f"--- {key} ---")
        lines.append(f"  总格数: {r.total}")
        lines.append(f"  一致: {r.match}")
        lines.append(f"  不一致: {r.mismatch}")
        lines.append(f"  系统留空: {r.system_empty}")
        lines.append(f"  差异详情({len(r.details)}条):")
        for d in r.details[:20]:
            lines.append(
                f"    {d['coord']:8s} | 系统:{str(d['system'])[:25]:26s} | 真实:{str(d['real'])[:25]}"
            )
    return "\n".join(lines)
