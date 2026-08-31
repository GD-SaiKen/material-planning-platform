from ..domain.models import 日考核格子
from .dabiao import 判定


class DiffResult:
    def __init__(self):
        self.diffs: list[dict] = []
        self.total_colored: int = 0
        self.match: int = 0
        self.mismatch: int = 0

    @property
    def match_rate(self) -> float:
        if self.total_colored == 0:
            return 0.0
        return self.match / self.total_colored


def 比对(gcells: list[日考核格子]) -> DiffResult:
    r = DiffResult()
    for g in gcells:
        if g.产出套数 is None or g.目标套数 is None:
            continue
        if g.原始颜色RGB is None:
            continue
        if g.原始颜色RGB not in ("FFFFFF00", "FFFF0000"):
            continue

        r.total_colored += 1
        g.系统判定达标 = 判定(g.产出套数, g.目标套数)

        expected_rgb = "FFFFFF00" if g.系统判定达标 else "FFFF0000"
        if g.原始颜色RGB == expected_rgb:
            r.match += 1
        else:
            r.mismatch += 1
            g.是否差异 = True
            r.diffs.append(
                {
                    "部门": g.部门,
                    "日期": g.日期.isoformat(),
                    "产出": g.产出套数,
                    "目标": g.目标套数,
                    "原始颜色": "黄" if g.原始颜色RGB == "FFFFFF00" else "红",
                    "系统判定": "达标" if g.系统判定达标 else "未达标",
                }
            )
    return r
