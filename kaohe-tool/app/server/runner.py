# -*- coding: utf-8 -*-
"""以子进程调用 build_capacity.py。

为什么还要走子进程：核心引擎会调 Excel COM 做全量重算，跑在子进程里
既能把 COM 的崩溃隔离掉，也能让主服务在 1–3 分钟内继续响应页面请求。

进程边界上只做三件事：
  1. 拼命令行（并校验路径只能落在工作目录内）；
  2. 统一编码（PYTHONIOENCODING=utf-8，避免中文 Windows 下管道走 GBK）；
  3. 解析最后那段 JSON，超时则杀掉进程并给出可读原因。
"""
from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from . import config, modules
from .paths import within


def _cli_base():
    """构造“再次调用自己”的命令前缀（源码运行：python app/main.py --cli）。"""
    return [sys.executable, os.path.join(config.BASE_DIR, "app", "main.py"), "--cli"]


def _safe_name(name):
    """只保留文件名，去掉路径分隔符与 Windows 非法字符。"""
    name = os.path.basename(str(name or "").replace("\\", "/"))
    for ch in '<>:"|?*':
        name = name.replace(ch, "")
    name = "".join(ch for ch in name if ord(ch) >= 32).strip()
    if not name.lower().endswith(config.ALLOWED_EXT):
        return ""
    return name


def validate_files(workdir, files):
    """校验四个输入路径：存在、扩展名合法、且位于工作目录内。

    返回 (cleaned_files, error_message)。error_message 为 None 表示通过。
    """
    cleaned = {}
    for key in ("master", "qlbg", "tuyin", "mes"):
        raw = (files or {}).get(key) or ""
        if not raw:
            continue
        path = os.path.abspath(os.path.expanduser(str(raw)))
        if not os.path.isfile(path):
            return None, "找不到文件：%s" % os.path.basename(path)
        if not path.lower().endswith(config.ALLOWED_EXT):
            return None, "只接受 .xlsx / .xlsm 文件：%s" % os.path.basename(path)
        if not within(workdir, path):
            return None, "源文件必须位于工作目录内：%s" % os.path.basename(path)
        cleaned[key] = path
    if not cleaned.get("master"):
        return None, "缺少底稿（中宇产能表）"
    return cleaned, None


def _master_last_day(master_path):
    """底稿文件名日期 = 考核日；最后写入日 = 文件名日期 - 1。

    这是目录里 中宇产能表YYYYMMDD.xlsx 的既有约定，不依赖读工作簿。
    """
    match = re.search(r"(20\d{6})", os.path.basename(master_path or ""))
    if not match:
        return None
    try:
        day = datetime.datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        return None
    return day - datetime.timedelta(days=1)


def _catchup_days(master_path, today=None):
    """返回从底稿次日到「昨天」的缺列日期（含周末，交给引擎按排班留空）。"""
    last = _master_last_day(master_path)
    if last is None:
        return []
    today = today or datetime.date.today()
    target = today - datetime.timedelta(days=1)
    if target <= last:
        return []
    days = []
    day = last + datetime.timedelta(days=1)
    while day <= target:
        days.append(day)
        day += datetime.timedelta(days=1)
    return days


def _out_name_for_day(day):
    """写 day 这一列，产物名取考核日 = day + 1。"""
    return "中宇产能表%s.xlsx" % (day + datetime.timedelta(days=1)).strftime("%Y%m%d")


def build_command(cfg, files, options):
    """拼出子进程命令行与预期产物路径。"""
    args = _cli_base() + ["--inbox", cfg["workdir"]]
    flag_of = (("master", "--master"), ("qlbg", "--qlbg"), ("tuyin", "--tuyin"), ("mes", "--mes"))
    for key, flag in flag_of:
        if files.get(key):
            args += [flag, files[key]]

    out_name = _safe_name((options or {}).get("out_name")) or ""
    if not out_name and (options or {}).get("day"):
        try:
            day = datetime.datetime.strptime(str(options["day"])[:10], "%Y-%m-%d").date()
            out_name = _out_name_for_day(day)
        except ValueError:
            out_name = ""
    if not out_name:
        from . import sources

        out_name = sources.guess_out_name(files.get("master", "")) or "输出.xlsx"
    out_path = os.path.join(cfg["outdir"], out_name)
    try:
        os.makedirs(cfg["outdir"], exist_ok=True)
    except (IOError, OSError):
        pass
    args += ["--out", out_path]

    if (options or {}).get("force"):
        args.append("--force")
    if not (options or {}).get("recalc", True):
        args.append("--no-recalc")
    if (options or {}).get("schedule") == "single":
        args += ["--schedule", "single"]
    if (options or {}).get("day"):
        args += ["--day", str(options["day"])]
    return args, out_path


def decode_output(raw):
    """子进程输出解码：先 UTF-8，再 GB18030，最后有损替换。"""
    if not raw:
        return ""
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def parse_payload(text):
    """从输出里找第一段可解析的 JSON 对象（引擎会在前后打印日志）。"""
    start = text.find("{")
    decoder = json.JSONDecoder()
    while start != -1:
        try:
            obj, _end = decoder.raw_decode(text[start:])
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
        start = text.find("{", start + 1)
    return None


def _run_once(cfg, files, options, timeout):
    """跑一天：返回 (payload, log_text, out_path, elapsed_seconds)。"""
    args, out_path = build_command(cfg, files, options)

    env = os.environ.copy()
    # 管道默认走系统 ANSI 代码页（中文 Windows 是 GBK），强制 UTF-8 才能稳定解析 JSON
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    started = time.time()
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=config.BASE_DIR,
            env=env,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": "启动生成进程失败：%s" % exc}, "", out_path, time.time() - started

    try:
        raw, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            raw, _ = proc.communicate(timeout=10)
        except Exception:
            raw = b""
        text = decode_output(raw)
        return {
            "ok": False,
            "error": "生成超时（超过 %d 分钟），已终止。请检查 Excel 是否卡在弹窗，或稍后重试。" % (timeout // 60),
            "raw": text[-2000:],
        }, text, out_path, time.time() - started

    elapsed = time.time() - started
    text = decode_output(raw)
    payload = parse_payload(text)

    if payload is None:
        payload = {
            "ok": False,
            "error": "生成脚本未返回可解析结果（退出码 %s）" % proc.returncode,
            "raw": text[-2000:],
        }
    if not payload.get("ok") and not payload.get("error"):
        payload["error"] = "生成失败"

    payload["_exitCode"] = proc.returncode
    payload["_outExists"] = bool(out_path and os.path.isfile(out_path))
    return payload, text, out_path, elapsed


def _run_catchup(cfg, files, options, days, timeout, started):
    """从底稿次日逐日补写到昨天；每次用上一天的产物作底稿。"""
    current = dict(files)
    logs = []
    written = []
    payload = None
    out_path = ""
    for day in days:
        remain = timeout - (time.time() - started)
        if remain <= 30:
            return {"ok": False,
                    "error": "追平超时：已补 %s，剩余日期请再点一次" % ("、".join(written) or "0 天")}, \
                   "".join(logs), time.time() - started
        opts = dict(options)
        opts["day"] = day.strftime("%Y-%m-%d")
        opts["out_name"] = _out_name_for_day(day)
        opts["force"] = True
        payload, text, out_path, _elapsed = _run_once(cfg, current, opts, remain)
        logs.append("=== 追平 %s -> %s ===\n%s" % (day.strftime("%Y-%m-%d"),
                                                  os.path.basename(out_path), text))
        if not payload.get("ok"):
            payload["error"] = "追平 %s 失败：%s" % (day.strftime("%Y-%m-%d"),
                                                    payload.get("error") or "生成失败")
            return payload, "".join(logs), time.time() - started
        current = dict(current)
        current["master"] = payload.get("输出") or out_path
        written.append(day.strftime("%Y-%m-%d"))

    if payload is None:
        return {"ok": False, "error": "没有需要追平的日期"}, "", time.time() - started

    payload["追平"] = {"日期": written, "最终产物": out_path}
    payload.setdefault("警告", []).append(
        "已追平断档：%s（共 %d 天）" % ("、".join(written), len(written)))
    return payload, "".join(logs), time.time() - started


def run(cfg, files, options, timeout=None):
    """执行一次生成（可自动追平到昨天）。

    返回 (payload, log_text, elapsed_seconds)。payload 一定是字典且带 ok 字段；
    启动失败、超时、输出不可解析都会转成 {"ok": False, "error": ...}。
    """
    timeout = timeout or config.RUN_TIMEOUT
    cleaned, error = validate_files(cfg["workdir"], files)
    if error:
        return {"ok": False, "error": error}, "", 0.0

    options = dict(options or {})
    started = time.time()
    if options.get("catchup"):
        days = _catchup_days(cleaned.get("master"))
        if days:
            return _run_catchup(cfg, cleaned, options, days, timeout, started)

    payload, text, _out_path, _elapsed = _run_once(cfg, cleaned, options, timeout)
    return payload, text, time.time() - started


# ------------------------------------------------------------------ 2.0 模块引擎


def validate_slot_files(workdir, files, slot_specs):
    """按模块槽位校验输入文件。返回 (cleaned, error)。"""
    files = files or {}
    cleaned = {}
    for slot in slot_specs:
        raw = (files.get(slot["key"]) or "").strip()
        if not raw:
            if slot.get("required", True):
                return None, "缺少%s" % slot["label"]
            continue
        path = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isfile(path):
            return None, "找不到文件：%s" % os.path.basename(path)
        if not path.lower().endswith(config.ALLOWED_EXT):
            return None, "只接受 .xlsx / .xlsm 文件：%s" % os.path.basename(path)
        if not within(workdir, path):
            return None, "源文件必须位于工作目录内：%s" % os.path.basename(path)
        cleaned[slot["key"]] = path
    return cleaned, None


def _engine_command(cfg, spec, cleaned, options, out_dir, result_path, preview):
    main = os.path.join(config.MODULE_ROOT, spec["engine"], "main.py")
    args = [sys.executable, main,
            "--inbox", cfg["workdir"],
            "--outdir", out_dir,
            "--result-json", result_path]
    for key in sorted(cleaned):
        args += ["--file", "%s=%s" % (key, cleaned[key])]
    for key in sorted(options or {}):
        args += ["--opt", "%s=%s" % (key, json.dumps(options[key], ensure_ascii=False))]
    if preview:
        args.append("--dry-run")
    return args


def _resolve_outputs(payload, out_dir):
    kept, warnings = [], list(payload.get("warnings") or [])
    for item in payload.get("outputs") or []:
        raw = item.get("path") or ""
        name = item.get("name") or os.path.basename(raw)
        if not raw or not os.path.isfile(raw):
            warnings.append({"level": "warn", "text": "产物不存在，已忽略：%s" % name})
            continue
        path = os.path.abspath(raw)
        if not within(out_dir, path):
            warnings.append({"level": "warn", "text": "产物越界，已忽略：%s" % name})
            continue
        kept.append({"name": os.path.basename(path), "path": path,
                     "size": os.path.getsize(path)})
    payload["outputs"] = kept
    payload["warnings"] = warnings
    return payload


def run_module(cfg, spec, files, options, preview=False, timeout=None):
    """执行一个模块引擎。返回 (payload, log_text, elapsed)。"""
    timeout = timeout or config.RUN_TIMEOUT
    cleaned, error = validate_slot_files(cfg["workdir"], files, spec["slots"])
    if error:
        return {"ok": False, "error": error}, "", 0.0

    main = os.path.join(config.MODULE_ROOT, spec["engine"], "main.py")
    if not os.path.isfile(main):
        return {"ok": False, "error": "该模块引擎尚未安装（缺少 %s/main.py）"
                % spec["engine"]}, "", 0.0

    out_dir = modules.output_dir(cfg, spec)
    try:
        os.makedirs(out_dir, exist_ok=True)
    except (IOError, OSError) as exc:
        return {"ok": False, "error": "输出目录不可写：%s" % exc}, "", 0.0

    fd, result_path = tempfile.mkstemp(prefix="hlh-result-", suffix=".json")
    os.close(fd)

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # 引擎把可变状态放到 data/state；测试与自定义输出目录也走这里
    env["HLH_STATE_DIR"] = config.STATE_DIR

    started = time.time()
    try:
        args = _engine_command(cfg, spec, cleaned, options, out_dir, result_path, preview)
        try:
            proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                cwd=config.BASE_DIR, env=env,
                creationflags=0x08000000 if os.name == "nt" else 0,
            )
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": "启动引擎失败：%s" % exc}, "", time.time() - started

        try:
            raw, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                raw, _ = proc.communicate(timeout=10)
            except Exception:
                raw = b""
            text = decode_output(raw)
            return {
                "ok": False,
                "error": "运行超时（超过 %d 分钟），已终止。" % (timeout // 60),
                "raw": text[-2000:],
            }, text, time.time() - started

        elapsed = time.time() - started
        text = decode_output(raw)
        payload = None
        try:
            with open(result_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (IOError, OSError, ValueError):
            payload = None

        if payload is None:
            return {
                "ok": False,
                "error": "引擎没有返回可解析的结果文件（退出码 %s）" % proc.returncode,
                "raw": text[-2000:],
            }, text, elapsed

        payload = _resolve_outputs(dict(payload), out_dir)
        payload["_exitCode"] = proc.returncode
        if proc.returncode != 0 and payload.get("ok"):
            payload["ok"] = False
            payload["error"] = payload.get("error") or "引擎退出码 %s" % proc.returncode
        if not payload.get("ok") and not payload.get("error"):
            payload["error"] = "运行失败（退出码 %s）" % proc.returncode
        return payload, text, elapsed
    finally:
        try:
            os.remove(result_path)
        except OSError:
            pass
