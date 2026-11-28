---
id: "firecrawl-scrape"
name: "网页 Markdown / HTML 抓取"
description: "抓取单页并返回 Markdown 与 HTML。"
tags: ["Firecrawl", "抓取", "Markdown", "HTML"]
entry: "scrape.py"
command: "python3 scrape.py"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](scrape.py)

# 网页 Markdown / HTML 抓取

抓取单页并返回 Markdown 与 HTML。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install firecrawl-py pydantic python-dotenv

## 配置、输入与输出

这些脚本是 SDK 调用示例，没有命令行参数。运行前核对源码中的 URL、query 或任务 ID，并在上一级目录的 .env 文件中设置 FIRECRAWL_API_KEY；实际执行会访问 Firecrawl 并可能消耗额度。API 密钥不收录到索引。

## 从项目根目录运行

```bash
cd "firecrawl/scrape"
python3 scrape.py
```


共享资料：[环境说明](../env.md)。旧环境说明可能含本机配置，请在本地查阅，勿作为公开内容发布。
