# -*- coding: utf-8 -*-
"""Generate the deterministic IE11 fallback stylesheet.

The normal stylesheets remain the source of truth.  This script resolves their
custom properties, adds the old Microsoft flexbox declarations and scopes the
result under ``html.ie11`` so modern browsers are unaffected.
"""
from __future__ import annotations

import os
import re


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS_DIR = os.path.join(ROOT, "app", "web", "assets", "css")
OUTPUT = os.path.join(CSS_DIR, "ie11.css")


def read(name):
    with open(os.path.join(CSS_DIR, name), "r", encoding="utf-8") as handle:
        return handle.read()


def variables(source):
    return dict(re.findall(r"--([A-Za-z0-9_-]+)\s*:\s*([^;{}]+)\s*;", source))


def resolve_vars(source, values):
    pattern = re.compile(r"var\(\s*--([A-Za-z0-9_-]+)\s*(?:,\s*([^()]+))?\)")

    def replace(match):
        value = values.get(match.group(1))
        if value is not None:
            return value.strip()
        fallback = match.group(2)
        return fallback.strip() if fallback else match.group(0)

    return pattern.sub(replace, source)


def drop_custom_property_declarations(source):
    return re.sub(r"--[A-Za-z0-9_-]+\s*:\s*[^;{}]+;", "", source)


def flex_fallbacks(source):
    source = re.sub(r"display\s*:\s*inline-flex\s*;",
                    "display:-ms-inline-flexbox;display:inline-flex;", source)
    source = re.sub(r"display\s*:\s*flex\s*;",
                    "display:-ms-flexbox;display:flex;", source)
    source = re.sub(r"(?<![-\w])flex\s*:\s*([^;{}]+);",
                    r"-ms-flex:\1;flex:\1;", source)
    source = re.sub(r"(?<![-\w])flex-direction\s*:\s*([^;{}]+);",
                    r"-ms-flex-direction:\1;flex-direction:\1;", source)
    source = re.sub(r"(?<![-\w])flex-wrap\s*:\s*([^;{}]+);",
                    r"-ms-flex-wrap:\1;flex-wrap:\1;", source)
    source = re.sub(r"(?<![\w-])order\s*:\s*([^;{}]+);",
                    r"-ms-flex-order:\1;order:\1;", source)

    align = {"flex-start": "start", "flex-end": "end", "center": "center",
             "baseline": "baseline", "stretch": "stretch"}
    pack = {"flex-start": "start", "flex-end": "end", "center": "center",
            "space-between": "justify", "space-around": "distribute"}

    def old_align(match):
        value = match.group(1).strip()
        return "-ms-flex-align:%s;align-items:%s;" % (align.get(value, value), value)

    def old_pack(match):
        value = match.group(1).strip()
        return "-ms-flex-pack:%s;justify-content:%s;" % (pack.get(value, value), value)

    source = re.sub(r"align-items\s*:\s*([^;{}]+);", old_align, source)
    source = re.sub(r"justify-content\s*:\s*([^;{}]+);", old_pack, source)
    return source


def matching_brace(source, opening):
    depth = 0
    quote = None
    comment = False
    index = opening
    while index < len(source):
        char = source[index]
        nxt = source[index + 1] if index + 1 < len(source) else ""
        if comment:
            if char == "*" and nxt == "/":
                comment = False
                index += 1
        elif quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = None
        elif char == "/" and nxt == "*":
            comment = True
            index += 1
        elif char in ("'", '"'):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise ValueError("unbalanced CSS block")


def prefix_selector(selector):
    selector = selector.strip()
    if not selector:
        return selector
    if selector == ":root" or selector == "html":
        return "html.ie11"
    if selector.startswith("html "):
        return "html.ie11" + selector[4:]
    if selector.startswith("html.") or selector.startswith("html:"):
        return "html.ie11" + selector[4:]
    return ".ie11 " + selector


def scope_css(source):
    output = []
    position = 0
    while position < len(source):
        opening = source.find("{", position)
        if opening < 0:
            output.append(source[position:])
            break
        prelude = source[position:opening]
        closing = matching_brace(source, opening)
        body = source[opening + 1:closing]
        stripped = prelude.strip()
        leading = prelude[:len(prelude) - len(prelude.lstrip())]
        comments = ""
        selector_text = stripped
        while selector_text.startswith("/*"):
            end = selector_text.find("*/")
            if end < 0:
                break
            comments += selector_text[:end + 2] + "\n"
            selector_text = selector_text[end + 2:].lstrip()

        if selector_text.startswith("@media") or selector_text.startswith("@supports"):
            output.append(leading + comments + selector_text + "{" + scope_css(body) + "}")
        elif (selector_text.startswith("@keyframes") or
              selector_text.startswith("@-webkit-keyframes") or
              selector_text.startswith("@font-face")):
            output.append(leading + comments + selector_text + "{" + body + "}")
        elif selector_text.startswith("@"):
            output.append(leading + comments + selector_text + "{" + body + "}")
        else:
            selectors = ",".join(prefix_selector(item) for item in selector_text.split(","))
            output.append(leading + comments + selectors + "{" + body + "}")
        position = closing + 1
    return "".join(output)


LAYOUT_FALLBACKS = r"""
/* IE11 has no flex/grid gap.  These margins cover the live platform shell. */
.ie11 .logo > * + *, .ie11 .menu-item > * + *, .ie11 .sidebar-user > * + *,
.ie11 .topbar-left > * + *, .ie11 .topbar-right > * + *, .ie11 .crumb > * + *,
.ie11 .page-hd > * + *, .ie11 .card-hd > * + *, .ie11 .field-row > * + *,
.ie11 .check-row > * + *, .ie11 .check > * + *, .ie11 .seg-row > * + *,
.ie11 .run-row > * + *, .ie11 .result-hd > * + *, .ie11 .result-actions > * + *,
.ie11 .btn-row > * + *, .ie11 .tag > * + * { margin-left:10px; }
.ie11 .check-row > *, .ie11 .btn-row > *, .ie11 .result-actions > * { margin-bottom:8px; }

/* Replace the four grids used by the current shell with wrapping flex layouts. */
.ie11 .stats-grid, .ie11 .info-grid, .ie11 .sync-grid, .ie11 .source-row {
  display:-ms-flexbox; display:flex; -ms-flex-wrap:wrap; flex-wrap:wrap;
}
.ie11 .stats-grid > .stat { width:calc(25% - 12px); margin:0 12px 12px 0; }
.ie11 .info-grid > .ig-item { width:calc(50% - 14px); margin:0 14px 10px 0; }
.ie11 .sync-grid > .ig-item { width:calc(25% - 14px); }
.ie11 .source-row > .src-no { width:34px; }
.ie11 .source-row > .src-id { width:190px; }
.ie11 .source-row > .src-pick { -ms-flex:1 1 260px; flex:1 1 260px; }
.ie11 .source-row > .src-state { width:92px; }
.ie11 .source-row > .src-act { width:64px; }
.ie11 .source-row > * + * { margin-left:12px; }

/* Per-module variables become explicit colors in IE11. */
.ie11 .page .page-hd .page-title .ql-ico { background:#EEF1F5; color:#4B5563; }
.ie11 .page[data-module="daily"] .page-hd .page-title .ql-ico { background:#EAF1FD; color:#2E5BC4; }
.ie11 .page[data-module="month-plan"] .page-hd .page-title .ql-ico { background:#E4F1EF; color:#23615E; }
.ie11 .page[data-module="shortage"] .page-hd .page-title .ql-ico { background:#ECEBF7; color:#4F4E96; }
.ie11 .page[data-module="reply"] .page-hd .page-title .ql-ico { background:#F6EBF1; color:#7A3D5C; }

/* Unsupported newer properties with harmless explicit equivalents. */
.ie11 #login-mask, .ie11 .modal-mask, .ie11 .sidebar-backdrop {
  top:0; right:0; bottom:0; left:0;
}
.ie11 .btn:focus, .ie11 a:focus, .ie11 button:focus,
.ie11 input:focus, .ie11 select:focus, .ie11 textarea:focus {
  outline:2px solid #3B6FE0; outline-offset:2px;
}

@media (max-width:960px) {
  .ie11 .sync-grid > .ig-item { width:calc(50% - 14px); }
}
@media (max-width:760px) {
  .ie11 .source-row { display:block; }
  .ie11 .source-row > .src-no, .ie11 .source-row > .src-id,
  .ie11 .source-row > .src-pick, .ie11 .source-row > .src-state,
  .ie11 .source-row > .src-act { width:auto; margin-left:0; }
  .ie11 .stats-grid > .stat { width:calc(50% - 12px); }
  .ie11 .page-hd > * + *, .ie11 .field-row > * + *, .ie11 .result-hd > * + * {
    margin-left:0; margin-top:8px;
  }
}
@media (max-width:420px) {
  .ie11 .stats-grid > .stat, .ie11 .info-grid > .ig-item,
  .ie11 .sync-grid > .ig-item { width:100%; margin-right:0; }
}
"""


def main():
    base = read("base.css")
    redesign = read("redesign.css")
    app = read("app.css")
    root_vars = variables(base)
    redesign_vars = dict(root_vars)
    redesign_vars.update(variables(redesign))

    sections = []
    for label, source, values in (
            ("base.css", base, root_vars),
            ("redesign.css", redesign, redesign_vars),
            ("app.css", app, redesign_vars)):
        transformed = resolve_vars(source, values)
        # Module accent variables are selector-dependent; explicit fallbacks below
        # replace their two uses, so unresolved var() declarations can be dropped.
        transformed = re.sub(r"[^;{}]+:\s*var\(\s*--[A-Za-z0-9_-]+\s*\)\s*;", "", transformed)
        transformed = drop_custom_property_declarations(transformed)
        transformed = flex_fallbacks(transformed)
        sections.append("/* Generated from %s. */\n%s" % (label, scope_css(transformed)))

    result = """/* AUTO-GENERATED by scripts/generate_ie11_css.py.  Do not edit. */
/* Applied only when core.js adds html.ie11. */
%s

%s
""" % ("\n\n".join(sections), LAYOUT_FALLBACKS.strip())
    # 保持生成物可直接提交：清除变量声明移除后留下的行尾空格。
    result = "\n".join(line.rstrip() for line in result.splitlines()) + "\n"
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(result)
    print(os.path.relpath(OUTPUT, ROOT).replace(os.sep, "/"))


if __name__ == "__main__":
    main()
