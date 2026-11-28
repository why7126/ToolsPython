---
id: "notion-import"
name: "Markdown / HTML 导入 Notion"
description: "将本地文档转换为 Notion 页面，按数据库结构映射属性。"
tags: ["Notion", "文档导入", "Markdown", "HTML"]
entry: "md_html2notion.py"
command: "python3 md_html2notion.py article.md"
---

# Markdown / HTML 导入 Notion

> 分类：`Notion` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](md_html2notion.py)

从项目根目录进入本工具：

```bash
cd "Notion/md_html2notion"
```

将本地文档转换为 Notion 页面，按数据库结构映射属性。

## 环境与安装

Python 3。建议在虚拟环境中安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install requests beautifulsoup4 pyyaml
```

## 配置

配置环境变量（使用你自己的值）：

```bash
export NOTION_TOKEN="你的 Integration Token"
export NOTION_DATABASE_ID="你的数据库 ID"
```

两个工具默认从共享的 `Notion/.env` 读取上述配置。请将 Notion 集成连接到目标数据库。

## 运行示例

```bash
python3 md_html2notion.py article.md
```

## 参数

| 参数 | 说明 |
|---|---|
| `input` | 本地 `.md` 或 `.html` 路径，必填 |
| `--title` | 页面标题，默认 Front Matter 的 title 或文件名 |
| `--props` | JSON 格式额外属性 |
| `--database-id` | 覆盖目标数据库 ID |
| `--token` | 覆盖 Token，建议使用环境变量 |
| `--env-file` | 配置文件，默认 `Notion/.env` |

## 输入与输出

在 Notion 数据库创建新页面并分批追加正文。Markdown 的 YAML Front Matter 可映射为页面属性；HTML 解析需要 beautifulsoup4，pyyaml 可选但推荐安装。

## 注意事项

运行前核对输入路径和目标位置；相对输入路径以当前工作目录为基准。 此工具会真实创建 Notion 页面，没有预览参数；重复执行可能创建重复页面。
