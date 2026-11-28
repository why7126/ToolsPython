---
id: "docker-image-cleanup"
name: "Docker 镜像清理"
description: "按仓库、标签及日期筛选镜像，保留最近版本，默认仅预览。"
tags: ["Docker", "镜像", "文件清理", "预览"]
entry: "docker_image_cleanup.py"
command: "python3 docker_image_cleanup.py --help"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](docker_image_cleanup.py)

# Docker 镜像清理

按仓库、标签及日期筛选镜像，保留最近版本，默认仅预览。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。仅使用 Python 标准库；需要 Docker CLI 和服务。

## 配置、输入与输出

-r/--repo 必填，-p/--tag-prefix 过滤标签，-k/--keep 保留数量；支持 --exclude、--on-date、--before-date、--after-date。默认预览，--execute 才删除，--force 可强制删除。

## 从项目根目录运行

```bash
cd "Docker/docker_image_cleanup"
python3 docker_image_cleanup.py --help
```

