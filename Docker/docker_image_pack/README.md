---
id: "docker-image-pack"
name: "Docker 镜像打包"
description: "拉取镜像、重命名并保存为压缩归档，可选择保留源镜像。"
tags: ["Docker", "镜像", "打包"]
entry: "docker_image_pack.py"
command: "python3 docker_image_pack.py --help"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](docker_image_pack.py)

# Docker 镜像打包

拉取镜像、重命名并保存为压缩归档，可选择保留源镜像。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。仅使用 Python 标准库；需要 Docker 或 Podman 服务。

## 配置、输入与输出

提供 source、target 和 -o 输出目录；--engine 选择引擎，--skip-pull 跳过拉取，--keep-source 保留源标签。实际运行会拉取、打标签并保存 .tar.gz，默认删除源镜像标签。

## 从项目根目录运行

```bash
cd "Docker/docker_image_pack"
python3 docker_image_pack.py --help
```

