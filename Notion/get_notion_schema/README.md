---
id: "notion-schema"
name: "Notion 数据库结构查询"
description: "读取数据库属性名、类型和单选、多选字段的选项。"
tags: ["Notion", "Schema", "API"]
entry: "get_notion_schema.py"
command: "python3 get_notion_schema.py"
---

# Notion 数据库结构查询

> 分类：`Notion` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](get_notion_schema.py)

从项目根目录进入本工具：

```bash
cd "Notion/get_notion_schema"
```

读取数据库属性名、类型和单选、多选字段的选项。

## 环境与安装

Python 3。建议在虚拟环境中安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install requests
```

## 配置

配置环境变量（使用你自己的值）：

```bash
export NOTION_TOKEN="你的 Integration Token"
export NOTION_DATABASE_ID="你的数据库 ID"
```

两个工具默认从共享的 `Notion/.env` 读取上述配置。请将 Notion 集成连接到目标数据库。

原有 `Notion/.env` 保留在原处。如要继续使用该共享配置，从项目根目录运行：

```bash
cd Notion
python3 get_notion_schema/get_notion_schema.py
```

## 运行示例

```bash
python3 get_notion_schema.py
```

## 参数

无命令行参数。读取环境变量 `NOTION_TOKEN`、`NOTION_DATABASE_ID`，也可读取共享的 `Notion/.env`。`python-dotenv` 为可选依赖。

## 输入与输出

终端打印数据库属性名、类型，以及 select / multi_select 选项，不修改数据库。

## 注意事项

运行前核对输入路径和目标位置；相对输入路径以当前工作目录为基准。
