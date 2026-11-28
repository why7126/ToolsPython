---
id: "json-photo-urls"
name: "JSON 图片链接提取"
description: "读取本地 JSON 中的嵌套列表，逐条输出 photoPathUrl。"
tags: ["JSON", "图片", "数据提取"]
entry: "get_json.py"
command: "python3 get_json.py"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](get_json.py)

# JSON 图片链接提取

读取本地 JSON 中的嵌套列表，逐条输出 photoPathUrl。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。仅使用 Python 标准库。

## 配置、输入与输出

从本工具目录运行，默认读取 ./data/data5.json；要求 data.data 为列表且每项包含 photoPathUrl。若处理其它文件，修改源码中的输入路径。原 data/ 已随脚本整体迁移；结果打印到终端，不下载图片。

## 从项目根目录运行

```bash
cd "json/get_json"
python3 get_json.py
```

