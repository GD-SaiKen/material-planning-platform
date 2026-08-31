"""MES 投产 → 组装车间日产出汇总(纯函数,不含 IO)。

已验证基准:
  7/27: SP=5294 BC=688 LP=582
  7/28: SP=5450 BC=816 LP=450
  7/29: SP=5412 BC=560 LP=450
"""

from datetime import date


def rollup_by_date(mes_rows: list[dict], target_date: date) -> dict[str, int | None]:
    """从 MES 行汇总指定日期的组装产出。
    mes_rows: [{'日期':date,'工作中心':str,'当班完工':int},...]
    返回: {'SP组装': int|None, 'BC组装': int|None, 'LP组装': int|None}
    若无该日期数据, 返回空dict(表示'无数据,不应写入')
    """
    result = {"SP组装": 0, "BC组装": 0, "LP组装": 0}
    found_any = False
    for row in mes_rows:
        if row["日期"] != target_date:
            continue
        wc = row.get("工作中心", "") or ""
        dept = _map_worksite(wc)
        if dept in result:
            output = row.get("当班完工", 0) or 0
            result[dept] += int(output)
            found_any = True
    if not found_any:
        return {}
    return result


def rollup_multi(mes_rows: list[dict], target_dates: list[date]) -> dict[date, dict[str, int]]:
    return {d: rollup_by_date(mes_rows, d) for d in target_dates}


def _map_worksite(site: str) -> str:
    upper = site.upper()
    if "SP" in upper:
        return "SP组装"
    if "BC" in upper:
        return "BC组装"
    if "LP" in upper:
        return "LP组装"
    return "未知"
