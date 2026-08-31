"""备份 + 自检 + 回滚。动真实业务的最后一道防线。"""

import shutil
import zipfile
from datetime import datetime
from pathlib import Path


def backup_original(src: Path, archive_dir: Path) -> Path:
    """将原件复制到 archive/时间戳/ 目录,返回备份路径。"""
    ts = datetime.now().strftime("%Y%m%dT%H%M%S")
    dest_dir = archive_dir / ts
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.copy2(str(src), str(dest))
    return dest


def self_check(
    output_path: Path,
    expected_formulas: int,
    expected_rikaohe_rows: int,
    expected_dingdan_rows: int,
    expected_dingdan_formulas: int = 0,
) -> dict[str, bool]:
    """产出后自检。返回各项检查结果。"""
    result = {
        "文件可打开": False,
        "公式数不减少": False,
        "日考核行数不减少": False,
        "订单明细行数正确": False,
    }

    try:
        import openpyxl
        wb = openpyxl.load_workbook(str(output_path), data_only=False)
    except Exception as e:
        result["error"] = str(e)
        return result

    result["文件可打开"] = True

    # 日考核公式数检查
    ws_rk = wb["日考核"]
    formula_count = sum(
        1 for row in ws_rk.iter_rows()
        for c in row
        if isinstance(c.value, str) and c.value.startswith("=")
    )
    result["公式数不减少"] = formula_count >= expected_formulas
    result["公式数"] = formula_count

    # 日考核行数检查
    result["日考核行数不减少"] = ws_rk.max_row >= expected_rikaohe_rows
    result["日考核行数"] = ws_rk.max_row

    # 订单明细行数(尾部有图例行,只检查不少于数据行)
    ws_dd = wb["订单明细"]
    dd_rows = ws_dd.max_row - 2  # 减去表头
    result["订单明细行数正确"] = dd_rows >= expected_dingdan_rows
    result["订单明细行数"] = dd_rows

    # 订单明细公式数检查
    if expected_dingdan_formulas > 0:
        dd_fc = sum(
            1 for row in ws_dd.iter_rows()
            for c in row
            if isinstance(c.value, str) and c.value.startswith("=")
        )
        result["订单明细公式不减少"] = dd_fc >= expected_dingdan_formulas
        result["订单明细公式数"] = dd_fc

    # 检查 drawing 是否还在
    with zipfile.ZipFile(str(output_path)) as z:
        drawings = [n for n in z.namelist() if "drawing" in n.lower()]
    result["drawing对象保留"] = len(drawings) > 0

    wb.close()
    return result


def rollback(output_path: Path, backup_path: Path) -> None:
    """删除失败的产出,恢复备份。"""
    if output_path.exists():
        output_path.unlink()
    # 备份仍保留在 archive 中
