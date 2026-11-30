# -*- coding: utf-8 -*-
"""部署配置检查：镜像参数、端口映射、挂载与忽略项。"""
import os
import unittest

import support

ROOT = support.ROOT


def read(name):
    with open(os.path.join(ROOT, name), "r", encoding="utf-8") as f:
        return f.read()


class DockerTest(unittest.TestCase):
    def test_dockerfile_binds_all_interfaces(self):
        text = read("Dockerfile")
        self.assertIn("--host\", \"0.0.0.0\"", text.replace("\n", " "))
        self.assertIn("8760", text)
        self.assertIn("HEALTHCHECK", text)
        self.assertIn("debian:latest", text)
        self.assertIn("python3-openpyxl", text)

    def test_compose_port_and_volume(self):
        text = read("compose.yaml")
        self.assertIn("${KAOHE_PORT:-8082}:8760", text)
        self.assertIn("./data:/app/data", text)
        self.assertIn("restart: unless-stopped", text)
        self.assertIn("kaohe-tool:2.1.1", text)

    def test_compose_does_not_hardcode_container_name(self):
        # 目标机现网栈项目名是 kaohe；写死 container_name 会再起一个容器并抢端口。
        for name in ("compose.yaml", "compose.offline.yaml"):
            self.assertNotIn("container_name", read(name), name)

    def test_compose_rotates_logs(self):
        # 访问日志每条请求一行，json-file 必须设上限，否则会无限增长。
        for name in ("compose.yaml", "compose.offline.yaml"):
            text = read(name)
            self.assertIn("logging:", text, name)
            self.assertIn("json-file", text, name)
            self.assertIn('max-size: "50m"', text, name)
            self.assertIn('max-file: "5"', text, name)

    def test_offline_compose_uses_prebuilt_image(self):
        text = read("compose.offline.yaml")
        self.assertNotIn("build:", text)
        self.assertIn("kaohe-tool:2.1.1", text)
        self.assertIn("${KAOHE_PORT:-8082}:8760", text)

    def test_dockerignore_keeps_runtime_data_out(self):
        text = read(".dockerignore")
        for item in ("data", "config.json", "tests", "docs"):
            self.assertRegex(text, r"(?m)^%s\s*$" % item.replace(".", r"\."))

    def test_dockerignore_keeps_engine_template(self):
        # 欠料分析的版式模板是运行必需资产，不能被 *.xlsx 规则挡在镜像外
        text = read(".dockerignore")
        self.assertIn("!app/engines/shortage/vendor/assets/*.xlsx", text)

    def test_requirements_only_openpyxl(self):
        lines = [line.strip() for line in read("requirements.txt").splitlines()]
        deps = [line for line in lines if line and not line.startswith("#")]
        self.assertTrue(any(line.startswith("openpyxl") for line in deps))
        self.assertEqual(len(deps), 1)


if __name__ == "__main__":
    unittest.main()
