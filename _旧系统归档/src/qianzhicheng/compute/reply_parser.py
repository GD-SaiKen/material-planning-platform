import re
from datetime import date, datetime

from ..domain.enums import 回复状态


_CN_DATE = re.compile(r"^(\d{1,2})月(\d{1,2})日?$")
_ISO_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_SHORT_DATE = re.compile(r"(\d{1,2})[/\-月](\d{1,2})")
_HAS_DATE = re.compile(r"\d{1,2}[/\-月]\d{1,2}")


def 解析回复(原文: str, 观测日: date | None = None) -> tuple[回复状态, date | None, str | None]:
    """解析自由文本回复 → (状态, 承诺交期, 备注)."""
    if not 原文 or not 原文.strip():
        return 回复状态.未回复, None, None

    s = 原文.strip()

    if s.upper() == "OK":
        return 回复状态.已确认齐料, None, None

    if s.startswith("?") or s.startswith("？"):
        return 回复状态.反问待澄清, None, None

    dates = _extract_dates(s, 观测日)
    if dates:
        latest = max(dates)
        return 回复状态.已承诺待验证, latest, f"提取多日期:{dates}" if len(dates) > 1 else None

    if s in ("已生产完，待入", "已生产完待入", "生产中"):
        return 回复状态.已承诺待验证, None, s

    if s in ("损耗", "报废"):
        return 回复状态.无法解析, None, s

    return 回复状态.无法解析, None, s


def _extract_dates(s: str, obday: date | None) -> list[date]:
    found: list[date] = []

    iso = _ISO_DATE.match(s)
    if iso:
        try:
            d = datetime.strptime(iso.group(1), "%Y-%m-%d").date()
            found.append(d)
            s = s[len(iso.group(1)):]
        except ValueError:
            pass

    for m in _SHORT_DATE.finditer(s):
        try:
            month = int(m.group(1))
            day = int(m.group(2))
            if 1 <= month <= 12 and 1 <= day <= 31:
                y = _infer_year(month, day, obday)
                found.append(date(y, month, day))
        except ValueError:
            continue

    cn = _CN_DATE.match(s)
    if cn:
        try:
            month = int(cn.group(1))
            day = int(cn.group(2))
            if 1 <= month <= 12 and 1 <= day <= 31:
                y = _infer_year(month, day, obday)
                found.append(date(y, month, day))
        except ValueError:
            pass

    return found


def _infer_year(month: int, day: int, obday: date | None) -> int:
    if obday is None:
        from datetime import date as dt
        obday = dt.today()
    y = obday.year
    candidate = date(y, month, day)
    if candidate < obday:
        if obday.month > 6 and month < 7:
            candidate = date(y + 1, month, day)
    return candidate.year
