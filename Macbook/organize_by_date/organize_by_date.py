#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按文件创建日期（YYMMDD）整理目录下的文件。

- 只处理指定目录下的文件，不处理子目录
- 为每个日期创建形如 240315 的文件夹，并将文件移入其中
- 同名文件冲突时自动重命名（file_1.txt、file_2.txt ...）
- 支持 --dry-run 预览，不实际移动

用法示例：
    python organize_by_date.py /path/to/dir
    python organize_by_date.py /path/to/dir --dry-run
    python organize_by_date.py . --copy --include-hidden
"""

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path


def get_creation_time(path: Path) -> float:
    """获取文件创建时间；不支持创建时间的系统回退为修改时间。"""
    st = path.stat()
    # macOS / BSD / Windows(py3.12+) / 部分 Linux
    birth = getattr(st, "st_birthtime", None)
    if birth:
        return birth
    # Windows 旧版本 Python 中 st_ctime 即创建时间
    if sys.platform.startswith("win"):
        return st.st_ctime
    # Linux 上 st_ctime 是元数据变更时间，不是创建时间，使用修改时间更可靠
    return st.st_mtime


def unique_target(target: Path) -> Path:
    """目标已存在时，生成不冲突的新文件名。"""
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    i = 1
    while True:
        candidate = target.with_name(f"{stem}_{i}{suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def organize(directory: Path, dry_run: bool, copy: bool, include_hidden: bool) -> None:
    script_path = Path(__file__).resolve()
    moved = skipped = failed = 0

    for item in sorted(directory.iterdir()):
        # 不处理子目录
        if not item.is_file():
            continue
        # 跳过脚本自身
        if item.resolve() == script_path:
            continue
        # 默认跳过隐藏文件
        if not include_hidden and item.name.startswith("."):
            skipped += 1
            continue

        try:
            date_str = datetime.fromtimestamp(get_creation_time(item)).strftime("%y%m%d")
            dest_dir = directory / date_str
            dest = unique_target(dest_dir / item.name)

            action = "复制" if copy else "移动"
            print(f"[{'预览' if dry_run else action}] {item.name} -> {date_str}/{dest.name}")

            if not dry_run:
                dest_dir.mkdir(exist_ok=True)
                if copy:
                    shutil.copy2(item, dest)
                else:
                    shutil.move(str(item), str(dest))
            moved += 1
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"[失败] {item.name}: {e}", file=sys.stderr)

    print(f"\n完成：处理 {moved} 个，跳过 {skipped} 个，失败 {failed} 个"
          f"{'（预览模式，未实际修改）' if dry_run else ''}")


def main() -> None:
    parser = argparse.ArgumentParser(description="按创建日期 YYMMDD 整理目录下的文件（不处理子目录）")
    parser.add_argument("directory", nargs="?", default=".", help="要整理的目录，默认为当前目录")
    parser.add_argument("-n", "--dry-run", action="store_true", help="仅预览，不实际移动文件")
    parser.add_argument("-c", "--copy", action="store_true", help="复制而不是移动文件")
    parser.add_argument("--include-hidden", action="store_true", help="同时处理以 . 开头的隐藏文件")
    args = parser.parse_args()

    directory = Path(args.directory).expanduser().resolve()
    if not directory.is_dir():
        sys.exit(f"错误：{directory} 不是有效目录")

    organize(directory, args.dry_run, args.copy, args.include_hidden)


if __name__ == "__main__":
    main()