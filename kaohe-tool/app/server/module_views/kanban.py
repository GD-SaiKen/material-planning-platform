# -*- coding: utf-8 -*-
"""日欠料看板：引擎结果 -> 统一视图。"""
from __future__ import annotations

from . import common


def build(result, elapsed=0.0, log=""):
    view = common.normalize(result, elapsed, module="kanban",
                            title="日欠料看板", log=log)
    facts = result.get("facts") or {}

    if facts.get("already"):
        view["warnings"].append({
            "level": "info",
            "text": "看板内嵌数据已与这份欠料表一致，本次没有重写；"
                    "需要强制重新生成时勾选「强制重写」。",
        })

    orders = facts.get("orders") or 0
    lines = facts.get("lines") or 0
    if orders and not lines:
        view["warnings"].append({
            "level": "error",
            "text": "解析出 %d 个工单但 0 条欠料，疑似导出了筛选后的空欠料视图；"
                    "请换完整的 RENA 欠料表。" % orders,
        })

    return view
