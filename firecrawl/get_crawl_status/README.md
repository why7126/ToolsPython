---
id: "firecrawl-get-crawl-status"
name: "抓取任务状态查询"
description: "查询指定 Firecrawl 抓取任务的状态和结果。"
tags: ["Firecrawl", "任务状态"]
entry: "get_crawl_status.py"
command: "python3 get_crawl_status.py"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](get_crawl_status.py)

# 抓取任务状态查询

查询指定 Firecrawl 抓取任务的状态和结果。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install firecrawl-py pydantic

## 配置、输入与输出

这些脚本是 SDK 调用示例，没有命令行参数。运行前核对源码中的 URL、query 或任务 ID 及 API 配置；实际执行会访问 Firecrawl 并可能消耗额度。API 密钥不收录到索引。本工具从 FIRECRAWL_API_KEY 环境变量读取密钥，修改脚本中的任务 ID 后再查询。

## 从项目根目录运行

```bash
cd "firecrawl/get_crawl_status"
python3 get_crawl_status.py
```


共享资料：[环境说明](../env.md)。旧环境说明可能含本机配置，请在本地查阅，勿作为公开内容发布。
