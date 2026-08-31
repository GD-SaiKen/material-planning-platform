def 判定(产出: int | None, 目标: int | None) -> bool | None:
    if 产出 is None or 目标 is None or 目标 == 0:
        return None
    return 产出 >= 目标
