# -*- coding: utf-8 -*-
"""模块视图适配层：引擎 JSON -> 前端统一视图。

_BUILDERS 是运行期注册表：每个模块把 build 函数放进来。
没有专属适配器的模块走 common.normalize（通用契约）。
"""
from . import common
from . import month_plan, no_reply, reply, shortage

_BUILDERS = {
    "reply": reply.build,
    "no-reply": no_reply.build,
    "shortage": shortage.build,
    "month-plan": month_plan.build,
}


def build(key, result, elapsed=0.0, log=""):
    builder = _BUILDERS.get(key)
    if builder is None:
        return common.normalize(result, elapsed, module=key, log=log)
    return builder(result, elapsed, log)


def register(key, builder):
    _BUILDERS[key] = builder
