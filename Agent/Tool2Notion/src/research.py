#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
research.py —— 证据采集与信息卡片生成（Agent 的第 3 步）
==========================================================

原则：**先拿证据，再让模型写卡片**。
    宁可字段留空，也不允许模型凭空编造星数、价格、端口这类可被验证的数字。

证据来源（按可信度）：
    1. GitHub 官方 API（星数/协议/语言/主题，实时）
    2. 官网、官方文档、官方 Pricing 页面的正文
    3. 搜索引擎结果摘要
    4. 用户提供的原文（公众号 / 知乎文章）

硬校验：GitHub 星数一律以 API 返回值为准，模型的输出会被覆盖。
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from .config import Settings
from .fields import normalize_tool
from .llm import LLM
from .resolve import Resolved
from .web import (
    Fetcher,
    extract_article,
    format_stars,
    github_repo_info,
    normalize_url,
    same_domain,
    web_search,
)

# 搜索时用的查询模板（按优先级，取前 N 个即可）
SEARCH_QUERIES = [
    "{name} 官网",
    "{name} github",
    "{name} 定价 套餐 pricing",
]

# 优先抓取的页面特征
OFFICIAL_HINTS = ("官网", "official", "homepage")
DOCS_HINTS = ("文档", "docs", "documentation", "guide")


def _safe(fn, notes: list[str], label: str, default=None):
    """包一层 try/except，任何一步失败都不能拖垮整个流程。"""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        notes.append(f"{label} 失败（已跳过）：{e}")
        return default


def gather_evidence(tool_name: str, resolved: Resolved, s: Settings,
                    fetcher: Fetcher, llm: LLM | None,
                    max_pages: int = 3) -> dict:
    """
    返回 {"text": 证据文本, "sources": [...], "github": {...}|None, "notes": [...]}
    """
    notes: list[str] = []
    sources: list[dict] = []
    blocks: list[str] = []
    github: dict | None = resolved.github

    # ---------------- 1. 搜索 ----------------
    results: list[dict] = []
    if s.search_enabled:
        for tpl in SEARCH_QUERIES:
            q = tpl.format(name=tool_name)
            hits = _safe(lambda q=q: web_search(fetcher, q, max_results=6),
                         notes, f"搜索「{q}」", default=[]) or []
            results.extend(hits)
            if len(results) >= 12:
                break

    # 去重 + 去掉明显无关的
    seen: set[str] = set()
    clean: list[dict] = []
    for r in results:
        u = normalize_url(r.get("url", ""))
        if not u or u in seen:
            continue
        seen.add(u)
        clean.append({**r, "url": u})

    if clean:
        lines = ["【搜索结果】"]
        for i, r in enumerate(clean[:12], 1):
            lines.append(f"{i}. {r.get('title', '')} | {r['url']} | {(r.get('snippet') or '')[:200]}")
        blocks.append("\n".join(lines))

    # ---------------- 2. 从搜索结果里补一个 GitHub 仓库 ----------------
    if not github:
        for r in clean:
            from .config import extract_github_repo
            parsed = extract_github_repo(r["url"])
            if parsed:
                info = _safe(lambda p=parsed: github_repo_info(fetcher, *p),
                             notes, "GitHub API", default=None)
                if info:
                    github = info
                    break

    # ---------------- 3. GitHub 实时数据 ----------------
    if github:
        blocks.append(
            "【GitHub 官方 API 实时数据】\n"
            + json.dumps({
                "full_name": github["full_name"],
                "stars": github["stars"],
                "forks": github["forks"],
                "language": github["language"],
                "license": github["license"],
                "homepage": github["homepage"],
                "description": github["description"],
                "topics": github["topics"],
                "owner_type": github["owner_type"],
                "created_at": github["created_at"][:10],
                "pushed_at": github["pushed_at"][:10],
                "archived": github["archived"],
            }, ensure_ascii=False, indent=2)
        )
        if github["full_name"] not in [x.get("url") for x in sources]:
            sources.append({"title": f"GitHub：{github['full_name']}", "url": github["html_url"]})

    # ---------------- 4. 挑官网 / 文档页面抓正文 ----------------
    # 候选排序：命中"官网/official"的优先，其次文档，其次其他
    def rank(r: dict) -> int:
        blob = (r.get("title", "") + " " + r.get("snippet", "") + " " + r["url"]).lower()
        if any(h in blob for h in OFFICIAL_HINTS):
            return 0
        if any(h in blob for h in DOCS_HINTS):
            return 1
        return 2

    candidates = sorted(clean, key=rank)
    # 排除迟早会被 GitHub API 覆盖的仓库页
    candidates = [c for c in candidates if "github.com" not in c["url"].lower()]

    fetched = 0
    for r in candidates:
        if fetched >= max_pages:
            break
        resp = _safe(lambda u=r["url"]: fetcher.get(u, retries=1), notes,
                     f"抓取 {r['url']}", default=None)
        if resp is None or resp.status_code >= 400:
            continue
        ctype = resp.headers.get("content-type", "")
        if "html" not in ctype and "text" not in ctype:
            continue
        resp.encoding = resp.apparent_encoding or resp.encoding
        art = _safe(lambda: extract_article(resp.text, r["url"]), notes, "正文抽取", default=None)
        if not art or len(art.get("text", "")) < 200:
            continue
        blocks.append(
            f"【页面正文：{r['url']}】\n标题：{art.get('title') or r.get('title')}\n"
            + art["text"][:3500]
        )
        sources.append({"title": art.get("title") or r.get("title") or r["url"], "url": r["url"]})
        fetched += 1

    # ---------------- 5. 用户提供的原文 ----------------
    if resolved.article and resolved.article.get("text"):
        art = resolved.article
        blocks.insert(0,
            f"【用户提供的原文】\n标题：{art.get('title') or '无'}\n来源：{art.get('site') or ''}\n"
            + art["text"][:7000]
        )
        if art.get("url"):
            sources.insert(0, {"title": art.get("title") or "原文", "url": art["url"]})

    # 去重 sources
    dedup: list[dict] = []
    seen_urls: set[str] = set()
    for sc in sources:
        if sc["url"] in seen_urls:
            continue
        seen_urls.add(sc["url"])
        dedup.append(sc)

    text = "\n\n".join(blocks) if blocks else "（没有采集到任何外部证据，请仅依据常识谨慎填写，不确定的字段留空）"
    if not clean and not github and not resolved.article:
        notes.append("搜索与抓取均未获得有效证据，卡片质量可能偏低。")

    return {"text": text, "sources": dedup, "github": github, "notes": notes}


# ---------------------------------------------------------------------------
# 派生字段填充
# ---------------------------------------------------------------------------

# 这些平台名意味着"有独立客户端"；其余（Web/浏览器/小程序/API）算"无客户端"
_NON_CLIENT_HINTS = ("web", "浏览器", "小程序", "api", "云端", "在线", "网页")


def _fill_derived(card: dict, resolved: Resolved | None, gh: dict | None) -> dict:
    """
    填充"派生"字段——这类值有确定来源，不该让模型猜：

        了解渠道 / 了解链接   <- 输入类型（微信公众号 / 知乎文章 / GitHub 地址）
        最新版本 / 历史版本   <- 仓库地址（GitHub 或 Gitee 的 releases 页）
        推荐星级             <- 主观评价，默认「待评价」，留给你回填
        客户端               <- 模型没判出来时，用 platforms 兜底推导
    """
    article = (resolved.article or {}) if resolved else {}
    input_type = resolved.input_type if resolved else ""
    raw_input = resolved.raw_input if resolved else ""

    # ---- 了解渠道 / 了解链接 ----
    if not card.get("discovery_channel"):
        blob = f"{article.get('site', '')} {article.get('url', '')} {raw_input}".lower()
        if "mp.weixin" in blob or "微信" in blob:
            card["discovery_channel"] = "微信公众号"
        elif "zhihu" in blob or "知乎" in blob:
            card["discovery_channel"] = "知乎"

    if not card.get("discovery_url"):
        src = article.get("url") or ""
        if not src and gh:
            src = gh.get("html_url", "")
        if not src and input_type == "github_url":
            src = raw_input
        card["discovery_url"] = src

    # ---- 最新版本 / 历史版本 ----
    repo_base = ""
    if gh and gh.get("html_url"):
        repo_base = gh["html_url"].rstrip("/")
    elif card.get("gitee_url"):
        repo_base = str(card["gitee_url"]).rstrip("/")
    if repo_base:
        card["latest_release_url"] = card.get("latest_release_url") or f"{repo_base}/releases/latest"
        card["release_history_url"] = card.get("release_history_url") or f"{repo_base}/releases"

    # ---- 推荐星级：库里的选项含「待评价」，新建记录默认落在这里 ----
    if not card.get("rating"):
        card["rating"] = "待评价"

    # ---- 客户端兜底 ----
    if not card.get("has_client"):
        plats = [str(p).strip().lower() for p in (card.get("platforms") or [])]
        if plats:
            card["has_client"] = (
                "无" if all(any(h in p for h in _NON_CLIENT_HINTS) for p in plats) else "有"
            )

    return card


# ---------------------------------------------------------------------------
# 生成卡片
# ---------------------------------------------------------------------------

def build_card(tool_name: str, evidence: dict, s: Settings, llm: LLM,
               deep: bool = False, resolved: Resolved | None = None) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")

    source_hint = "本次采集的证据如下，请优先采信 GitHub API 数据与官方页面正文。"
    if resolved and resolved.input_type == "article_url":
        source_hint = ("本次采集包含用户提供的原文，请以该原文为主要依据，"
                       "外部证据仅作补充与纠偏。")

    raw = llm.build_card(tool_name, evidence["text"], today, source_hint)
    card = normalize_tool(raw)

    if deep:
        try:
            reviewed = llm.review_card(card, evidence["text"])
            card = normalize_tool(reviewed)
        except Exception as e:  # noqa: BLE001
            evidence["notes"].append(f"复核环节失败（已跳过）：{e}")

    # ---- 硬校验：星数以 GitHub API 为准 ----
    gh = evidence.get("github")
    if gh and gh.get("stars") is not None:
        real = format_stars(gh["stars"], gh.get("fetched_at", ""))
        llm_val = card.get("github_stars", "")
        card["github_stars"] = real
        if llm_val and llm_val.replace(",", "") not in real.replace(",", ""):
            evidence["notes"].append(f"星数以 GitHub API 实测值校正：模型给出「{llm_val}」→ 实际「{real}」")
        card["github_url"] = gh["html_url"]
        if gh.get("homepage") and not card.get("website"):
            card["website"] = gh["homepage"]
        if gh.get("license") and not card.get("is_open_source"):
            card["is_open_source"] = f"是（{gh['license']}）"
        elif gh.get("license") and card.get("is_open_source") in ("否",):
            card["is_open_source"] = f"是（{gh['license']}）"
        if gh.get("description") and not card.get("company") and gh.get("owner_type") == "Organization":
            card["company"] = gh["owner_login"]
    else:
        # 没有实时数据时，绝不允许模型留下的星数数字流向 Notion
        if card.get("github_stars"):
            evidence["notes"].append(
                f"未取到 GitHub API 数据，已清空模型填写的星数「{card['github_stars']}」以避免失真。"
            )
            card["github_stars"] = ""

    # ---- 清理明显不合法的 URL ----
    for key in ("website", "github_url", "gitee_url", "demo_url", "docs_url",
                "source_url", "latest_release_url", "release_history_url", "discovery_url"):
        v = card.get(key, "")
        if v and not re.match(r"^https?://", v):
            card[key] = ""

    # ---- 统一"是否AI工具"的可选值 ----
    ai = card.get("is_ai", "")
    if ai:
        if any(k in ai for k in ("部分", "局部", "插件")):
            card["is_ai"] = "部分功能AI化"
        elif ai.startswith("是"):
            card["is_ai"] = "是"
        elif ai.startswith("否"):
            card["is_ai"] = "否"

    card["tool_name"] = card.get("tool_name") or tool_name

    # ---- 来源链接 ----
    if not card.get("source_url"):
        src = (resolved.article.get("url") if resolved and resolved.article else "") \
            or (gh["html_url"] if gh else "") \
            or (evidence["sources"][0]["url"] if evidence.get("sources") else "")
        card["source_url"] = src or ""
    card["collected_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ---- 派生字段（了解渠道 / 版本链接 / 推荐星级 / 客户端）----
    card = _fill_derived(card, resolved, gh)

    return card
