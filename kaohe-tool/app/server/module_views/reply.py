# -*- coding: utf-8 -*-
"""采购欠料回复：引擎结果 -> 统一视图。"""
from __future__ import annotations

from . import common


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def build(result, elapsed=0.0, log=""):
    view = common.normalize(result, elapsed, module="reply",
                            title="采购欠料回复", log=log)
    facts = result.get("facts") or {}

    unpaired = _int(facts.get("unpaired"))
    if unpaired:
        view["warnings"].append({
            "level": "warn",
            "text": "有 %d 格「底稿欠料信息为空却有回复」，说明两张表口径不一致；"
                    "已按回复台账照写，请逐人核对。" % unpaired,
        })

    unmatched = _int(facts.get("unmatched"))
    if unmatched:
        view["warnings"].append({
            "level": "warn",
            "text": "有 %d 个作业单在 QLBG 底稿里找不到，底稿可能偏旧；"
                    "请换订单行数最多的最新 RENA 导出。" % unmatched,
        })
    return view
