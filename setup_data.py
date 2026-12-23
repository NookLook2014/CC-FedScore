#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把共享原始数据目录链接到本代码包的 data/ 下（不复制 8.7 GB 原始数据）。

用法：
    CDF_DATA=/path/to/data python setup_data.py       # 推荐：环境变量指定源
    python setup_data.py --source /path/to/data      # 或命令行指定
    python setup_data.py --check                     # 只检查，不修改

本包内 data/metrics/ 是**实物副本**（17 MB，8 个 CSV），无需链接；
eved / envirocar / raw / eved_probe 通过目录符号链接共享。
Windows 下若创建符号链接失败（需开发者模式或管理员权限），
可手动把上述四个目录复制到本包 data/ 下，脚本路径解析完全相同。

PORTABILITY FIX 2026-12-23：原默认源硬编码为本机
D:\\github\\counterfactual-driving-fairness\\data，github 发布后不可用。
现改为 CDF_DATA 环境变量优先，默认回落到包内 data/；--check 模式下
源目录缺失只告警、不判失败（多数实验仅需 metrics/ 缓存即可复现）。
"""
import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINK_NAMES = ["eved", "envirocar", "raw", "eved_probe"]


def infer_source():
    """Resolve the shared raw-data root without a hard-coded host path."""
    env = os.environ.get("CDF_DATA")
    if env:
        return Path(env).resolve()
    link = HERE / "data" / "eved"
    if link.is_symlink():
        # Existing local symlinks already encode the correct shared root.
        return Path(os.readlink(str(link))).resolve().parent
    return (HERE / "data").resolve()


def norm(p):
    """Windows 下 resolve() 可能返回 \\\\?\\ 长路径前缀，比较前统一剔除。"""
    s = os.path.normcase(os.path.abspath(str(p)))
    return s.replace("\\\\?\\", "").replace("\\?\\", "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=None, help="共享 data/ 根目录（默认按 CDF_DATA 或现有软链推断）")
    ap.add_argument("--check", action="store_true", help="仅检查链接状态")
    a = ap.parse_args()

    src = Path(a.source).resolve() if a.source else infer_source()
    dst = HERE / "data"
    dst.mkdir(parents=True, exist_ok=True)
    print("package data :", dst)
    print("shared source:", src)
    if not src.is_dir():
        msg = "[WARN] 数据源不存在：%s（可用 CDF_DATA 或 --source 指定）" % src
        print(msg, file=sys.stderr)
        if not a.check:
            print("[ERROR] 复现原始数据前请先提供数据源", file=sys.stderr)
            return 2

    bad = 0
    for name in LINK_NAMES:
        target = src / name
        link = dst / name
        state = "OK"
        if link.is_symlink():
            cur = Path(os.readlink(str(link))).resolve()
            if norm(cur) != norm(target):
                state = "WRONG-TARGET -> %s" % cur
                if not a.check:
                    link.unlink()
                    os.symlink(str(target), str(link), target_is_directory=True)
                    state = "RELINKED"
            else:
                state = "SYMLINK OK"
        elif link.is_dir():
            state = "REAL DIR (copied data, also valid)"
        elif link.exists() or link.is_symlink():
            state = "BROKEN -> %s" % link
            if not a.check:
                link.unlink()
                os.symlink(str(target), str(link), target_is_directory=True)
                state = "RELINKED"
        elif not target.is_dir():
            state = "SOURCE MISSING (skipped)"
        elif a.check:
            state = "NOT LINKED"
        else:
            os.symlink(str(target), str(link), target_is_directory=True)
            state = "CREATED"
        # --check is informational: a missing raw-data source is acceptable
        # because data/metrics/ already contains the caches for most experiments.
        fatal = state.startswith(("WRONG", "BROKEN", "NOT LINKED"))
        if state.startswith("SOURCE MISSING") and not a.check:
            fatal = True
        if fatal:
            bad += 1
        print("  %-12s %s -> %s" % (name, state, target))

    met = dst / "metrics"
    n = len(list(met.glob("*.csv"))) if met.is_dir() else 0
    print("  metrics/     %d 个 CSV 缓存（实物副本）" % n)
    if n != 8:
        print("[WARN] 期望 8 个指标缓存 CSV，实得 %d" % n, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
