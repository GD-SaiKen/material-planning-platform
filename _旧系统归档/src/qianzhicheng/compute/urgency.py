from datetime import date, timedelta

_LEAD_TIME: dict[str, int] = {
    "精机": 5,
}


def 前置期(部门: str) -> int:
    if "精机" in 部门:
        return 5
    return 10


def 应备料完成日(上线日期: date, 部门: str = "") -> date:
    return 上线日期 - timedelta(days=前置期(部门))


def 剩余天数(上线日期: date, 观测日: date, 部门: str = "") -> int:
    """返回剩余天数,负数为逾期。"""
    deadline = 应备料完成日(上线日期, 部门)
    return (deadline - 观测日).days
