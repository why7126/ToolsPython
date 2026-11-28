---
id: "cursor-chat-export"
name: "Cursor 聊天记录导出"
description: "读取 Cursor 本地工作区数据库，发现聊天并导出为 Markdown。"
tags: ["Cursor", "聊天记录", "Markdown", "文档导出"]
entry: "cursor-chat-export/chat.py"
command: "cd cursor-chat-export && python3 chat.py --help"
docs: ["cursor-chat-export/README.md", "docs/export-methods.md"]
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](cursor-chat-export/chat.py)

# Cursor 聊天记录导出

读取 Cursor 本地工作区数据库，发现聊天并导出为 Markdown。

## 安装与配置

进入 cursor-chat-export 后运行 `python3 -m pip install -r requirements.txt`，在 config.yml 配置本机 workspaceStorage 路径。`discover` 发现记录，`export --output-dir ./output` 导出。具体参数见内附项目 README。

## 从项目根目录运行

```bash
cd "cursor/chat_export"
cd cursor-chat-export && python3 chat.py --help
```

## 相关文档

- [README.md](cursor-chat-export/README.md)
- [export-methods.md](docs/export-methods.md)
