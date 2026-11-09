# -*- coding: utf-8 -*-
"""测试用假引擎：只验证契约，不做业务。"""
import json
import os
import sys
import time


def parse(argv):
    out = {"files": {}, "options": {}, "dry": False}
    i = 0
    while i < len(argv):
        item = argv[i]
        if item in ("--inbox", "--outdir", "--result-json"):
            out[item.lstrip("-").replace("-", "_")] = argv[i + 1]
            i += 2
        elif item == "--file":
            key, value = argv[i + 1].split("=", 1)
            out["files"][key] = value
            i += 2
        elif item == "--opt":
            key, value = argv[i + 1].split("=", 1)
            out["options"][key] = json.loads(value)
            i += 2
        elif item == "--dry-run":
            out["dry"] = True
            i += 1
        else:
            i += 1
    return out


def main():
    args = parse(sys.argv[1:])
    scenario = args["options"].get("scenario", "")
    if scenario == "hang":
        time.sleep(60)
        return 0
    if scenario == "fail":
        print("故意失败", file=sys.stderr)
        return 3
    if scenario == "noresult":
        print("我什么都不写", file=sys.stderr)
        return 0

    outdir = args["outdir"]
    os.makedirs(outdir, exist_ok=True)
    payload = {
        "ok": True,
        "engine": "echo",
        "kpis": [{"label": "示例", "value": 1}],
        "tables": [{
            "id": "demo",
            "title": "示例表",
            "columns": [{"key": "name", "label": "名称"},
                        {"key": "qty", "label": "数量", "type": "int"}],
            "rows": [{"name": "A", "qty": 2}],
        }],
        "warnings": [],
        "outputs": [],
        "echo": {"files": args["files"], "options": args["options"],
                 "inbox": args["inbox"]},
    }
    if scenario == "outputs":
        good = os.path.join(outdir, "ok.xlsx")
        with open(good, "wb") as f:
            f.write(b"x")
        evil = os.path.join(outdir, "..", "evil.xlsx")
        with open(evil, "wb") as f:
            f.write(b"x")
        payload["outputs"] = [
            {"name": "ok.xlsx", "path": good},
            {"name": "evil.xlsx", "path": evil},
        ]

    with open(args["result_json"], "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
