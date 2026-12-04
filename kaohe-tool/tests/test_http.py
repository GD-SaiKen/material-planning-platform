# -*- coding: utf-8 -*-
"""HTTP 层：路由、静态资源、路径越界、上传/下载限制。"""
import http.client
import json
import os
import threading
import unittest

import support

from server import api, config, http as http_server


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = support.TempDir()
        root = cls.tmp.__enter__()
        cls.workdir = os.path.join(root, "inbox")
        cls.outdir = os.path.join(root, "output")
        os.makedirs(cls.workdir)
        os.makedirs(cls.outdir)
        support.make_workbook(os.path.join(cls.workdir, "中宇产能表20261105.xlsx"))
        support.make_workbook(os.path.join(cls.workdir, "QLBG按人员RENA - 欠料.xlsx"))
        support.make_workbook(os.path.join(cls.workdir, "齐套涂印V2 - 邮件.xlsx"))
        support.make_workbook(os.path.join(cls.workdir, "MES.xlsx"),
                              ["生产日期", "工作中心", "当班完工"])
        with open(os.path.join(cls.outdir, "out.xlsx"), "wb") as f:
            f.write(b"fake-xlsx-bytes")
        with open(os.path.join(cls.outdir, "产能表.xlsx"), "wb") as f:
            f.write(b"chinese-name-bytes")

        cls.cfg = {"workdir": cls.workdir, "outdir": cls.outdir}
        # daily 运行会写运行记录：重定向到临时目录，别污染仓库 data/runs.jsonl
        cls._old_runs_path = config.RUNS_PATH
        config.RUNS_PATH = os.path.join(cls.outdir, "runs.jsonl")
        cls.server = http_server.create_server("127.0.0.1", 0, cls.cfg)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        config.RUNS_PATH = cls._old_runs_path
        cls.tmp.__exit__(None, None, None)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        data = response.read()
        result = (response.status, dict(response.getheaders()), data)
        conn.close()
        return result

    def get_json(self, path):
        status, _headers, body = self.request("GET", path)
        return status, json.loads(body.decode("utf-8"))

    # ------------------------------------------------------------- 页面

    def test_index(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("四份源表", body.decode("utf-8"))
        self.assertIn("Content-Security-Policy", headers)
        self.assertEqual(headers["X-UA-Compatible"], "IE=edge")

    def test_head_static_uses_get_headers_without_body(self):
        get_status, get_headers, get_body = self.request("GET", "/assets/css/base.css")
        status, headers, body = self.request("HEAD", "/assets/css/base.css")
        self.assertEqual(status, get_status)
        self.assertEqual(headers["Content-Type"], get_headers["Content-Type"])
        self.assertEqual(headers["Content-Length"], str(len(get_body)))
        self.assertEqual(headers["X-UA-Compatible"], "IE=edge")
        self.assertEqual(body, b"")

    def test_kanban_board_allows_inline_and_iframe(self):
        # 看板是自带 xlsx.js + 内联脚本的单文件页：CSP 必须放宽，且允许同源 iframe
        status, headers, body = self.request("GET", "/kanban/board")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("unsafe-inline", headers["Content-Security-Policy"])
        self.assertIn("unsafe-eval", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertGreater(len(body), 1000000)

    def test_assets(self):
        status, headers, body = self.request("GET", "/assets/css/base.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", headers["Content-Type"])
        self.assertIn(b"--primary:#3B6FE0", body)

        status, _headers, _body = self.request("GET", "/assets/js/app.js")
        self.assertEqual(status, 200)

    def test_ui_html_redirects(self):
        status, headers, _body = self.request("GET", "/ui.html")
        self.assertEqual(status, 302)
        self.assertEqual(headers.get("Location"), "/")

    def test_static_traversal_blocked(self):
        # app/server/config.py 真实存在，但不在 web/ 下，必须 404
        for path in ("/assets/../server/config.py", "/%2e%2e/server/config.py",
                     "/assets/../../config.json"):
            status, _headers, _body = self.request("GET", path)
            self.assertEqual(status, 404, path)

    def test_missing_page(self):
        status, headers, _body = self.request("GET", "/nope.html")
        self.assertEqual(status, 404)
        self.assertIn("text/html", headers["Content-Type"])

    # ------------------------------------------------------------- 接口

    def test_health(self):
        status, data = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], config.VERSION)
        self.assertIn("canRecalcExcel", data)
        self.assertIn("canOpenFolder", data)

    def test_head_api_uses_get_headers_without_body(self):
        get_status, get_headers, get_body = self.request("GET", "/api/health")
        status, headers, body = self.request("HEAD", "/api/health")
        self.assertEqual(status, get_status)
        self.assertEqual(headers["Content-Type"], get_headers["Content-Type"])
        self.assertEqual(headers["Content-Length"], str(len(get_body)))
        self.assertEqual(headers["X-UA-Compatible"], "IE=edge")
        self.assertEqual(body, b"")

    def test_health_is_access_logged_with_client_ip(self):
        # 1.3.1 口径：每条请求 INFO，带客户端 IP；查询串不落日志（可能带业务文件名）。
        with self.assertLogs("hlh.http", level="INFO") as captured:
            self.request("GET", "/api/health?probe=%E6%B5%8B%E8%AF%95.xlsx")
        line = "\n".join(captured.output)
        self.assertIn("127.0.0.1", line)
        self.assertIn("/api/health", line)
        self.assertIn("200", line)
        self.assertNotIn("probe=", line)
        self.assertNotIn(".xlsx", line)

    def test_state(self):
        status, data = self.get_json("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(data["readyCount"], 4)
        self.assertEqual(data["outputName"], "中宇产能表20261106.xlsx")

    def test_unknown_api(self):
        status, data = self.get_json("/api/nope")
        self.assertEqual(status, 404)
        self.assertFalse(data["ok"])

    def test_upload_and_scan(self):
        body = b"PK-fake"
        status, data = self.get_json_post(
            "/api/upload?name=%E6%B5%8B%E8%AF%95.xlsx", body)
        self.assertEqual(status, 200, data)
        self.assertTrue(os.path.isfile(os.path.join(self.workdir, "测试.xlsx")))

    def test_upload_rejects_non_excel(self):
        status, data = self.get_json_post("/api/upload?name=evil.exe", b"MZ")
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])

    def get_json_post(self, path, body, content_type="application/octet-stream"):
        status, _headers, raw = self.request(
            "POST", path, body=body,
            headers={"Content-Type": content_type, "Content-Length": str(len(body))})
        return status, json.loads(raw.decode("utf-8"))

    def test_download_allowed(self):
        status, headers, body = self.request("GET", "/api/download?name=out.xlsx")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"fake-xlsx-bytes")
        disposition = headers["Content-Disposition"]
        self.assertIn("attachment", disposition)
        self.assertIn('filename="out.xlsx"', disposition)
        self.assertIn("filename*=UTF-8''out.xlsx", disposition)

    def test_download_chinese_name_has_ascii_and_utf8_filenames(self):
        status, headers, body = self.request(
            "GET", "/api/download?name=%E4%BA%A7%E8%83%BD%E8%A1%A8.xlsx")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"chinese-name-bytes")
        disposition = headers["Content-Disposition"]
        self.assertIn('filename="download.xlsx"', disposition)
        self.assertIn("filename*=UTF-8''%E4%BA%A7%E8%83%BD%E8%A1%A8.xlsx", disposition)

    def test_head_download_has_length_and_no_body(self):
        status, headers, body = self.request("HEAD", "/api/download?name=out.xlsx")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Length"], str(len(b"fake-xlsx-bytes")))
        self.assertIn('filename="out.xlsx"', headers["Content-Disposition"])
        self.assertEqual(headers["X-UA-Compatible"], "IE=edge")
        self.assertEqual(body, b"")

    def test_download_traversal_blocked(self):
        status, data = self.get_json("/api/download?name=../config.json")
        self.assertEqual(status, 403)
        self.assertFalse(data["ok"])

    def test_download_missing(self):
        status, data = self.get_json("/api/download?name=none.xlsx")
        self.assertEqual(status, 404)

    def test_run_without_master(self):
        status, data = self.get_json_post("/api/run", b"{}", "application/json")
        self.assertEqual(status, 200)
        self.assertFalse(data["ok"])
        self.assertIn("底稿", data["error"])

    def test_run_rejects_outside_workdir(self):
        payload = json.dumps({"files": {"master": "C:\\Windows\\win.ini"}}).encode("utf-8")
        status, data = self.get_json_post("/api/run", payload, "application/json")
        self.assertEqual(status, 200)
        self.assertFalse(data["ok"])

    def test_api_error_shape(self):
        status, data = self.get_json("/api/download")
        self.assertEqual(status, 400)
        self.assertIn("error", data)


class SafeChildTest(unittest.TestCase):
    def test_within(self):
        from server.paths import safe_child, within

        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.assertTrue(within(root, os.path.join(root, "README.md")))
        self.assertFalse(within(root, os.path.join(root, "..", "..", "Windows")))
        self.assertIsNone(safe_child(root, "..", "server.py"))
        self.assertEqual(safe_child(root, "app", "main.py"),
                         os.path.join(root, "app", "main.py"))


if __name__ == "__main__":
    unittest.main()
