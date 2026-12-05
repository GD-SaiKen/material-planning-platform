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

    def test_ie11_shell_compatibility_is_wired(self):
        html = self.read("index.html")
        self.assertIn('http-equiv="X-UA-Compatible" content="IE=edge"', html)
        self.assertIn("assets/css/ie11.css", html)
        self.assertIn("xmlns:xlink=", html)
        self.assertIn("xlink:href=", html)
        self.assertTrue(os.path.isfile(os.path.join(WEB, "assets", "css", "ie11.css")))

    def test_ie11_css_has_no_runtime_custom_properties(self):
        css = self.read("assets", "css", "ie11.css")
        self.assertIn("AUTO-GENERATED", css)
        self.assertNotRegex(css, r"var\(\s*--")
        self.assertIn("display:-ms-flexbox", css)
        self.assertIn(".ie11 .source-row", css)

    # ------------------------------------------------------------- 模板

    def test_templates_cover_all_routes(self):
        html = self.read("index.html")
        for key in ("daily", "month-plan", "shortage", "reply",
                    "sources", "runs", "pending"):
            self.assertIn('id="tpl-%s"' % key, html, key)

    def test_retired_no_reply_route_is_removed(self):
        # 2026-11-09 下线：入口、模板、脚本都不再出现；老链接由 router 跳到 reply
        html = self.read("index.html")
        self.assertNotIn('data-nav="no-reply"', html)
        self.assertNotIn('id="tpl-no-reply"', html)
        self.assertNotIn("views/no_reply.js", html)
        self.assertNotIn("每日欠回复", html)
        router = self.read("assets", "js", "router.js")
        self.assertIn("'no-reply': 'reply'", router)

    def test_daily_view_keeps_required_ids(self):
        html = self.read("index.html")
        for node in ("dirInput", "btnScan", "sourceList", "readyLabel", "optForce",
                     "optRecalc", "optCatchup", "schDouble", "schSingle", "btnRun", "runStatus",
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

    def test_ie11_template_and_kanban_fallbacks(self):
        core = self.read("assets", "js", "core.js")
        router = self.read("assets", "js", "router.js")
        kanban = self.read("assets", "js", "views", "kanban.js")
        self.assertIn("document.documentMode", core)
        self.assertIn("function templateClone", router)
        self.assertIn("if (tpl.content)", router)
        self.assertIn("document.createDocumentFragment", router)
        self.assertIn("HLH.browser.isIE11", kanban)
        self.assertIn("IE11 不支持交互式日欠料看板", kanban)
        self.assertIn("return;", kanban)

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

    def test_health_check_has_timeout_backoff_and_refresh(self):
        # 1.3.1 的加固口径：健康检查 10 秒超时 + 退避 + 心跳 + 恢复后重载当前视图
        api = self.read("assets", "js", "api.js")
        self.assertIn("HEALTH_TIMEOUT_MS", api)
        self.assertIn("ontimeout", api)
        boot = self.read("assets", "js", "app.js")
        self.assertIn("HEALTH_PERIOD_MS", boot)
        self.assertIn("HEALTH_BACKOFF_MS", boot)
        self.assertIn("router.refresh", boot)
        router = self.read("assets", "js", "router.js")
        self.assertIn("refresh: refresh", router)

    def test_all_views_registered(self):
        for name, key in (("daily", "daily"), ("sources", "sources"), ("runs", "runs"),
                          ("reply", "reply"),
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

    # ------------------------------------------------------------- 视觉层级（2.0.3）

    def test_each_page_declares_module_identity(self):
        # 四个业务页与两个共享页各带 data-module，识别色只落在页头图标底
        html = self.read("index.html")
        for key in ("daily", "month-plan", "shortage", "reply",
                    "sources", "runs", "pending"):
            self.assertIn('data-module="%s"' % key, html, key)

    def test_one_primary_action_per_page(self):
        # 每页只有一个实心主动作（开始生成）；扫描、下载、打开目录都是辅助/结果动作
        html = self.read("index.html")
        self.assertEqual(html.count("btn-primary"), 1)
        self.assertIn('<button class="btn" id="btnScan"', html)
        self.assertIn('class="btn btn-download" id="btnDownload"', html)

    def test_module_tabs_do_not_compete_with_primary(self):
        page = self.read("assets", "js", "module-page.js")
        self.assertIn("seg-tab", page)
        self.assertIn("is-active", page)
        self.assertNotIn("btn btn-sm' + (i === 0 ? ' btn-primary'", page)

    def test_download_actions_are_outline_and_labelled(self):
        comp = self.read("assets", "js", "components.js")
        self.assertIn("btn-download", comp)
        self.assertIn("result-actions", comp)
        self.assertIn("产物", comp)

    def test_css_has_module_accents_focus_and_result_actions(self):
        css = self.read("assets", "css", "app.css")
        for token in ("--module-accent", "--module-tint", ":focus-visible",
                      "result-actions", "seg-tab", "menu-item.active::before"):
            self.assertIn(token, css, token)
        # 模块识别色不得复用状态色变量（绿/橙/红只表达状态）
        for status in ("--success", "--warning", "--danger"):
            self.assertNotIn("--module-accent: var(%s)" % status, css, status)

    def test_run_button_has_disabled_and_busy_state(self):
        ui = self.read("assets", "js", "ui.js")
        self.assertIn("btn.disabled = running || !readyAll", ui)
        self.assertIn("正在生成", ui)
        page = self.read("assets", "js", "module-page.js")
        self.assertIn("btn.disabled = true", page)
        self.assertIn("正在运行", page)

    def test_run_state_survives_view_unmount(self):
        state = self.read("assets", "js", "run-state.js")
        daily = self.read("assets", "js", "views", "daily.js")
        page = self.read("assets", "js", "module-page.js")
        self.assertIn("var records = {};", state)
        self.assertIn("id: key +", state)
        self.assertIn("records[key] !== task", state)
        self.assertIn("HLH.runState.subscribe('daily'", daily)
        self.assertNotIn("HLH.busy = false;", daily)
        self.assertIn("HLH.modulePage.unmount();", self.read("assets", "js", "views", "reply.js"))
        self.assertIn("HLH.runState.start(key", page)
        self.assertIn("mounted = false;", page)


if __name__ == "__main__":
    unittest.main()
