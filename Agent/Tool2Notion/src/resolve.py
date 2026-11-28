#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
resolve.py —— 输入解析与工具名消歧（Agent 的第 1 步）
======================================================

支持三类输入：
    1) 工具名         "Cursor"、"Dify"、"飞书"
    2) GitHub 地址     https://github.com/owner/repo   （也支持 owner/repo 简写）
    3) 网文链接        微信公众号 / 知乎 / 掘金 / 博客 等
       （另外顺手支持本地文件路径 .md/.html/.txt）

输出统一的 Resolved 结构；当工具名不明确（多候选、置信度低）时，
标记 needs_confirm，由调用方决定是交互式询问还是自动挑选。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings, extract_github_repo
from .llm import LLM
from .web import (
    Fetcher,
    detect_site,
    extract_article,
    github_repo_info,
    normalize_url,
)

GITHUB_SHORTHAND_RE = re.compile(r"^[\w.-]+/[\w.-]+$")


@dataclass
class Resolved:
    input_type: str                          # name | github_url | article_url | file
    raw_input: str
    candidates: list[dict] = field(default_factory=list)   # [{name, confidence, evidence, aliases}]
    ambiguous: bool = False
    reason: str = ""
    article: dict | None = None              # {title,text,site,author,url}
    github: dict | None = None               # github_repo_info() 结果
    sources: list[dict] = field(default_factory=list)      # [{title,url}]
    notes: list[str] = field(default_factory=list)
    chosen_name: str = ""

    @property
    def needs_confirm(self) -> bool:
        if len(self.candidates) != 1:
            return True
        top = self.candidates[0]
        return bool(self.ambiguous) or float(top.get("confidence", 1.0)) < 0.6


# ---------------------------------------------------------------------------
# 输入类型判定
# ---------------------------------------------------------------------------

def detect_input_type(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return "name"

    if re.match(r"^https?://", raw, flags=re.I) or raw.startswith("//"):
        return "github_url" if extract_github_repo(raw) else "article_url"

    if extract_github_repo(raw):           # github.com/... 省略协议
        return "github_url"

    if GITHUB_SHORTHAND_RE.match(raw):     # owner/repo 简写
        return "github_url"

    p = Path(raw).expanduser()
    if p.exists() and p.is_file():
        return "file"

    return "name"


# ---------------------------------------------------------------------------
# 名称美化
# ---------------------------------------------------------------------------

def prettify_repo_name(repo: str) -> str:
    """
    仓库名 -> 展示名。
    保守策略：纯小写字母（无数字/符号）才首字母大写（dify -> Dify）；
    n8n、llama.cpp、foo-bar 这类保持原样，避免手贱改错品牌名。
    """
    if re.fullmatch(r"[a-z]{3,}", repo or ""):
        return repo[0].upper() + repo[1:]
    return repo


# ---------------------------------------------------------------------------
# 三条解析路径
# ---------------------------------------------------------------------------

def _resolve_github(raw: str, s: Settings, fetcher: Fetcher, llm: LLM | None) -> Resolved:
    parsed = extract_github_repo(raw)
    if not parsed:
        raise ValueError(f"无法从「{raw}」解析出 GitHub 仓库")
    owner, repo = parsed

    info = github_repo_info(fetcher, owner, repo)
    res = Resolved(input_type="github_url", raw_input=raw)

    if not info:
        res.notes.append(
            f"GitHub API 未能读取 {owner}/{repo}（可能限流或仓库不存在），"
            "将以仓库名作为工具名继续。"
        )
        name = prettify_repo_name(repo)
        res.candidates = [{"name": name, "confidence": 0.5,
                           "evidence": "来自仓库名，未能读取仓库详情"}]
        res.ambiguous = True
        res.reason = "无法读取仓库详情，工具名按仓库名推断"
        return res

    res.github = info
    res.sources.append({"title": f"GitHub 仓库 {info['full_name']}",
                        "url": info["html_url"]})

    name = prettify_repo_name(repo)
    res.candidates = [{
        "name": name,
        "aliases": [repo, info["full_name"]],
        "confidence": 0.95,
        "evidence": (info.get("description") or "")[:80] or "来自 GitHub 仓库地址",
    }]

    # 仓库描述里往往写着"XXX is ..."，若 LLM 可用就顺手确认一下标准叫法
    if llm and info.get("description"):
        try:
            data = llm.identify_tools(
                article_title=f"GitHub: {info['full_name']}",
                article_text=(
                    f"仓库全名：{info['full_name']}\n"
                    f"仓库描述：{info['description']}\n"
                    f"官网：{info.get('homepage') or '无'}\n"
                    f"主要语言：{info.get('language') or '未知'}\n"
                    f"开源协议：{info.get('license') or '未知'}\n"
                    f"Top 主题标签：{', '.join(info.get('topics') or [])}"
                ),
                hint=f"这是一个 GitHub 仓库，仓库名叫 {repo}，其对应的产品标准名称是什么？",
            )
            tools = data.get("tools") or []
            if tools and tools[0].get("name"):
                canon = tools[0]["name"].strip()
                if canon and canon.lower() != name.lower():
                    res.candidates.insert(0, {
                        "name": canon,
                        "aliases": [name, repo],
                        "confidence": float(tools[0].get("confidence") or 0.8),
                        "evidence": tools[0].get("evidence") or "LLM 依据仓库描述判断",
                    })
                    res.notes.append(f"仓库名为「{repo}」，产品标准名称为「{canon}」，已优先采用后者。")
        except Exception as e:  # LLM 挂了不能影响主流程
            res.notes.append(f"LLM 判别产品名失败（已跳过）：{e}")

    return res


def _resolve_article(raw: str, s: Settings, fetcher: Fetcher, llm: LLM,
                     text_override: str | None = None,
                     title_override: str | None = None) -> Resolved:
    res = Resolved(input_type="article_url", raw_input=raw)

    if text_override is not None:
        article = {"title": title_override or "", "text": text_override,
                   "site": "本地文件", "author": "", "url": raw}
    else:
        url = normalize_url(raw if re.match(r"^https?://", raw, re.I) else "https://" + raw)
        resp = fetcher.get(url)
        if resp is None or resp.status_code >= 400:
            raise RuntimeError(
                f"无法抓取该链接（HTTP {getattr(resp, 'status_code', 'N/A')}）：{url}\n"
                "提示：微信公众号的文章链接必须是永久链接（mp.weixin.qq.com/s/...），"
                "且部分平台有反爬，可先把正文复制成 .md/.txt 文件再传入。"
            )
        resp.encoding = resp.apparent_encoding or resp.encoding
        article = extract_article(resp.text, url)

    res.article = article
    if article.get("url"):
        res.sources.append({
            "title": article.get("title") or article.get("site") or "原文",
            "url": article["url"],
        })

    if not article.get("text") or len(article["text"]) < 80:
        raise RuntimeError(
            "抽取到的正文过短，可能是反爬或页面为动态渲染。\n"
            "建议：把正文另存为 .md/.txt 后用文件路径作为输入。"
        )

    res.notes.append(f"正文来源：{article.get('site') or detect_site(raw)}，"
                     f"标题「{article.get('title') or '无'}」，"
                     f"正文 {len(article['text'])} 字。")

    data = llm.identify_tools(article.get("title", ""), article["text"])
    tools = data.get("tools") or []
    res.candidates = [
        {
            "name": (t.get("name") or "").strip(),
            "aliases": t.get("aliases") or [],
            "confidence": float(t.get("confidence") or 0.5),
            "evidence": t.get("evidence") or "",
        }
        for t in tools if (t.get("name") or "").strip()
    ]
    res.ambiguous = bool(data.get("ambiguous")) or len(res.candidates) != 1
    res.reason = data.get("reason") or ""
    if data.get("article_type"):
        res.notes.append(f"文章类型判定：{data['article_type']}")
    return res


def _resolve_name(raw: str, s: Settings, fetcher: Fetcher, llm: LLM | None) -> Resolved:
    res = Resolved(input_type="name", raw_input=raw)
    name = raw.strip()

    # 从 GitHub 链接形态里漏下来的情况已经在前置分支处理；这里只做名称规范化
    res.candidates = [{"name": name, "confidence": 0.9, "evidence": "用户直接输入的工具名"}]

    # 顺手探测一下有没有同名 GitHub 仓库，有助于后续查重（不作为唯一依据）
    if llm is None and s.verbose:
        res.notes.append("未配置 LLM，工具名按用户输入原样使用。")
    return res


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------

def resolve_input(raw: str, s: Settings, fetcher: Fetcher, llm: LLM | None,
                  name_override: str | None = None) -> Resolved:
    kind = detect_input_type(raw)

    if name_override:
        r = Resolved(input_type=kind, raw_input=raw)
        if kind == "github_url":
            r = _resolve_github(raw, s, fetcher, llm)
        elif kind in ("article_url", "file"):
            r = _resolve_article_from_path_or_url(raw, s, fetcher, llm)
        r.candidates = [{"name": name_override, "confidence": 1.0,
                         "evidence": "用户通过 --name 显式指定"}]
        r.chosen_name = name_override
        r.ambiguous = False
        r.notes.append(f"工具名由用户指定为「{name_override}」。")
        return r

    if kind == "github_url":
        return _resolve_github(raw, s, fetcher, llm)
    if kind == "article_url":
        return _resolve_article(raw, s, fetcher, llm)
    if kind == "file":
        return _resolve_article_from_path_or_url(raw, s, fetcher, llm)
    return _resolve_name(raw, s, fetcher, llm)


def _resolve_article_from_path_or_url(raw: str, s: Settings, fetcher: Fetcher, llm: LLM) -> Resolved:
    """本地文件：读成文本后走文章解析分支。"""
    p = Path(raw).expanduser()
    text = p.read_text(encoding="utf-8", errors="replace")
    return _resolve_article(raw, s, fetcher, llm, text_override=text, title_override=p.stem)
