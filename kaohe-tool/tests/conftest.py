from __future__ import annotations

import hashlib
from pathlib import Path

import pytest


ROW_NAMES = [
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）",
    "精机", "外采", "涂装", "印刷", "SP组装", "BC组装", "LP组装",
]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture
def complete_rows():
    return [
        {"name": name, "value": 1000 + index, "target": 900}
        for index, name in enumerate(ROW_NAMES)
    ]
