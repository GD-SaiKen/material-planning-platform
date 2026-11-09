# -*- coding: utf-8 -*-
"""引擎入口共用：解析平台传入的 --file / --opt / --result-json。"""
import json


def parse(argv):
    out = {"inbox": "", "outdir": "", "result_json": "", "files": {},
           "options": {}, "dry_run": False, "rest": []}
    i = 0
    while i < len(argv):
        item = argv[i]
        if item in ("--inbox", "--outdir", "--result-json"):
            key = {"--inbox": "inbox", "--outdir": "outdir",
                   "--result-json": "result_json"}[item]
            out[key] = argv[i + 1]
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
            out["dry_run"] = True
            i += 1
        else:
            out["rest"].append(item)
            i += 1
    return out
