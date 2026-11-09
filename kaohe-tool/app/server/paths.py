# -*- coding: utf-8 -*-
"""路径安全的两个小工具，HTTP 层和子进程层共用。"""
from __future__ import annotations

import os


def real(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def within(root, path):
    """path 是否位于 root 之内（含 root 本身）。用于挡住 ../ 越界读取。"""
    try:
        root_r = real(root)
        path_r = real(path)
        return os.path.commonpath([root_r, path_r]) == root_r
    except (ValueError, OSError):
        return False


def safe_child(root, *parts):
    """拼接 root 下的路径；越界或非法字符返回 None。"""
    if not parts:
        return None
    rel = os.path.join(*[str(p) for p in parts])
    if "\x00" in rel:
        return None
    full = os.path.normpath(os.path.join(root, rel))
    if not within(root, full):
        return None
    return full
