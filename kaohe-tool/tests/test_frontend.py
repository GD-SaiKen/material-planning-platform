# -*- coding: utf-8 -*-
"""前端静态检查：white-blue 外壳、CSP 友好、资源齐全、ES5。"""
import os
import re
import unittest

import support

WEB = support.WEB


class FrontendTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(WEB, *parts), "r", encoding="utf-8") as f:
            return f.read()

    # ------------------------------------------------------------- 外壳

    def test_index_uses_white_blue_shell(self):
        html = self.read("index.html")
        self.assertIn('<body class="redesign">', html)
        self.assertIn('class="sidebar"', html)
        self.assertIn('class="topbar"', html)
        self.assertIn('class="card"', html)
        self.assertIn('class="stats-grid"', html)
        self.assertIn('id="lucide-factory"', html)

    def test_index_has_no_inline_handlers(self):
        html = self.read("index.html")
        self.assertNotIn(' style="', html)
        self.assertNotIn(" onclick=", html.lower())
        self.assertNotIn(" onchange=", html.lower())
        self.assertNotIn(" onsubmit=", html.lower())
        self.assertNotIn("javascript:", html.lower())

    def test_index_has_no_external_resources(self):
        html = self.read("index.html")
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("cdn.", html)
        self.assertNotIn('<script src="http', html)

    def test_referenced_assets_exist(self):
        html = self.read("index.html")
        refs = re.findall(r'(?:href|src)="([^"]+)"', html)
        self.assertTrue(refs)
        for ref in refs:
            if ref.startswith("#"):
                continue
            if ref.startswith("assets/"):
                self.assertTrue(os.path.isfile(os.path.join(WEB, ref)), ref)

    def test_stylesheets(self):
        for name in ("base.css", "redesign.css", "app.css"):
            self.assertTrue(os.path.isfile(os.path.join(WEB, "assets", "css", name)), name)
        self.assertFalse(os.path.isfile(os.path.join(WEB, "assets", "css", "components.css")))

    def test_router_and_components_are_registered(self):
        html = self.read("index.html")
        self.assertIn("assets/js/router.js", html)
        self.assertIn("assets/js/components.js", html)
        self.assertIn('id="view"', html)

    # ------------------------------------------------------------- 模板

    def test_templates_cover_all_routes(self):
        html = self.read("index.html")
        for key in ("daily", "month-plan", "shortage", "reply", "no-reply",
                    "sources", "runs", "pending"):
            self.assertIn('id="tpl-%s"' % key, html, key)

    def test_daily_view_keeps_required_ids(self):
        html = self.read("index.html")
        for node in ("dirInput", "btnScan", "sourceList", "readyLabel", "optForce",
                     "optRecalc", "schDouble", "schSingle", "btnRun", "runStatus",
                     "runProgress", "errorBox", "result", "kpiRow", "btnDownload",
                     "btnOpenDir", "btnForce", "detail", "detailBody", "todayTag"):
            self.assertIn('id="%s"' % node, html, node)

    # ------------------------------------------------------------- 脚本

    def test_scripts_are_strict_es5_files(self):
        scripts = []
        for base, _dirs, files in os.walk(os.path.join(WEB, "assets", "js")):
            for name in files:
                if name.endswith(".js"):
                    scripts.append(os.path.join(base, name))
        self.assertGreaterEqual(len(scripts), 4)
        for path in scripts:
            with open(path, "r", encoding="utf-8") as f:
                source = f.read()
            label = os.path.relpath(path, WEB)
            self.assertIn("'use strict'", source, label)
            self.assertNotRegex(source, r"=>", label)
            self.assertNotRegex(source, r"(^|\W)let\s", label)
            self.assertNotRegex(source, r"(^|\W)const\s", label)
            self.assertNotIn("`", source, label)

    def test_daily_controller_moved_to_view(self):
        view = self.read("assets", "js", "views", "daily.js")
        self.assertIn("HLH.views.daily", view)
        self.assertIn("function mount", view)
        boot = self.read("assets", "js", "app.js")
        self.assertIn("HLH.router.start()", boot)
        self.assertNotIn("function scan(", boot)

    def test_module_page_is_wired(self):
        html = self.read("index.html")
        self.assertIn("assets/js/module-page.js", html)
        page = self.read("assets", "js", "module-page.js")
        self.assertIn("HLH.modulePage", page)
        self.assertIn("moduleState", page)
        self.assertIn("moduleRun", page)

    def test_all_views_registered(self):
        for name, key in (("daily", "daily"), ("sources", "sources"), ("runs", "runs"),
                          ("reply", "reply"), ("no_reply", "no-reply"),
                          ("shortage", "shortage"), ("month_plan", "month-plan")):
            source = self.read("assets", "js", "views", name + ".js")
            self.assertIn("views", source, name)
            self.assertIn(key, source, name)

    def test_no_absolute_paths_in_views(self):
        base_dir = os.path.join(WEB, "assets", "js", "views")
        for name in os.listdir(base_dir):
            if not name.endswith(".js"):
                continue
            with open(os.path.join(base_dir, name), encoding="utf-8") as f:
                source = f.read()
            self.assertNotIn("D:\\kaohe", source, name)
            self.assertNotIn("/app/data", source, name)

    # ------------------------------------------------------------- 图标与动效

    def test_icons_go_through_sprite(self):
        html = self.read("index.html")
        core = self.read("assets", "js", "core.js")
        self.assertIn('<symbol id="lucide-', html)
        self.assertIn("function icon(name)", core)
        self.assertNotIn("✦", html)
        self.assertNotIn("◈", html)

    def test_reduced_motion_fallback(self):
        css = self.read("assets", "css", "app.css")
        self.assertIn("prefers-reduced-motion", css)


if __name__ == "__main__":
    unittest.main()
