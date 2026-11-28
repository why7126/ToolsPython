#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
拉取开源镜像 -> 重命名 -> 保存为 .tar.gz -> 删除原始镜像

用法示例:
    python docker_image_pack.py minio/minio:latest 企业名称/产品名/服务名:1.0.0
    python docker_image_pack.py minio/minio:latest acme/demo/minio:1.0.0 -o /data/images

    # 不带参数则交互式输入
    python docker_image_pack.py

重命名规则:
    目标镜像: 企业名称/产品名/服务名:版本-架构-时间
    文件名  : 企业名称_产品名_服务名:版本-架构-时间.tar.gz
              (Windows 不支持文件名中的 ':'，会自动替换为 '_')
    架构    : 根据当前系统自动获取, arm64 或 amd64
    时间    : yyyymmddhhmmss
"""

import argparse
import gzip
import hashlib
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime


def run(cmd, check=True):
    """执行命令并实时输出到终端。"""
    print(f"$ {' '.join(cmd)}")
    result = subprocess.run(cmd)
    if check and result.returncode != 0:
        raise RuntimeError(f"命令执行失败(退出码 {result.returncode}): {' '.join(cmd)}")
    return result


def detect_arch():
    """基于当前系统获取架构，返回 arm64 或 amd64。"""
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64", "x64"):
        return "amd64"
    if machine in ("aarch64", "arm64", "armv8", "armv8l"):
        return "arm64"
    raise RuntimeError(f"不支持的系统架构: {machine}，仅支持 amd64 / arm64")


def split_name_tag(image):
    """将 'repo/name:tag' 拆分为 (repo/name, tag)；没有 tag 时返回 (name, None)。"""
    last_slash = image.rfind("/")
    colon = image.rfind(":")
    if colon > last_slash:  # 冒号在最后一段里，才是 tag 分隔符（避免误判 registry:port）
        return image[:colon], image[colon + 1:]
    return image, None


def check_docker(engine):
    if shutil.which(engine) is None:
        raise RuntimeError(f"未找到 {engine} 命令，请先安装并确保其在 PATH 中")
    if subprocess.run([engine, "info"], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode != 0:
        raise RuntimeError(f"无法连接 {engine} 服务，请确认服务已启动且当前用户有权限")


def save_image_gz(engine, image, out_path):
    """docker save 的输出以流式方式 gzip 压缩写入文件，避免产生大体积中间 tar 文件。"""
    print(f"$ {engine} save {image} | gzip > {out_path}")
    proc = subprocess.Popen([engine, "save", image], stdout=subprocess.PIPE)
    try:
        with gzip.open(out_path, "wb", compresslevel=6) as gz:
            shutil.copyfileobj(proc.stdout, gz, length=1024 * 1024)
    except Exception:
        proc.kill()
        if os.path.exists(out_path):
            os.remove(out_path)
        raise
    finally:
        proc.stdout.close()
    if proc.wait() != 0:
        if os.path.exists(out_path):
            os.remove(out_path)
        raise RuntimeError(f"{engine} save 失败")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.2f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024


def main():
    parser = argparse.ArgumentParser(description="拉取开源镜像 -> 重命名 -> 保存为 .tar.gz -> 删除原始镜像")
    parser.add_argument("source", nargs="?", help="开源镜像及版本，如 minio/minio:latest")
    parser.add_argument("target", nargs="?", help="重命名信息，格式 企业名称/产品名/服务名:版本")
    parser.add_argument("-o", "--output-dir", default=None, help="镜像文件保存目录，默认当前目录")
    parser.add_argument("--engine", default="docker", help="容器引擎命令，默认 docker（可改为 podman）")
    parser.add_argument("--skip-pull", action="store_true",
                        help="跳过拉取，直接使用本地已有的镜像（源镜像已不可拉取时使用）")
    parser.add_argument("--keep-source", action="store_true",
                        help="保留源镜像标签，不执行删除步骤")
    args = parser.parse_args()

    # 输入1/2/3：命令行没给就交互式询问
    source = args.source or input("输入1 - 开源镜像及版本 (如 minio/minio:latest): ").strip()
    target = args.target or input("输入2 - 重命名信息 (企业名称/产品名/服务名:版本): ").strip()
    output_dir = args.output_dir
    if output_dir is None:
        output_dir = input("输入3 - 镜像保存目录 (默认当前目录，直接回车): ").strip() or "."

    if not source or not target:
        print("错误: 开源镜像和重命名信息均不能为空", file=sys.stderr)
        return 1

    engine = args.engine
    try:
        check_docker(engine)

        arch = detect_arch()
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

        # 组装新镜像名: 企业名称/产品名/服务名:版本-架构-时间
        target_repo, target_ver = split_name_tag(target)
        if not target_ver:
            _, source_ver = split_name_tag(source)
            target_ver = source_ver or "latest"
            print(f"提示: 重命名信息未带版本，沿用源镜像版本 {target_ver}")
        new_image = f"{target_repo}:{target_ver}-{arch}-{timestamp}"

        # 文件名: 企业名称_产品名_服务名:版本-架构-时间.tar.gz
        file_base = f"{target_repo.replace('/', '_')}:{target_ver}-{arch}-{timestamp}"
        if os.name == "nt":
            file_base = file_base.replace(":", "_")
        os.makedirs(output_dir, exist_ok=True)
        out_path = os.path.abspath(os.path.join(output_dir, file_base + ".tar.gz"))

        # 1. 拉取开源镜像（指定与当前系统一致的平台）
        if args.skip_pull:
            print(f"\n[1/4] 跳过拉取，使用本地镜像 {source}")
            probe = subprocess.run(
                [engine, "image", "inspect", "--format", "{{.Architecture}}", source],
                capture_output=True, text=True)
            if probe.returncode != 0:
                raise RuntimeError(f"本地不存在镜像 {source}，请检查名称（docker image ls）")
            local_arch = probe.stdout.strip()
            if local_arch and local_arch != arch:
                print(f"警告: 本地镜像架构为 {local_arch}，与当前系统 {arch} 不一致，"
                      f"文件名将按实际架构 {local_arch} 命名")
                arch = local_arch
                new_image = f"{target_repo}:{target_ver}-{arch}-{timestamp}"
                file_base = f"{target_repo.replace('/', '_')}:{target_ver}-{arch}-{timestamp}"
                if os.name == "nt":
                    file_base = file_base.replace(":", "_")
                out_path = os.path.abspath(os.path.join(output_dir, file_base + ".tar.gz"))
        else:
            print(f"\n[1/4] 拉取镜像 {source} (linux/{arch})")
            run([engine, "pull", "--platform", f"linux/{arch}", source])

        # 2. 重命名
        print(f"\n[2/4] 重命名镜像 -> {new_image}")
        run([engine, "tag", source, new_image])

        # 3. 保存为 .tar.gz
        print(f"\n[3/4] 保存镜像为 {out_path}")
        save_image_gz(engine, new_image, out_path)

        # 4. 删除原始镜像（仅移除原始标签，重命名后的镜像仍保留在本地）
        if args.keep_source:
            print(f"\n[4/4] 已指定 --keep-source，保留原始镜像 {source}")
        else:
            print(f"\n[4/4] 删除原始镜像 {source}")
            run([engine, "rmi", source])

    except (RuntimeError, OSError, KeyboardInterrupt) as e:
        print(f"\n执行失败: {e}", file=sys.stderr)
        return 1

    size = os.path.getsize(out_path)
    print("\n" + "=" * 60)
    print("输出1 - 重命名后的镜像信息")
    print(f"  原始镜像 : {source}")
    print(f"  新镜像名 : {new_image}")
    print(f"  架构     : {arch}")
    print(f"  时间     : {timestamp}")
    print("输出2 - 保存的镜像文件信息")
    print(f"  文件路径 : {out_path}")
    print(f"  文件大小 : {human_size(size)}")
    print(f"  SHA256   : {sha256_of(out_path)}")
    print(f"  加载命令 : gunzip -c '{os.path.basename(out_path)}' | {engine} load")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
