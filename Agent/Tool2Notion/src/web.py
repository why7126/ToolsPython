#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
web.py —— 网页抓取 / 文章正文抽取 / GitHub 实时数据 / 搜索
============================================================

为什么自己写而不直接用 readability：
    本项目的目标环境是"能跑起来就行"，尽量少依赖。这里用一个启发式打分
    算法挑正文容器，对微信公众号（#js_content）、知乎（RichText / Post-RichText）
    这类常见站点做了专门适配，其余站点走通用逻辑。

搜索源优先级：
    TAVILY_API_KEY > SERPER_API_KEY > DuckDuckGo HTML（免 key，可能被墙/降级）
搜索引擎不可用时不报错，只是少一路证据，由 LLM 的自身知识 + 官网抓取兜底。
"""

from __future__ import annotations

import json
import re
import time
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .config import Settings

# ---------------------------------------------------------------------------
# 站点判断
# ---------------------------------------------------------------------------

SITE_RULES = [
    (r"mp\.weixin\.qq\.com", "微信公众号"),
    (r"zhihu\.com", "知乎"),
    (r"juejin\.cn", "掘金"),
    (r"csdn\.net", "CSDN"),
    (r"sspai\.com", "少数派"),
    (r"36kr\.com", "36氪"),
    (r"jianshu\.com", "简书"),
    (r"github\.com", "GitHub"),
    (r"gitee\.com", "Gitee"),
    (r"notion\.so|notion\.com", "Notion"),
]


def detect_site(url: str) -> str:
    for pat, name in SITE_RULES:
        if re.search(pat, url or "", flags=re.I):
            return name
    return "网页"


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

class Fetcher:
    """带 UA / 超时 / 重试 / 编码纠错的最小抓取器。"""

    def __init__(self, settings: Settings):
        self.s = settings
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": settings.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })

    def get(self, url: str, retries: int = 2, timeout: int | None = None) -> requests.Response | None:
        last_err = None
        for attempt in range(retries + 1):
            try:
                resp = self.session.get(url, timeout=timeout or self.s.request_timeout, allow_redirects=True)
                if resp.status_code >= 500 and attempt < retries:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                return resp
            except requests.RequestException as e:
                last_err = e
                if attempt < retries:
                    time.sleep(1.0 * (attempt + 1))
        if self.s.verbose:
            print(f"    · 抓取失败 {url} -> {last_err}")
        return None

    def get_json(self, url: str, headers: dict | None = None) -> dict | None:
        try:
            resp = self.session.get(url, headers=headers or {}, timeout=self.s.request_timeout)
            if resp.status_code == 403 and "rate limit" in resp.text.lower():
                return {"_error": "rate_limited"}
            if resp.status_code == 404:
                return {"_error": "not_found"}
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as e:
            if self.s.verbose:
                print(f"    · JSON 接口失败 {url} -> {e}")
            return None


# ---------------------------------------------------------------------------
# 正文抽取
# ---------------------------------------------------------------------------

_DROP_TAGS = ["script", "style", "noscript", "svg", "nav", "header", "footer",
              "aside", "form", "iframe", "button", "figure"]


def _clean_soup(soup: BeautifulSoup) -> None:
    for tag in soup(_DROP_TAGS):
        tag.decompose()
    for tag in soup.find_all(attrs={"style": re.compile(r"display\s*:\s*none", re.I)}):
        tag.decompose()


def _text_len(el) -> int:
    return len(re.sub(r"\s+", "", el.get_text(" ", strip=True)))


def extract_article(html: str, url: str = "") -> dict:
    """
    从 HTML 里抽出 {title, text, site, author}。

    优先级：
        WeChat #js_content > 知乎 .RichText / .Post-RichText > <article>
        > class/id 含 content|article|post|rich 的最大容器 > body
    """
    soup = BeautifulSoup(html, "html.parser")
    _clean_soup(soup)
    site = detect_site(url)

    # --- 标题 ---
    title = ""
    for sel in [("meta", {"property": "og:title"}), ("meta", {"name": "twitter:title"})]:
        tag = soup.find(sel[0], attrs=sel[1])
        if tag and tag.get("content"):
            title = tag["content"].strip()
            break
    if not title and soup.title:
        title = soup.title.get_text(strip=True)
    if not title:
        h1 = soup.find("h1")
        title = h1.get_text(strip=True) if h1 else ""

    # --- 作者 ---
    author = ""
    for key in ("author", "og:article:author", "article:author"):
        tag = soup.find("meta", attrs={"name": key}) or soup.find("meta", attrs={"property": key})
        if tag and tag.get("content"):
            author = tag["content"].strip()
            break
    if not author:
        el = (soup.find(id=re.compile(r"js_name|author", re.I))
              or soup.find(class_=re.compile(r"author|nickname", re.I)))
        if el:
            author = el.get_text(strip=True)[:40]

    # --- 正文容器 ---
    container = None
    for finder in (
        lambda: soup.find(id="js_content"),                      # 微信公众号
        lambda: soup.find("div", class_=re.compile(r"Post-RichText|RichText|ArticleItem")),  # 知乎
        lambda: soup.find("article"),
        lambda: soup.find("div", id=re.compile(r"article|content|post", re.I)),
    ):
        el = finder()
        if el and _text_len(el) > 200:
            container = el
            break

    if container is None:
        # 通用启发式：在 div 里找"文字最多且子节点不太碎"的那个
        best, best_score = None, 0
        for div in soup.find_all("div"):
            length = _text_len(div)
            if length < 300:
                continue
            depth = len(div.find_all(recursive=False))
            # 文字多、直接子节点少 → 更可能是正文容器
            score = length - depth * 30
            if score > best_score:
                best, best_score = div, score
        container = best or soup.body or soup

    # --- 去掉正文里的噪音节点 ---
    for junk in container.find_all(class_=re.compile(
            r"comment|related|recommend|footer|advert|reward|qrcode|toolbar|share", re.I)):
        junk.decompose()
    for junk in container.find_all(["a"], attrs={"href": re.compile(r"javascript:", re.I)}):
        junk.decompose()

    # --- 转成带轻量结构标记的文本 ---
    lines: list[str] = []
    for el in container.find_all(["h1", "h2", "h3", "h4", "p", "li", "blockquote", "pre", "td"]):
        text = el.get_text(" ", strip=True)
        if not text or len(text) < 2:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            lines.append(f"{'#' * int(el.name[1])} {text}")
        elif el.name == "li":
            lines.append(f"- {text}")
        elif el.name == "blockquote":
            lines.append(f"> {text}")
        else:
            lines.append(text)

    if not lines:
        text = container.get_text("\n", strip=True)
    else:
        # 去连续重复行
        deduped: list[str] = []
        for ln in lines:
            if not deduped or deduped[-1] != ln:
                deduped.append(ln)
        text = "\n".join(deduped)

    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return {"title": title, "text": text, "site": site, "author": author, "url": url}


# ---------------------------------------------------------------------------
# GitHub 实时数据
# ---------------------------------------------------------------------------

def github_repo_info(fetcher: Fetcher, owner: str, repo: str) -> dict | None:
    """调用 GitHub 官方 API 拿仓库实时信息（星数必须实时，不能凭记忆）。"""
    data = fetcher.get_json(
        f"https://api.github.com/repos/{owner}/{repo}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": fetcher.s.user_agent},
    )
    if not data or data.get("_error"):
        return None
    return {
        "full_name": data.get("full_name"),
        "html_url": data.get("html_url"),
        "description": data.get("description") or "",
        "homepage": data.get("homepage") or "",
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "open_issues": data.get("open_issues_count"),
        "watchers": data.get("subscribers_count"),
        "language": data.get("language") or "",
        "license": ((data.get("license") or {}).get("spdx_id") or (data.get("license") or {}).get("name") or ""),
        "topics": data.get("topics") or [],
        "owner_type": (data.get("owner") or {}).get("type") or "",
        "owner_login": (data.get("owner") or {}).get("login") or "",
        "pushed_at": data.get("pushed_at") or "",
        "created_at": data.get("created_at") or "",
        "archived": bool(data.get("archived")),
        "fetched_at": time.strftime("%Y-%m-%d %H:%M"),
    }


def format_stars(stars: int | None, fetched_at: str = "") -> str:
    """
    星数格式化。

    刻意写成「精确值在前、约数在后」："约 9.0 万" 看着舒服，但「GitHub星数」在 Notion 里是
    number 列，写入时要靠正则从字符串里抓数字。精确值放最前面，抓到的才是 90402
    而不是四舍五入后的 90000。
    """
    if stars is None:
        return ""
    stamp = f"截至 {fetched_at} API 数据" if fetched_at else "截至采集时 API 数据"
    if stars >= 10000:
        return f"{stars}（约 {stars / 10000:.1f} 万，{stamp}）"
    return f"{stars}（{stamp}）"


# ---------------------------------------------------------------------------
# 搜索
# ---------------------------------------------------------------------------

def web_search(fetcher: Fetcher, query: str, max_results: int = 6) -> list[dict]:
    """
    搜索。返回 [{"title","url","snippet"}]。
    三路降级：Tavily -> Serper -> DuckDuckGo HTML。全失败返回空列表。
    """
    if not fetcher.s.search_enabled:
        return []

    if fetcher.s.tavily_api_key:
        try:
            resp = requests.post(
                "https://api.tavily.com/search",
                json={"api_key": fetcher.s.tavily_api_key, "query": query,
                      "max_results": max_results, "search_depth": "basic"},
                timeout=fetcher.s.request_timeout,
            )
            if resp.status_code == 200:
                return [{"title": r.get("title", ""), "url": r.get("url", ""),
                         "snippet": r.get("content", "")}
                        for r in resp.json().get("results", [])][:max_results]
        except (requests.RequestException, ValueError):
            pass

    if fetcher.s.serper_api_key:
        try:
            resp = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": fetcher.s.serper_api_key, "Content-Type": "application/json"},
                json={"q": query, "num": max_results},
                timeout=fetcher.s.request_timeout,
            )
            if resp.status_code == 200:
                return [{"title": r.get("title", ""), "url": r.get("link", ""),
                         "snippet": r.get("snippet", "")}
                        for r in resp.json().get("organic", [])][:max_results]
        except (requests.RequestException, ValueError):
            pass

    return _duckduckgo_search(fetcher, query, max_results)


def _duckduckgo_search(fetcher: Fetcher, query: str, max_results: int) -> list[dict]:
    """DuckDuckGo HTML 端点（免 key）。被墙时静默返回空列表。"""
    for endpoint, method in (
        (f"https://html.duckduckgo.com/html/?q={quote_plus(query)}", "get"),
        ("https://lite.duckduckgo.com/lite/", "post"),
    ):
        try:
            if method == "get":
                resp = fetcher.session.get(endpoint, timeout=fetcher.s.request_timeout)
            else:
                resp = fetcher.session.post(endpoint, data={"q": query},
                                            timeout=fetcher.s.request_timeout)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            out: list[dict] = []
            for a in soup.select("a.result__a, a.result-link"):
                href = a.get("href", "")
                if "duckduckgo.com/y.js" in href or not href.startswith("http"):
                    continue
                parent = a.find_parent(["div", "tr"])
                snippet = ""
                if parent:
                    sn = parent.select_one(".result__snippet, .result-snippet")
                    snippet = sn.get_text(" ", strip=True) if sn else parent.get_text(" ", strip=True)[:200]
                out.append({"title": a.get_text(" ", strip=True), "url": href, "snippet": snippet})
                if len(out) >= max_results:
                    break
            if out:
                return out
        except requests.RequestException:
            continue
    return []


# ---------------------------------------------------------------------------
# 站点探测：找官网 / 文档 / 仓库
# ---------------------------------------------------------------------------

def guess_candidate_urls(tool_name: str) -> list[str]:
    """没有搜到官网时，按常识猜几个高频域名（只用于探测，不当作证据）。"""
    slug = re.sub(r"[^a-z0-9]+", "", (tool_name or "").lower())
    if not slug:
        return []
    return [
        f"https://{slug}.com",
        f"https://{slug}.ai",
        f"https://{slug}.io",
        f"https://www.{slug}.com",
    ]


def normalize_url(url: str) -> str:
    """去掉 utm 等跟踪参数，并补全相对协议。"""
    if not url:
        return ""
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    try:
        p = urlparse(url)
        if not p.scheme:
            return url
        keep = [kv for kv in (p.query or "").split("&")
                if kv and not re.match(r"^(utm_|from|spm|share|scene|src|ref)", kv, re.I)]
        query = "&".join(keep)
        return p._replace(query=query, fragment="").geturl()
    except ValueError:
        return url


def same_domain(a: str, b: str) -> bool:
    try:
        return urlparse(a).netloc.lower().replace("www.", "") == \
               urlparse(b).netloc.lower().replace("www.", "")
    except ValueError:
        return False


def absolutize(base: str, href: str) -> str:
    try:
        return urljoin(base, href or "")
    except ValueError:
        return href or ""


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
