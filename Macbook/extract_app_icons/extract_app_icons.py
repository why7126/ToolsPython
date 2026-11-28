#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_app_icons.py

批量提取 macOS 应用程序图标，为每个应用生成两个文件：
    <英文名>.icns  —— 原始图标文件
    <英文名>.png   —— 由对应 icns 导出的 png 文件

用法示例：
    # 处理 /Applications 下所有应用，导出到默认目录
    python3 extract_app_icons.py

    # 只处理指定的几个应用（可用中文名或英文名，模糊匹配）
    python3 extract_app_icons.py --apps 微信 "Google Chrome" 访达

    # 指定输出目录
    python3 extract_app_icons.py --output ~/Desktop/icons

参数说明：
    --apps, -a    应用程序列表。不传则处理搜索目录下的所有应用；
                  可传一个或多个应用名，支持中文名或英文名。
    --output, -o  图标存储目录，默认为
                  ~/WorkSpaces/icons/soft
    --search-dir  搜索应用程序的目录，可传多个，默认为
                  /Applications 和 ~/Applications

注意：
    - 本脚本依赖 macOS 自带的 sips 命令做 icns -> png 转换，
      因此只能在 macOS 上运行。
    - 输出以覆盖方式写入（同名文件会被直接覆盖）。
"""

import argparse
import plistlib
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_OUTPUT_DIR = "~/WorkSpaces/icons/soft"
DEFAULT_SEARCH_DIRS = ["/Applications", str(Path.home() / "Applications")]

# 中文本地化目录候选（按优先级尝试）
ZH_LPROJ_CANDIDATES = ["zh_CN.lproj", "zh-Hans.lproj", "zh_Hans.lproj", "zh-CN.lproj"]


def sanitize_filename(name: str) -> str:
    """把名称转换成安全的文件名（去掉路径分隔符等非法字符）。"""
    name = name.strip()
    name = re.sub(r'[\/:*?"<>|]', "-", name)
    name = re.sub(r"\s+", " ", name)
    return name or "UnnamedApp"


def is_mostly_ascii(text: str) -> bool:
    if not text:
        return False
    non_ascii = sum(1 for ch in text if ord(ch) > 127)
    return non_ascii == 0


def read_plist(path: Path):
    """安全读取 plist 文件（支持 xml / binary 格式），失败返回 None。"""
    try:
        with open(path, "rb") as f:
            return plistlib.load(f)
    except Exception:
        return None


def read_old_style_strings(path: Path):
    """
    解析老式 .strings 文件（ASCII plist 格式："Key" = "Value";）。
    用于部分未编译成 plist 的本地化文件的兜底解析。
    """
    result = {}
    try:
        raw = path.read_bytes()
        for enc in ("utf-16", "utf-8"):
            try:
                text = raw.decode(enc)
                break
            except Exception:
                text = None
        if text is None:
            return result
        for m in re.finditer(r'"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', text):
            key, value = m.group(1), m.group(2)
            result[key] = value
    except Exception:
        pass
    return result


def find_app_bundles(search_dirs):
    """递归搜索给定目录下的所有 .app 包（进入 .app 内部后不再继续递归）。"""
    apps = []
    seen = set()
    for base in search_dirs:
        base_path = Path(base)
        if not base_path.exists():
            continue
        stack = [base_path]
        while stack:
            current = stack.pop()
            try:
                entries = list(current.iterdir())
            except (PermissionError, OSError):
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                if entry.suffix == ".app":
                    real = entry.resolve()
                    if real not in seen:
                        seen.add(real)
                        apps.append(entry)
                else:
                    stack.append(entry)
    return apps


def get_zh_display_name(app_path: Path):
    """尝试从本地化资源中获取中文显示名称。"""
    resources = app_path / "Contents" / "Resources"
    if not resources.exists():
        return None
    for lproj in ZH_LPROJ_CANDIDATES:
        strings_path = resources / lproj / "InfoPlist.strings"
        if not strings_path.exists():
            continue
        data = read_plist(strings_path)
        if not data:
            data = read_old_style_strings(strings_path)
        if data:
            name = data.get("CFBundleDisplayName") or data.get("CFBundleName")
            if name:
                return name
    return None


def get_app_info(app_path: Path):
    """
    返回一个 dict：
        {
            "path": Path,
            "folder_stem": 文件夹名(去掉 .app),
            "english_name": 用于命名文件的英文名,
            "cn_name": 中文名（可能为 None）,
            "icon_path": 图标文件的绝对路径（可能为 None）,
        }
    """
    info_plist_path = app_path / "Contents" / "Info.plist"
    plist = read_plist(info_plist_path) or {}

    folder_stem = app_path.stem
    bundle_name = plist.get("CFBundleName")
    bundle_display_name = plist.get("CFBundleDisplayName")
    bundle_executable = plist.get("CFBundleExecutable")

    # 优先使用文件夹名作为英文名（大多数应用文件夹名就是英文名）
    candidates_for_english = [folder_stem, bundle_display_name, bundle_name, bundle_executable]
    english_name = None
    for c in candidates_for_english:
        if c and is_mostly_ascii(c):
            english_name = c
            break
    if not english_name:
        # 实在没有纯英文候选，退而求其次用文件夹名
        english_name = folder_stem

    cn_name = get_zh_display_name(app_path)
    if not cn_name and bundle_display_name and not is_mostly_ascii(bundle_display_name):
        cn_name = bundle_display_name
    if not cn_name and bundle_name and not is_mostly_ascii(bundle_name):
        cn_name = bundle_name

    # 寻找图标文件
    icon_path = None
    icon_file = plist.get("CFBundleIconFile")
    resources = app_path / "Contents" / "Resources"
    if icon_file:
        icon_file_name = icon_file if icon_file.endswith(".icns") else icon_file + ".icns"
        candidate = resources / icon_file_name
        if candidate.exists():
            icon_path = candidate

    if icon_path is None and resources.exists():
        # 兜底：CFBundleIconFile 缺失/无效时，尝试在 Resources 下找 icns 文件
        icns_files = sorted(resources.glob("*.icns"))
        if icns_files:
            # 优先选名字里包含 "AppIcon" 的
            preferred = [p for p in icns_files if "appicon" in p.stem.lower()]
            icon_path = preferred[0] if preferred else icns_files[0]

    return {
        "path": app_path,
        "folder_stem": folder_stem,
        "english_name": english_name,
        "cn_name": cn_name,
        "bundle_display_name": bundle_display_name,
        "bundle_name": bundle_name,
        "icon_path": icon_path,
    }


def build_match_candidates(info):
    names = set()
    for key in ("folder_stem", "english_name", "cn_name", "bundle_display_name", "bundle_name"):
        v = info.get(key)
        if v:
            names.add(v.strip().lower())
    return names


def select_apps(all_infos, queries):
    """
    根据用户传入的应用名（中/英文均可）匹配应用。
    先做精确匹配，若某个 query 没有精确匹配，再做包含匹配。
    """
    matched = {}
    unmatched_queries = []

    for q in queries:
        ql = q.strip().lower()
        exact_hits = [info for info in all_infos if ql in build_match_candidates(info)]
        if exact_hits:
            for info in exact_hits:
                matched[info["path"]] = info
            continue

        fuzzy_hits = [
            info for info in all_infos
            if any(ql in cand or cand in ql for cand in build_match_candidates(info))
        ]
        if fuzzy_hits:
            for info in fuzzy_hits:
                matched[info["path"]] = info
        else:
            unmatched_queries.append(q)

    return list(matched.values()), unmatched_queries


def convert_icns_to_png(icns_path: Path, png_path: Path):
    """使用 macOS 自带的 sips 命令，把 icns 转成 png（覆盖写入）。"""
    result = subprocess.run(
        ["sips", "-s", "format", "png", str(icns_path), "--out", str(png_path)],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0, result.stderr.strip()


def process_app(info, output_dir: Path):
    """处理单个应用：复制 icns + 转换 png，返回 (success: bool, message: str)。"""
    icon_path = info["icon_path"]
    display_name = info["english_name"]
    safe_name = sanitize_filename(display_name)

    if icon_path is None:
        return False, f"[跳过] {display_name}: 未找到 icns 图标文件"

    icns_target = output_dir / f"{safe_name}.icns"
    png_target = output_dir / f"{safe_name}.png"

    try:
        icns_target.write_bytes(icon_path.read_bytes())
    except Exception as e:
        return False, f"[失败] {display_name}: 复制 icns 失败 - {e}"

    ok, err = convert_icns_to_png(icns_target, png_target)
    if not ok:
        return False, f"[失败] {display_name}: icns 转 png 失败 - {err}"

    return True, f"[完成] {display_name} -> {icns_target.name}, {png_target.name}"


def main():
    if sys.platform != "darwin":
        print("错误：本脚本依赖 macOS 的 sips 命令，只能在 macOS 上运行。", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(
        description="批量提取 macOS 应用图标（icns + png），按英文名统一命名存储。"
    )
    parser.add_argument(
        "--apps", "-a",
        nargs="*",
        default=None,
        help="应用程序列表（中文名或英文名均可，支持模糊匹配）。不传则处理搜索目录下所有应用。",
    )
    parser.add_argument(
        "--output", "-o",
        default=DEFAULT_OUTPUT_DIR,
        help=f"图标存储目录，默认为 {DEFAULT_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--search-dir",
        nargs="*",
        default=DEFAULT_SEARCH_DIRS,
        help=f"搜索应用程序的目录，默认为 {DEFAULT_SEARCH_DIRS}",
    )
    args = parser.parse_args()

    output_dir = Path(args.output).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"正在扫描应用程序目录: {args.search_dir}")
    app_paths = find_app_bundles(args.search_dir)
    print(f"共发现 {len(app_paths)} 个应用。")

    print("正在读取应用信息...")
    all_infos = [get_app_info(p) for p in app_paths]

    if args.apps:
        selected, unmatched = select_apps(all_infos, args.apps)
        if unmatched:
            print(f"警告：以下应用未找到匹配项: {unmatched}")
        if not selected:
            print("没有匹配到任何应用，退出。")
            sys.exit(1)
    else:
        selected = all_infos

    print(f"待处理应用数量: {len(selected)}")
    print(f"输出目录: {output_dir}\n")

    success_count = 0
    fail_count = 0
    for info in sorted(selected, key=lambda i: i["english_name"].lower()):
        ok, msg = process_app(info, output_dir)
        print(msg)
        if ok:
            success_count += 1
        else:
            fail_count += 1

    print(f"\n处理完成：成功 {success_count} 个，失败/跳过 {fail_count} 个。")
    print(f"图标已保存至: {output_dir}")


if __name__ == "__main__":
    main()
