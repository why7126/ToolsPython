---
id: "agent-modes-llm"
name: "基础 LLM 客户端"
description: "封装 OpenAI 兼容接口和流式响应，供 Agent 示例共享。"
tags: ["LLM", "API", "共享模块"]
entry: "BasicLLM.py"
command: "python3 BasicLLM.py"
---

> [工具总览](../../../TOOLS.md) · [HTML 导航](../../../tools.html) · [脚本入口](BasicLLM.py)

# 基础 LLM 客户端

封装 OpenAI 兼容接口和流式响应，供 Agent 示例共享。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install -r ../requirements.txt

## 配置、输入与输出

配置 Agent/AgentModes/.env 中的 LLM_MODEL_ID、LLM_API_KEY、LLM_BASE_URL 和可选 LLM_TIMEOUT；ReAct 搜索还需要 SERPAPI_API_KEY。各 Agent 通过相邻 LLM/ 共享客户端，保持目录关系。脚本运行内置示例，会调用外部模型；修改 main 示例可替换问题。

## 从项目根目录运行

```bash
cd "Agent/AgentModes/LLM"
python3 BasicLLM.py
```


共享资料：[开发流程](../Agent开发流程.md) · [依赖清单](../requirements.txt)
