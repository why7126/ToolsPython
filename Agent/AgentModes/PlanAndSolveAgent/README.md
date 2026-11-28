---
id: "agent-modes-planandsolveagent"
name: "规划与执行智能体"
description: "将问题拆为行动计划，再逐步执行得出答案。"
tags: ["Agent", "规划", "推理"]
entry: "PlanAndSolveAgent.py"
command: "python3 PlanAndSolveAgent.py"
docs: ["PlanAndSolveAgent.md"]
---

> [工具总览](../../../TOOLS.md) · [HTML 导航](../../../tools.html) · [脚本入口](PlanAndSolveAgent.py)

# 规划与执行智能体

将问题拆为行动计划，再逐步执行得出答案。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install -r ../requirements.txt

## 配置、输入与输出

配置 Agent/AgentModes/.env 中的 LLM_MODEL_ID、LLM_API_KEY、LLM_BASE_URL 和可选 LLM_TIMEOUT；ReAct 搜索还需要 SERPAPI_API_KEY。各 Agent 通过相邻 LLM/ 共享客户端，保持目录关系。脚本运行内置示例，会调用外部模型；修改 main 示例可替换问题。

## 从项目根目录运行

```bash
cd "Agent/AgentModes/PlanAndSolveAgent"
python3 PlanAndSolveAgent.py
```

## 相关文档

- [PlanAndSolveAgent.md](PlanAndSolveAgent.md)

共享资料：[开发流程](../Agent开发流程.md) · [依赖清单](../requirements.txt)
