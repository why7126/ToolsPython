#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
llm.py —— 大模型适配层（OpenAI 兼容协议）
==========================================

只做三件事，都要求模型输出严格 JSON：
    1. identify_tools()   : 从文章正文里识别"这篇在讲哪个工具"，含消歧与置信度。
    2. build_card()       : 给定工具名 + 证据材料，产出 canonical 字段卡片。
    3. review_card()      : 复核卡片，补空缺、纠错、压制编造（--deep 时启用）。

兼容 DeepSeek / OpenAI / 各类 OpenAI 兼容网关，只改 .env 里的 BASE_URL 与 MODEL 即可。
"""

from __future__ import annotations

import json
import re
import time

import requests

from .config import Settings
from .fields import CANONICAL_KEYS, FIELD_SPECS

SYSTEM_ANALYST = (
    "你是一名严谨的软件工具情报分析员。你的唯一职责是把给定的材料，"
    "整理成结构化的工具信息卡片。\n"
    "铁律：\n"
    "1. 只依据给定材料作答，不臆造。材料里没有的字段，值写\"未公开\"。\n"
    "2. 严禁编造 GitHub 星数、价格、端口号这类容易被验证的具体数字。\n"
    "3. 输出必须是合法 JSON，不要包含 Markdown 代码围栏、注释或任何解释性文字。"
)

SYSTEM_READER = (
    "你是一名中文科技内容编辑，擅长从文章（含微信公众号、知乎等）里"
    "准确识别出作者真正在介绍/推荐/评测的那款软件工具。\n"
    "输出必须是合法 JSON，不要包含任何解释性文字或 Markdown 围栏。"
)


def _json_from_text(text: str) -> dict | list:
    """从模型输出里稳健地抠出 JSON（容忍代码围栏、前后废话、单引号尾巴）。"""
    if not text:
        raise ValueError("模型返回为空")
    raw = text.strip()

    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", raw, flags=re.S)
    if fence:
        raw = fence.group(1).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # 括号配对法：从第一个 { 或 [ 开始找最外层闭合
    for opener, closer in (("{", "}"), ("[", "]")):
        start = raw.find(opener)
        if start < 0:
            continue
        depth, in_str, esc = 0, False, False
        for i in range(start, len(raw)):
            ch = raw[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(raw[start:i + 1])
                    except json.JSONDecodeError:
                        break
    raise ValueError(f"无法从模型输出里解析 JSON：{raw[:300]}")


class LLM:
    def __init__(self, settings: Settings):
        self.s = settings
        self.url = f"{settings.llm_base_url}/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {settings.llm_api_key}",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------

    def chat(self, system: str, user: str, json_mode: bool = True,
             temperature: float | None = None, max_tokens: int = 4000) -> str:
        payload = {
            "model": self.s.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.s.llm_temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Exception | None = None
        for attempt in range(self.s.llm_max_retries + 1):
            try:
                resp = requests.post(self.url, headers=self.headers, json=payload,
                                     timeout=self.s.llm_timeout)
                if resp.status_code == 200:
                    data = resp.json()
                    return (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
                # 有些网关不认 response_format，去掉重试一次
                if resp.status_code == 400 and "response_format" in resp.text and json_mode:
                    payload.pop("response_format", None)
                    json_mode = False
                    continue
                last_err = RuntimeError(f"LLM HTTP {resp.status_code}: {resp.text[:300]}")
            except (requests.RequestException, ValueError) as e:
                last_err = e
            if attempt < self.s.llm_max_retries:
                time.sleep(1.5 * (attempt + 1))

        raise RuntimeError(f"调用大模型失败：{last_err}")

    def chat_json(self, system: str, user: str, **kw) -> dict:
        text = self.chat(system, user, json_mode=True, **kw)
        data = _json_from_text(text)
        if isinstance(data, list):
            return {"items": data}
        return data

    # ------------------------------------------------------------------
    # 1. 从文章里识别工具
    # ------------------------------------------------------------------

    def identify_tools(self, article_title: str, article_text: str,
                       hint: str = "") -> dict:
        body = article_text[:14000]
        if len(article_text) > 16000:
            body += "\n\n……（中略）……\n\n" + article_text[-2000:]

        prompt = f"""下面是一篇文章，请判断它主要在介绍哪一款（或哪几款）软件工具/产品。

**文章标题**：{article_title or "（无标题）"}
{("**用户提示**：" + hint) if hint else ""}

**文章正文**：
---
{body}
---

请输出 JSON：
{{
  "tools": [
    {{
      "name": "工具的标准名称（英文名保留原文，如 Cursor、Dify；中文工具写中文名）",
      "aliases": ["文中出现过的其他叫法"],
      "confidence": 0.0~1.0,
      "evidence": "文中支撑判断的一句话原文（不超过 50 字）"
    }}
  ],
  "ambiguous": true/false,
  "reason": "若 ambiguous 为 true，说明为什么不明确；否则填空字符串",
  "article_type": "工具评测 / 教程 / 榜单 / 资讯 / 其他"
}}

要求：
- 只列出"这篇文章真正在讲的主角"工具，最多 3 个。文章里顺带提到的竞品、框架、模型不要列。
- 如果是榜单/盘点类文章，把并列主角都列出来，且 ambiguous 置为 true。
- 如果通篇没有明确的软件工具，tools 返回空数组且 ambiguous 为 true。"""
        return self.chat_json(SYSTEM_READER, prompt)

    # ------------------------------------------------------------------
    # 2. 生成信息卡片
    # ------------------------------------------------------------------

    def build_card(self, tool_name: str, evidence: str, today: str,
                   source_hint: str = "") -> dict:
        # 只让模型填"需要它判断"的字段；derived 字段（了解渠道、最新版本、推荐星级等）
        # 由代码从输入类型 / GitHub 地址派生，问了也是让它猜。
        keys_doc = "\n".join(
            f'  "{f["key"]}": '
            + ("字符串数组" if f["kind"] == "list" else
               "URL 字符串" if f["kind"] == "url" else "字符串")
            + f'   // {f["label"]}'
            + ("  （可选，不确定填空字符串）" if f.get("optional") else "")
            for f in FIELD_SPECS if not f.get("derived")
        )

        prompt = f"""请为工具「{tool_name}」生成一张信息卡片。

今天的日期是 {today}。{source_hint}

**可用证据材料**：
---
{evidence[:14000]}
---

严格按下面的 JSON 结构输出，键名不得改动、不得增删：
{{
{keys_doc}
}}

字段填写规范：
- tool_name：工具的标准名称（英文工具保留官方英文名）。
- description：一句话（不超过 40 字）说清"给谁用、解决什么问题"。
- highlights：3-6 条，用自己的话概括差异化能力，不要照抄官网营销话术。
- is_ai：只能填"是"、"否"或"部分功能AI化"三者之一。
- category / sub_category / tags / company / platforms：都是**字符串数组**。
- category：工具所属的一级分类（如「开发工具」「知识管理」「AgentProduct>>智能体产品」）。
- sub_category：二级细分（如「IDE>>编辑工具」「RAG>>知识库引擎」）。
- tags：5-10 个短标签，不带 # 号。
- is_open_source：填"是"、"否"或"部分开源（说明具体情况）"。
- has_client：是否有独立客户端（桌面/移动 App）。只能填"有"或"无"；纯网页/API 工具填"无"。
- platforms：如 ["Mac","Windows","Liunx","Android","Ios"]（注意库里写的是 "Liunx"），
  纯 Web 工具留空数组。
- pricing：列主要档位与价格区间；纯开源免费写"开源免费，无订阅套餐"；查不到写"官网未公开具体价格"。
- website / github_url / gitee_url / demo_url / docs_url：必须是 http 开头的完整链接；没有就填空字符串。
- github_stars：**只有在证据材料里给了确切星数时才能填**，格式用给定值；否则填空字符串。
- local_port：仅当工具支持本地部署时填默认端口号（数组，如 ["8080"]）；纯 SaaS 填空数组。
- port_range：工具允许自定义端口时的范围（如 "3000-9999"）；没有就填空字符串。
- company：开发/运营方名称（数组）；个人开源项目写作者名或"个人开发者维护"。

再次强调：材料里没有的信息一律填空字符串或"未公开"，**绝对不要编造**。"""
        return self.chat_json(SYSTEM_ANALYST, prompt, max_tokens=3000)

    # ------------------------------------------------------------------
    # 3. 复核
    # ------------------------------------------------------------------

    def review_card(self, card: dict, evidence: str) -> dict:
        prompt = f"""下面是一张已生成的工具信息卡片草稿，以及当时可用的证据材料。

**卡片草稿**：
{json.dumps(card, ensure_ascii=False, indent=2)}

**证据材料**：
---
{evidence[:10000]}
---

请复核并输出修正后的完整卡片 JSON（结构必须与草稿完全一致）。复核要点：
1. 把与证据冲突的字段改正。
2. 把"未公开"且证据里其实有答案的字段补上。
3. 把明显是编造的具体数字（星数、价格、端口）清空。
4. 不要新增或删除键。"""
        return self.chat_json(SYSTEM_ANALYST, prompt, max_tokens=3000)

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------

    def pick_one(self, candidates: list[str], context: str) -> str:
        """多个候选工具名时，让模型挑最可能的一个（仅在用户选了"自动"时用）。"""
        prompt = f"""候选工具名：{json.dumps(candidates, ensure_ascii=False)}
上下文：{context[:2000]}

请输出 JSON：{{"name": "你判断最可能的那个（必须是候选之一）", "reason": "一句话理由"}}"""
        data = self.chat_json(SYSTEM_READER, prompt)
        name = data.get("name", "")
        return name if name in candidates else (candidates[0] if candidates else "")
