# -*- coding: utf-8 -*-
"""网页版启动参数：--host / --port / --no-browser。"""
import unittest

import support  # noqa: F401

import main


class ParseOptionsTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(main.parse_options([]), ("127.0.0.1", 8760, False))

    def test_host_port_no_browser(self):
        self.assertEqual(
            main.parse_options(["--host", "0.0.0.0", "--port", "8082", "--no-browser"]),
            ("0.0.0.0", 8082, True),
        )

    def test_equals_form(self):
        self.assertEqual(
            main.parse_options(["--host=0.0.0.0", "--port=9000"]),
            ("0.0.0.0", 9000, False),
        )

    def test_missing_value(self):
        with self.assertRaises(ValueError):
            main.parse_options(["--port"])

    def test_bad_port(self):
        for value in ("abc", "0", "70000", "-1"):
            with self.assertRaises(ValueError):
                main.parse_options(["--port", value])

    def test_unknown_flag(self):
        with self.assertRaises(ValueError):
            main.parse_options(["--inbox", "x"])


if __name__ == "__main__":
    unittest.main()
