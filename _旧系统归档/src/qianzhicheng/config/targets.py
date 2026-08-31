import yaml
from dataclasses import asdict
from datetime import date
from pathlib import Path
from ..domain.models import 目标配置


_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent.parent / "config" / "targets.yaml"


def load_targets(path: Path | None = None) -> list[目标配置]:
    p = path or _CONFIG_PATH
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return [
        目标配置(
            部门=item["部门"],
            生效周起始=date.fromisoformat(item["生效周起始"]),
            每日目标套数=item["每日目标套数"],
        )
        for item in (raw or [])
    ]


def save_targets(targets: list[目标配置], path: Path | None = None) -> None:
    p = path or _CONFIG_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    items = [
        {
            "部门": t.部门,
            "生效周起始": t.生效周起始.isoformat(),
            "每日目标套数": t.每日目标套数,
        }
        for t in targets
    ]
    with open(p, "w", encoding="utf-8") as f:
        yaml.dump(items, f, allow_unicode=True, sort_keys=False)
