# -*- coding: utf-8 -*-
"""white-blue 设计令牌的对比度门禁。

任何“文字色 × 实际底色”都必须 ≥ 4.5:1。
锁的是 base.css / app.css 实际使用的色板，改颜色先过这里。
"""
import unittest


PALETTE = {
    "text": "#1F2733",
    "text2": "#566070",
    "text3": "#5D6B7D",
    "white": "#FFFFFF",
    "bg": "#F7F8FA",
    "primary": "#3B6FE0",
    "primaryDark": "#2E5BC4",
    "primaryLight": "#EAF1FD",
    "successText": "#177046",
    "successLight": "#E7F6EF",
    "warningText": "#8F5A10",
    "warningLight": "#FCF1E3",
    "danger": "#C23B33",
    "dangerLight": "#FCEBEB",
}

TEXT_PAIRS = [
    ("text", "white"),
    ("text", "bg"),
    ("text2", "white"),
    ("text2", "bg"),
    ("text3", "white"),
    ("text3", "bg"),
    ("white", "primary"),
    ("white", "primaryDark"),
    ("primary", "white"),
    ("primaryDark", "primaryLight"),
    ("successText", "successLight"),
    ("warningText", "warningLight"),
    ("danger", "dangerLight"),
    ("danger", "white"),
]


def _luminance(hex_color):
    value = hex_color.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background):
    a = _luminance(foreground)
    b = _luminance(background)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


class ContrastTest(unittest.TestCase):
    def test_all_text_pairs(self):
        failures = []
        for fg, bg in TEXT_PAIRS:
            ratio = contrast(PALETTE[fg], PALETTE[bg])
            if ratio < 4.5:
                failures.append("%s on %s = %.2f:1 (need 4.5)" % (fg, bg, ratio))
        self.assertFalse(failures, "\n".join(failures))

    def test_primary_is_readable_on_white(self):
        """主色既能做白字底，也能直接当链接文字。"""
        self.assertGreaterEqual(contrast(PALETTE["white"], PALETTE["primary"]), 4.5)
        self.assertGreaterEqual(contrast(PALETTE["primary"], PALETTE["white"]), 4.5)

    def test_red_is_reserved_for_danger(self):
        """红色只用于错误/缺口；这里只确认它与浅底、白底都可读。"""
        self.assertGreaterEqual(contrast(PALETTE["danger"], PALETTE["dangerLight"]), 4.5)
        self.assertGreaterEqual(contrast(PALETTE["danger"], PALETTE["white"]), 4.5)


if __name__ == "__main__":
    unittest.main()
