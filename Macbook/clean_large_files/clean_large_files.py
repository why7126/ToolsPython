#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理 issues 目录下的大文件（截图、日志、原型图）。

清理规则（相对于 issues 目录的上一级）：
  1. issues/bugs/{archive,plan,review}/BUG-*/screenshots   -> 删除整个目录
  2. issues/bugs/{archive,plan,review}/BUG-*/logs          -> 删除整个目录
  3. issues/requirements/{archive,plan,review}/REQ-*/prototype/*/*.<图片格式> -> 删除图片文件
     默认图片格式：png jpg jpeg gif bmp webp svg tif tiff ico heic avif（不区分大小写）

用法：
  python clean_large_files.py <目录>              # 预览（dry-run，默认不删除）
  python clean_large_files.py <目录> --execute    # 确认后真正删除
  python clean_large_files.py <目录> --execute -y # 不再询问，直接删除
  python clean_large_files.py <目录> --ext png,jpg,psd   # 自定义要删除的文件后缀

<目录> 可以是项目根目录，也可以是包含多个项目的上级目录；
脚本会递归查找所有名为 "issues" 的目录并按上述规则处理。
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

STAGES = ("archive", "plan", "review")
BUG_SUBDIRS = ("screenshots", "logs")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
DEFAULT_IMAGE_EXTS = (
    "png", "jpg", "jpeg", "gif", "bmp", "webp",
    "svg", "tif", "tiff", "ico", "heic", "avif",
)


def parse_exts(value: str):
    """'png, .JPG' -> {'.png', '.jpg'}"""
    return {
        "." + e.strip().lstrip(".").lower()
        for e in value.split(",")
        if e.strip().lstrip(".")
    }


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{n} B"


def dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path, followlinks=False):
        for f in files:
            fp = Path(root) / f
            try:
                if not fp.is_symlink():
                    total += fp.stat().st_size
            except OSError:
                pass
    return total


def find_issues_dirs(root: Path):
    """递归查找所有名为 issues 的目录（不进入 issues 内部继续找）。"""
    for current, dirs, _files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        if Path(current).name == "issues":
            dirs[:] = []  # 不再深入
            yield Path(current)
        elif "issues" in dirs:
            continue


def collect_targets(issues: Path, exts):
    """返回 [(类型, 路径, 大小)]，类型为 'dir' 或 'file'。"""
    targets = []

    # BUG: screenshots / logs 目录
    for stage in STAGES:
        stage_dir = issues / "bugs" / stage
        if not stage_dir.is_dir():
            continue
        for bug in sorted(stage_dir.glob("BUG-*")):
            if not bug.is_dir() or bug.is_symlink():
                continue
            for sub in BUG_SUBDIRS:
                p = bug / sub
                if p.is_dir() and not p.is_symlink():
                    targets.append(("dir", p, dir_size(p)))

    # REQ: prototype/*/*.<图片格式> 文件
    for stage in STAGES:
        stage_dir = issues / "requirements" / stage
        if not stage_dir.is_dir():
            continue
        for req in sorted(stage_dir.glob("REQ-*")):
            if not req.is_dir() or req.is_symlink():
                continue
            proto = req / "prototype"
            if not proto.is_dir():
                continue
            for sub in sorted(proto.iterdir()):
                if not sub.is_dir() or sub.is_symlink():
                    continue
                for f in sorted(sub.iterdir()):
                    if f.is_file() and not f.is_symlink() and f.suffix.lower() in exts:
                        targets.append(("file", f, f.stat().st_size))
    return targets


def main() -> int:
    parser = argparse.ArgumentParser(description="清理 issues 目录下的截图、日志和原型图大文件")
    parser.add_argument("directory", help="要扫描的目录（含子目录）")
    parser.add_argument("--execute", action="store_true", help="真正执行删除（默认仅预览）")
    parser.add_argument("-y", "--yes", action="store_true", help="执行时跳过确认提示")
    parser.add_argument(
        "--ext",
        default=",".join(DEFAULT_IMAGE_EXTS),
        help="原型目录下要删除的文件后缀，逗号分隔（默认：%(default)s）",
    )
    args = parser.parse_args()

    exts = parse_exts(args.ext)
    if not exts:
        print("错误：--ext 不能为空", file=sys.stderr)
        return 1

    root = Path(args.directory).resolve()
    if not root.is_dir():
        print(f"错误：目录不存在：{root}", file=sys.stderr)
        return 1

    issues_dirs = list(find_issues_dirs(root))
    if not issues_dirs:
        print(f"在 {root} 下未找到 issues 目录。")
        return 0

    all_targets = []
    for issues in issues_dirs:
        all_targets.extend(collect_targets(issues, exts))

    if not all_targets:
        print("没有找到需要清理的内容。")
        return 0

    total = sum(size for _, _, size in all_targets)
    mode = "将删除" if args.execute else "[预览] 可删除"
    for kind, path, size in all_targets:
        tag = "目录" if kind == "dir" else "文件"
        print(f"{mode} {tag}: {path}  ({human_size(size)})")
    print(f"\n共 {len(all_targets)} 项，合计 {human_size(total)}")

    if not args.execute:
        print("\n当前为预览模式，未删除任何内容。确认无误后加 --execute 执行。")
        return 0

    if not args.yes:
        answer = input("\n确认删除以上内容？此操作不可恢复 [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("已取消。")
            return 0

    ok, failed, freed = 0, 0, 0
    for kind, path, size in all_targets:
        try:
            if kind == "dir":
                shutil.rmtree(path)
            else:
                path.unlink()
            ok += 1
            freed += size
        except OSError as e:
            failed += 1
            print(f"删除失败: {path}  ({e})", file=sys.stderr)

    print(f"\n完成：成功 {ok} 项，失败 {failed} 项，释放约 {human_size(freed)}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
