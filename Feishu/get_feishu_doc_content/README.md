---
id: "feishu-doc-content"
name: "飞书文档内容读取"
description: "演示获取应用访问令牌并读取指定飞书文档内容。"
tags: ["飞书", "API", "Markdown"]
entry: "get_feishu_doc_content.py"
command: "python3 get_feishu_doc_content.py"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](get_feishu_doc_content.py)

# 飞书文档内容读取

演示获取应用访问令牌并读取指定飞书文档内容。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install requests python-dotenv

## 配置、输入与输出

将同目录的 `.env.example` 复制为 `.env`，填写 FEISHU_APP_ID、FEISHU_APP_SECRET 和 FEISHU_DOC_TOKEN，并确认应用权限；执行后向飞书发起请求并将结果打印到终端。现有私密配置不收录到索引。

## 从项目根目录运行

```bash
cd "Feishu/get_feishu_doc_content"
python3 get_feishu_doc_content.py
```

