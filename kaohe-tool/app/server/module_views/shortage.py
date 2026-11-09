# -*- coding: utf-8 -*-
"""前车间欠料分析：引擎结果 -> 统一视图。"""
from __future__ import annotations

from . import common


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def build(result, elapsed=0.0, log=""):
    view = common.normalize(result, elapsed, module="shortage",
                            title="前车间欠料分析", log=log)
    facts = result.get("facts") or {}

    failed = _int(facts.get("failed"))
    if failed:
        view["warnings"].insert(0, {
            "level": "error",
            "text": "有 %d 条欠料单元格解析失败（不是「料号---欠料-数量」格式）。"
                    "修复源表前不要下发本表。" % failed,
        })

    overlap = _int(facts.get("overlap"))
    if overlap:
        view["warnings"].append({
            "level": "warn",
            "text": "有 %d 个料号两边都出现（A、B 两列）：两边各自统计，别重复下单。" % overlap,
        })
    return view
