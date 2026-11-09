# -*- coding: utf-8 -*-
"""调用 vendor 脚本的共用胶水。

四个原脚本的 main() 形态不一致：
  · analyze_shortage.main(argv)  接受 argv 列表
  · update_qlbg_reply.main() / update_no_reply.main() / run_all.main() 直接读 sys.argv
所以必须区别对待，不能统一叫 main(argv)。
"""
import contextlib
import io
import json
import sys


def call_main(module, argv):
    """调用「读 sys.argv」形态的 main()。返回 (退出码, stdout 文本)。"""
    old = sys.argv
    sys.argv = [getattr(module, "__name__", "engine")] + [str(a) for a in argv]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = module.main()
        if code is None:
            code = 0
    finally:
        sys.argv = old
    return code, buf.getvalue()


def call_main_argv(module, argv):
    """调用「main(argv)」形态（analyze_shortage）。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = module.main(list(argv))
    if code is None:
        code = 0
    return code, buf.getvalue()


def parse_all(text):
    """按出现顺序解析 stdout 里所有 JSON 对象（run_all 会打印多段）。"""
    out = []
    decoder = json.JSONDecoder()
    pos = 0
    while True:
        start = text.find("{", pos)
        if start == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            pos = start + 1
            continue
        if isinstance(obj, dict):
            out.append(obj)
        pos = end
    return out
