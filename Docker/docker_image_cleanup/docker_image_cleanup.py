#!/usr/bin/env python3
"""
批量清理 Docker 镜像脚本
按仓库名 + tag 前缀匹配镜像，保留最近 N 个，其余删除。

用法示例：
    # 预览（默认 dry-run，不会真删）
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- -k 3

    # 确认无误后加 --execute 真正执行删除
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- -k 3 --execute

    # 强制删除（即使被容器占用，等同 docker rmi -f）
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- -k 3 --execute --force

    # 不区分 tag 前缀，匹配仓库下所有 tag
    python3 docker_image_cleanup.py -r qmzy/jingshu/minio --execute

    # 只删除 2026年8月11日之前（不含当天）打的镜像
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- --before-date 20260811 --execute

    # 只删除某一天打的镜像
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- --on-date 20260810 --execute

    # 删除某个日期区间内的镜像（含首尾两天）
    python3 docker_image_cleanup.py -r qmzy/jingshu/meeting-frontend -p v1.5.0- --after-date 20260810 --before-date 20260812 --execute

说明：
    所有"保留"类别（数量保留、--exclude 命中、无日期跳过）都会自动检测该镜像
    是否被容器占用（含已停止的容器），并在输出中标注具体是哪个容器。
    待删除的镜像也会在真正执行删除前预检测是否被容器占用：
    未加 --force 时，被占用的镜像会自动改为"占用保留"，不会执行删除、也不会报错，
    并会提示对应的容器名/ID/状态，方便你判断是先清容器还是加 --force。
"""

import argparse
import re
import subprocess
import sys

# 匹配 tag 中的 8 位日期，例如 v1.5.0-20260811151305-arm64-pg 中的 20260811
DATE_PATTERN = re.compile(r"(20\d{2}[01]\d[0-3]\d)")


def parse_args():
    parser = argparse.ArgumentParser(
        description="批量清理 Docker 镜像：按仓库名+tag前缀匹配，保留最近 N 个，其余删除",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "-r", "--repo", required=True,
        help="镜像仓库名，例如 qmzy/jingshu/meeting-frontend"
    )
    parser.add_argument(
        "-p", "--tag-prefix", default="",
        help="tag 前缀过滤，例如 v1.5.0 （无需手动在末尾加 - ，脚本会自动按分隔符边界匹配，"
             "不会误匹配 v1.5.01 这类前缀相同但版本不同的 tag；留空表示该仓库下所有 tag 都参与匹配）"
    )
    parser.add_argument(
        "-k", "--keep", type=int, default=1,
        help="保留最近的镜像数量（按 docker images 默认时间倒序，最新的在前）。默认 1，即不指定时只保留最新的 1 个"
    )
    parser.add_argument(
        "--exclude", nargs="*", default=[],
        help="额外要排除（强制保留）的 tag 关键字，支持多个，例如 --exclude latest stable"
    )
    parser.add_argument(
        "--on-date", metavar="YYYYMMDD",
        help="只匹配 tag 中包含该日期的镜像，例如 --on-date 20260810"
    )
    parser.add_argument(
        "--before-date", metavar="YYYYMMDD",
        help="只匹配 tag 中日期早于该日期（不含当天）的镜像，例如 --before-date 20260811"
    )
    parser.add_argument(
        "--after-date", metavar="YYYYMMDD",
        help="只匹配 tag 中日期晚于该日期（不含当天）的镜像，例如 --after-date 20260810"
    )
    parser.add_argument(
        "--execute", action="store_true",
        help="真正执行删除。不加此参数则只预览（dry-run），默认安全模式"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="强制删除（docker rmi -f），用于删除被容器引用的镜像"
    )
    return parser.parse_args()


def build_tag_prefix_pattern(repo, tag_prefix):
    """
    构造「仓库名:tag前缀」的边界匹配正则。

    不用简单的 startswith，是因为纯前缀匹配会有边界问题：
    比如 tag_prefix="v1.5.0" 会把 "v1.5.01-xxx"、"v1.5.00-beta" 这类
    版本号不同但字符串前缀相同的 tag 也匹配进来。

    这里要求：tag_prefix 之后紧跟的字符必须是非字母数字（如 -、_、.）
    或者直接是字符串结尾，才算匹配成功，从而避免用户还要手动记得
    在末尾加分隔符。
    """
    escaped_repo = re.escape(repo)
    escaped_prefix = re.escape(tag_prefix)
    # (?:[^A-Za-z0-9]|$) 表示：后面是非字母数字字符，或者到此为止（字符串结束）
    pattern = rf"^{escaped_repo}:{escaped_prefix}(?:[^A-Za-z0-9]|$)"
    return re.compile(pattern)


def get_using_containers(image):
    """
    查询正在使用该镜像的容器（包括已停止/退出的容器，因为已停止的容器
    依然会占用镜像，导致 docker rmi 失败）。
    返回 [(容器ID, 容器名, 状态), ...]，没有容器使用则返回空列表。
    """
    try:
        out = subprocess.run(
            ["docker", "ps", "-a", "--filter", f"ancestor={image}",
             "--format", "{{.ID}}\t{{.Names}}\t{{.Status}}"],
            capture_output=True, text=True, check=True
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []

    if not out:
        return []

    containers = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            containers.append(tuple(parts))
    return containers


def format_container_usage(image):
    """返回该镜像的容器占用说明文字，无论是否被占用都会显式给出结论"""
    containers = get_using_containers(image)
    if not containers:
        return "  (未被容器占用)"
    parts = [f"{name}({cid[:12]}, {status})" for cid, name, status in containers]
    return "  ← 被容器占用: " + "; ".join(parts)


def get_images(repo, tag_prefix):
    """获取匹配仓库+tag前缀（带边界判断）的镜像列表，docker images 默认按创建时间倒序（新的在前）"""
    try:
        out = subprocess.run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"],
            capture_output=True, text=True, check=True
        ).stdout.splitlines()
    except FileNotFoundError:
        print("错误：未找到 docker 命令，请确认已安装并在 PATH 中", file=sys.stderr)
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"执行 docker images 失败: {e}", file=sys.stderr)
        sys.exit(1)

    pattern = build_tag_prefix_pattern(repo, tag_prefix)
    return [line for line in out if pattern.match(line) and line != "<none>:<none>"]


def extract_date(image_tag_str):
    """从镜像字符串（repo:tag）里提取第一个 8 位日期，找不到返回 None"""
    m = DATE_PATTERN.search(image_tag_str)
    return m.group(1) if m else None


def filter_by_date(images, on_date, before_date, after_date):
    """按日期条件过滤镜像。tag 中提取不出日期的镜像会被跳过（保留，不参与删除判断）"""
    if not (on_date or before_date or after_date):
        return images, []

    matched, skipped_no_date = [], []
    for img in images:
        d = extract_date(img)
        if d is None:
            skipped_no_date.append(img)
            continue
        if on_date and d != on_date:
            continue
        if before_date and d >= before_date:
            continue
        if after_date and d <= after_date:
            continue
        matched.append(img)
    return matched, skipped_no_date


def main():
    args = parse_args()

    images = get_images(args.repo, args.tag_prefix)
    if not images:
        print(f"没有匹配到镜像：repo={args.repo}, tag_prefix='{args.tag_prefix}'")
        return

    # 按日期条件过滤
    images, skipped_no_date = filter_by_date(images, args.on_date, args.before_date, args.after_date)
    if skipped_no_date:
        print(f"以下 {len(skipped_no_date)} 个镜像未提取到日期，已跳过（不参与删除）：")
        for i in skipped_no_date:
            print(f"  [无日期-保留] {i}{format_container_usage(i)}")

    if not images:
        print("按日期条件过滤后，没有匹配到镜像。")
        return

    # 排除掉命中 --exclude 关键字的镜像（强制保留，不占用 keep 名额，也不会被删除）
    excluded = [img for img in images if any(k in img for k in args.exclude)]
    candidates = [img for img in images if img not in excluded]

    to_keep = candidates[:args.keep]
    to_delete_candidates = candidates[args.keep:]

    print(f"匹配到 {len(images)} 个镜像 (repo={args.repo}, tag_prefix='{args.tag_prefix}')")

    if args.keep == 0:
        print("\n⚠️  警告：-k/--keep 当前为 0，意味着不保留任何镜像，"
              "所有匹配到的镜像都会被视为待删除，请确认这是你想要的效果。")

    if excluded:
        print(f"\n因命中 --exclude 关键字而强制保留 {len(excluded)} 个：")
        for i in excluded:
            print(f"  [排除保留] {i}{format_container_usage(i)}")

    print(f"\n保留最近 {len(to_keep)} 个（保留数量 -k/--keep = {args.keep}，按时间倒序取前 {args.keep} 个）：")
    for i in to_keep:
        print(f"  [保留-数量范围内] {i}{format_container_usage(i)}")

    # 在真正尝试删除之前，先检测待删除镜像是否被容器占用（包括已停止的容器）。
    # 不加 --force 时，被占用的镜像提前归为"保留"，避免执行阶段才报错、且不知道是谁占用的。
    to_delete = []
    blocked_by_container = []  # [(image, containers), ...]
    for img in to_delete_candidates:
        containers = get_using_containers(img)
        if containers and not args.force:
            blocked_by_container.append((img, containers))
        else:
            to_delete.append(img)

    if blocked_by_container:
        print(f"\n因被容器占用而保留 {len(blocked_by_container)} 个（未加 --force，跳过删除）：")
        for img, containers in blocked_by_container:
            parts = [f"{name}({cid[:12]}, {status})" for cid, name, status in containers]
            print(f"  [占用保留] {img}  ← 被容器占用: {'; '.join(parts)}")
        print("  说明：如果这些容器已不再需要，可先 `docker rm <容器名/ID>` 停用容器后重新运行本脚本；")
        print("        如果确认要连带容器一起强制删除镜像，可加 --force 参数（相当于 docker rmi -f）。")

    print(f"\n将删除 {len(to_delete)} 个：")
    for i in to_delete:
        print(f"  [删除] {i}")

    if not to_delete:
        print("\n没有需要删除的镜像。")
        return

    if not args.execute:
        print("\n>>> 当前为预览模式（未加 --execute），未执行任何删除操作 <<<")
        print(">>> 确认列表无误后，加上 --execute 参数重新运行即可真正删除 <<<")
        return

    rmi_cmd_base = ["docker", "rmi"]
    if args.force:
        rmi_cmd_base.append("-f")

    fail_count = 0
    for img in to_delete:
        try:
            subprocess.run(rmi_cmd_base + [img], check=True)
            print(f"已删除: {img}")
        except subprocess.CalledProcessError as e:
            fail_count += 1
            print(f"删除失败: {img} -> {e}", file=sys.stderr)

    print(f"\n完成。成功删除 {len(to_delete) - fail_count} 个，失败 {fail_count} 个。")
    if fail_count:
        print("提示：删除失败通常是因为镜像被容器占用，可先 docker rm 相关容器，或加 --force 参数。")


if __name__ == "__main__":
    main()
