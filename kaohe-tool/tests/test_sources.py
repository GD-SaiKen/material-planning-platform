# -*- coding: utf-8 -*-
"""源文件识别：命名、排序、MES 内容识别、产物日期推断。"""
import os
import unittest

import support

from server import sources


class SourceScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = support.TempDir()
        self.dir = self.tmp.__enter__()
        support.make_workbook(os.path.join(self.dir, "中宇产能表20261104.xlsx"))
        support.make_workbook(os.path.join(self.dir, "中宇产能表20261105.xlsx"))
        support.make_workbook(os.path.join(self.dir, "QLBG按人员RENA - 欠料.xlsx"))
        support.make_workbook(os.path.join(self.dir, "齐套涂印V2 - 邮件.xlsx"))
        support.make_workbook(
            os.path.join(self.dir, "9f3c1a.xlsx"),
            ["生产日期", "班次", "工作中心", "工单号", "当班完工"],
        )
        # 干扰项：Excel 临时文件、非 xlsx
        open(os.path.join(self.dir, "~$中宇产能表20261105.xlsx"), "w").close()
        open(os.path.join(self.dir, "readme.txt"), "w").close()

    def tearDown(self):
        self.tmp.__exit__(None, None, None)

    def test_picks_latest_master(self):
        data = sources.scan(self.dir)
        self.assertEqual(
            os.path.basename(data["picked"]["master"]),
            "中宇产能表20261105.xlsx",
        )
        self.assertEqual(data["readyCount"], 4)
        self.assertEqual(data["readyTotal"], 4)

    def test_ignores_temp_and_non_workbook(self):
        candidates = sources.list_candidates(self.dir)
        names = [item["name"] for group in candidates.values() for item in group]
        self.assertNotIn("~$中宇产能表20261105.xlsx", names)
        self.assertNotIn("readme.txt", names)

    def test_mes_detected_by_content(self):
        data = sources.scan(self.dir)
        self.assertTrue(sources.is_mes_file(data["picked"]["mes"]))
        self.assertFalse(sources.is_mes_file(data["picked"]["master"]))

    def test_output_name_is_next_day(self):
        self.assertEqual(
            sources.guess_out_name(os.path.join(self.dir, "中宇产能表20261105.xlsx")),
            "中宇产能表20261106.xlsx",
        )
        # 跨月
        self.assertEqual(
            sources.guess_out_name(os.path.join(self.dir, "中宇产能表20261130.xlsx")),
            "中宇产能表20261201.xlsx",
        )

    def test_master_date(self):
        self.assertEqual(
            sources.master_date(os.path.join(self.dir, "中宇产能表20261105.xlsx")),
            "2026-11-05",
        )
        self.assertEqual(sources.master_date("随便.xlsx"), "")

    def test_empty_dir(self):
        empty = os.path.join(self.dir, "empty")
        os.makedirs(empty)
        data = sources.scan(empty)
        self.assertEqual(data["readyCount"], 0)
        self.assertEqual(data["outputName"], "")


if __name__ == "__main__":
    unittest.main()
