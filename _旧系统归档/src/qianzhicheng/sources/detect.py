"""按内容特征识别文件类型,不依赖文件名。"""

from pathlib import Path
from enum import Enum, auto
from dataclasses import dataclass

import openpyxl


class FileRole(Enum):
    MASTER = auto()      # 中宇产能表(基准总表)
    QLBG = auto()        # QLBG按人员RENA
    MES = auto()         # MES 投产导出
    TUYIN = auto()       # 齐套涂印V2邮件表
    UNKNOWN = auto()


@dataclass
class DetectedFile:
    path: Path
    role: FileRole
    label: str
    rows: int = 0


def detect(files: list[Path]) -> list[DetectedFile]:
    results: list[DetectedFile] = []
    for f in files:
        role = _identify(f)
        label = _label(role)
        results.append(DetectedFile(path=f, role=role, label=label))

    by_role: dict[FileRole, list[DetectedFile]] = {}
    for r in results:
        by_role.setdefault(r.role, []).append(r)

    unknowns = by_role.get(FileRole.UNKNOWN, [])
    if unknowns:
        names = ", ".join(str(d.path.name) for d in unknowns)
        raise FileNotFoundError(f"无法识别以下文件类型,请确认后重试: {names}")

    for role, label in [
        (FileRole.MASTER, "基准总表"),
        (FileRole.QLBG, "QLBG"),
        (FileRole.MES, "MES"),
        (FileRole.TUYIN, "涂印邮件表"),
    ]:
        items = by_role.get(role, [])
        if len(items) == 0:
            raise FileNotFoundError(f"缺少 {label}:未找到对应文件,请在 inbox 目录放入对应文件")
        if len(items) > 1:
            names = ", ".join(str(d.path.name) for d in items)
            raise FileNotFoundError(f"检测到多个 {label}: {names},请只保留一个")

    return results


def _identify(path: Path) -> FileRole:
    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception:
        return FileRole.UNKNOWN

    sheets_lower = {s.lower(): s for s in wb.sheetnames}

    for key, actual in sheets_lower.items():
        if "日考核" in key:
            ws = wb[actual]
            for row in ws.iter_rows(min_row=1, max_row=20, max_col=1, values_only=True):
                if row[0] and isinstance(row[0], str) and "注塑" in row[0]:
                    wb.close()
                    return FileRole.MASTER

    if "sheet2" in sheets_lower:
        ws = wb[sheets_lower["sheet2"]]
        r3 = [str(ws.cell(3, c).value or "") for c in range(1, 20)]
        if "需求来源" in r3 and "计划码" in r3:
            wb.close()
            return FileRole.QLBG

    for key, actual in sheets_lower.items():
        if "投产" in key:
            ws = wb[actual]
            r1 = [str(ws.cell(1, c).value or "") for c in range(1, 20)]
            if "生产日期" in r1 and "当班完工" in r1:
                wb.close()
                return FileRole.MES

    if "sheet1" in sheets_lower:
        ws = wb[sheets_lower["sheet1"]]
        for r in range(5, 12):
            v = str(ws.cell(r, 4).value or "")
            if "涂印转料至仓库日期" in v or "涂装转料" in v:
                wb.close()
                return FileRole.TUYIN

    wb.close()
    return FileRole.UNKNOWN


def _label(role: FileRole) -> str:
    return {
        FileRole.MASTER: "中宇产能表(基准总表)",
        FileRole.QLBG: "QLBG按人员RENA",
        FileRole.MES: "MES投产导出",
        FileRole.TUYIN: "齐套涂印V2邮件表",
        FileRole.UNKNOWN: "未知文件",
    }[role]
