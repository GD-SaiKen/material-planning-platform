# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path

from . import config


WORKBOOK_IO_LOCK = threading.RLock()
_MASTER_DATE = re.compile(r"(\d{8})")
_ROW_NAMES = tuple(item["name"] for item in config.ROWS)
_READY_DAILY = tuple(item["name"] + "(日)" for item in config.ROWS[:6])


class ExportConflict(RuntimeError):
    pass


class IncompleteExport(RuntimeError):
    pass


def _master_date(master_path: str | os.PathLike[str]) -> date:
    match = _MASTER_DATE.search(Path(master_path).name)
    if not match:
        raise ExportConflict("当前主表文件名没有 8 位日期")
    return date.fromisoformat(
        f"{match.group(1)[0:4]}-{match.group(1)[4:6]}-{match.group(1)[6:8]}"
    )


def validate_export_date(target_date: date, master_path: str | os.PathLike[str]) -> None:
    current = _master_date(master_path)
    if target_date != current:
        raise ExportConflict(f"只能导出当前主表日期 {current.isoformat()}，历史日期仅可预览")


def validate_rows(rows: list[dict]) -> None:
    names = [row.get("name") for row in rows]
    if len(rows) != len(_ROW_NAMES) or set(names) != set(_ROW_NAMES) or len(names) != len(set(names)):
        raise IncompleteExport("聚合结果必须包含且只包含规范 11 行")
    bad = [row["name"] for row in rows if not isinstance(row.get("value"), (int, float)) or isinstance(row.get("value"), bool)]
    if bad:
        raise IncompleteExport("以下部门没有有效数值：" + "、".join(bad))


def promotion_destination(source_dir: str | os.PathLike[str], target_date: date) -> Path:
    next_date = target_date + timedelta(days=1)
    return Path(source_dir) / f"中宇产能表{next_date:%Y%m%d}.xlsx"


def validate_promotion_paths(master_path: str | os.PathLike[str], destination: str | os.PathLike[str]) -> None:
    master = Path(master_path).resolve()
    dest = Path(destination).resolve()
    if master == dest:
        raise ExportConflict("提升目标与输入主表同名，已拒绝覆盖")
    if dest.exists():
        raise ExportConflict(f"下一日主表已经存在：{dest.name}")


def validate_write_result(result: dict) -> None:
    if result.get("success") is not True:
        raise IncompleteExport("11 个核心格没有全部写入")
    if result.get("skipped"):
        raise IncompleteExport("存在跳过的必需写入格")
    actual = {item.get("name") for item in result.get("written", [])}
    required = set(_ROW_NAMES) | set(_READY_DAILY)
    missing = sorted(required - actual)
    if missing:
        raise IncompleteExport("缺少必需写入：" + "、".join(missing))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def promote_output_atomic(output_path: str | os.PathLike[str], destination: str | os.PathLike[str]) -> Path:
    source = Path(output_path)
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        shutil.copy2(source, temp_path)
        if _sha256(source) != _sha256(temp_path):
            raise OSError("提升前后文件哈希不一致")
        if dest.exists():
            raise ExportConflict(f"下一日主表已经存在：{dest.name}")
        os.replace(temp_path, dest)
        return dest
    finally:
        temp_path.unlink(missing_ok=True)
