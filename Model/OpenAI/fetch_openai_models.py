#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取 OpenAI 开发者官网（developers.openai.com）的模型信息。

数据来源
  1. 模型列表页  https://developers.openai.com/api/docs/models/all      -> 发现全部模型、是否已弃用
  2. 模型详情页  https://developers.openai.com/api/docs/models/<id>.md  -> 参数 / 价格 / 接口 / 特性 / 工具
  3. 价格页      https://developers.openai.com/api/docs/pricing.md      -> 补全详情页没有的价格（Standard 档）
  4. 更新日志    https://developers.openai.com/api/docs/changelog.md    -> 发布日期的兜底来源

依赖
  pip install requests beautifulsoup4

用法
  python fetch_openai_models.py                      # 抓取全部模型，输出到 ./openai_models/
  python fetch_openai_models.py --only gpt-6.1-sol,gpt-image-2
  python fetch_openai_models.py --exclude-deprecated # 跳过已弃用模型
  python fetch_openai_models.py --icon og            # 图标改用每个页面的 og:image
  python fetch_openai_models.py --out ./data --workers 6

输出
  <out>/models.csv                汇总所有模型的表格（列表用 "; " 连接）
  <out>/<模型名>/icon.<ext>       模型图标
  <out>/<模型名>/<模型名>.md      详情页 Markdown 原文
  <out>/<模型名>/<模型名>.json    该模型的完整结构化数据（22 项字段）

说明
  * 页面上没有的信息一律留空（None / ""），不会猜测；价格缺失填 "-"。
  * 价格支持多种计价单位（$/M tokens、$/分钟、$/张、$/秒 ...）：pricing 为每个模态的主价格，
    pricing_all 为全部条目（含规格标签）。详见同目录 README.md。
  * 发布日期来源见字段 release_date_source：snapshot（快照名中的日期）、
    changelog（更新日志里最早提到该模型的日期，近似值）、空（未找到）。
"""
from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://developers.openai.com"
LIST_URL = f"{BASE}/api/docs/models/all"
LLMS_URL = f"{BASE}/llms.txt"
CHANGELOG_URL = f"{BASE}/api/docs/changelog.md"
PRICING_URL = f"{BASE}/api/docs/pricing.md"
LOGO_URL = f"{BASE}/OpenAI_Developers.svg"
VENDOR = "OpenAI"
UA = "Mozilla/5.0 (compatible; openai-model-info-fetcher/1.0)"

MODEL_HREF = re.compile(
    r"^(?:https://developers\.openai\.com)?/api/docs/models/([A-Za-z0-9][A-Za-z0-9._-]*)/?(?:[?#].*)?$"
)
SKIP_SLUGS = {"all", "compare"}
KNOWN_GROUPS = {
    "open-weight models": "Open-weight Models",
    "openai daybreak": "Cybersecurity Models",
    "life sciences": "Life Sciences Models",
}

MODALITY_LABELS = {
    "text": "Text（文本）",
    "image": "Image（图片）",
    "audio": "Audio（音频）",
    "video": "Video（视频）",
    "file": "File（文件）",
    "pdf": "File（文件）",
}
PRICE_MODALITIES = ("text", "image", "audio", "video")
PRICE_FIELDS = ("input", "output", "cache_read", "cache_write", "cache_storage")


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    retry = Retry(
        total=4,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    return s


def http_get(session: requests.Session, url: str, **kw) -> requests.Response:
    r = session.get(url, timeout=30, **kw)
    r.raise_for_status()
    return r


# ----------------------------------------------------------------------------
# 发现模型
# ----------------------------------------------------------------------------
def discover_models(session: requests.Session) -> dict[str, dict]:
    """返回 {slug: {"deprecated": bool, "group": str}}，保持页面顺序。"""
    found: dict[str, dict] = {}

    try:
        html = http_get(session, LIST_URL).text
        soup = BeautifulSoup(html, "html.parser")
        group = ""
        for el in soup.find_all(["h1", "h2", "h3", "h4", "a"]):
            if el.name != "a":
                text = el.get_text(" ", strip=True)
                if text:
                    group = text
                continue
            m = MODEL_HREF.match(el.get("href", ""))
            if not m or m.group(1) in SKIP_SLUGS:
                continue
            slug = m.group(1)
            info = found.setdefault(slug, {"deprecated": False, "group": ""})
            if "deprecated" in el.get_text(" ", strip=True).lower():
                info["deprecated"] = True
            if not info["group"] and group.lower() in KNOWN_GROUPS:
                info["group"] = KNOWN_GROUPS[group.lower()]
    except requests.RequestException as e:
        print(f"[warn] 列表页获取失败：{e}", file=sys.stderr)

    # 兜底/补充：llms.txt 中列出的模型页面
    try:
        txt = http_get(session, LLMS_URL).text
        for slug in re.findall(
            r"/api/docs/models/([A-Za-z0-9][A-Za-z0-9._-]*?)(?:\.md)?(?=[)\s\"'<>]|$)", txt
        ):
            if slug not in SKIP_SLUGS:
                found.setdefault(slug, {"deprecated": False, "group": ""})
    except requests.RequestException as e:
        print(f"[warn] llms.txt 获取失败：{e}", file=sys.stderr)

    return found


# ----------------------------------------------------------------------------
# 解析工具
# ----------------------------------------------------------------------------
def clean_md(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)  # [text](url) -> text
    return re.sub(r"[ \t]+", " ", s).strip()


def to_int(s: str | None) -> int | None:
    if not s:
        return None
    m = re.fullmatch(r"\s*([\d,]*\.?\d+)\s*([KkMm])?\s*", s)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    mult = {"k": 1_000, "m": 1_000_000}.get((m.group(2) or "").lower(), 1)
    return int(round(v * mult))


def norm_date(s: str | None) -> str | None:
    """返回 YYYY-MM-DD；只有年月时日取 01。"""
    if not s:
        return None
    s = s.strip().replace("Sept", "Sep")
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d", "%b %Y", "%B %Y"):
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def split_h2(md: str) -> tuple[str, dict[str, str]]:
    parts = re.split(r"^##\s+(.+?)\s*$", md, flags=re.M)
    return parts[0], {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def split_h3(text: str) -> dict[str, str]:
    parts = re.split(r"^###\s+(.+?)\s*$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def bullets(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^\s*[-*]\s+(.+?)\s*$", text, re.M)]


def parse_table(text: str) -> tuple[list[str], list[list[str]]]:
    header: list[str] = []
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("`").strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if not header:
            header = cells
        else:
            rows.append(cells)
    return header, rows


def parse_price(s: str) -> float | str:
    m = re.search(r"\$?\s*([\d,]*\.?\d+)", s or "")
    return float(m.group(1).replace(",", "")) if m else "-"


def metric_key(name: str) -> str | None:
    n = name.lower()
    if "storage" in n:
        return "cache_storage"
    if "cache" in n and "write" in n:
        return "cache_write"
    if "cached" in n or "cache read" in n or "cache hit" in n:
        return "cache_read"
    if n.startswith("input"):
        return "input"
    if n.startswith("output"):
        return "output"
    return None


def empty_price() -> dict:
    return {"unit": "-", **{k: "-" for k in PRICE_FIELDS}}


def modality_labels(keys: list[str]) -> list[str]:
    out: list[str] = []
    for k in keys:
        label = MODALITY_LABELS.get(k.lower(), k.capitalize())
        if label not in out:
            out.append(label)
    return out


# ----------------------------------------------------------------------------
# 系列 / 类型推断
# ----------------------------------------------------------------------------
def infer_series(model_id: str, display_name: str) -> str:
    i = model_id.lower()
    rules = [
        (r"^gpt-oss-", lambda m: "gpt-oss"),
        (r"^gpt-(realtime|audio|live|image|transcribe)", lambda m: f"GPT-{m.group(1).capitalize()}"),
        (r"^gpt-4o-(mini-)?(tts|transcribe)", lambda m: "GPT-4o"),
        (r"^gpt-(\d+(?:\.\d+)?o?)(?=-|$)", lambda m: f"GPT-{m.group(1)}"),
        (r"^(o\d+)(?=-|$)", lambda m: m.group(1)),
        (r"^text-embedding-(ada|\d+)", lambda m: f"text-embedding-{m.group(1)}"),
        (r"^(?:omni|text)-moderation", lambda m: "moderation"),
        (r"^whisper", lambda m: "Whisper"),
        (r"^tts-", lambda m: "TTS"),
        (r"^chatgpt-", lambda m: "ChatGPT"),
        (r"^chat-latest", lambda m: "ChatGPT"),
        (r"^codex-", lambda m: "Codex"),
        (r"^computer-use", lambda m: "Computer Use"),
    ]
    for pat, fn in rules:
        m = re.match(pat, i)
        if m:
            return fn(m)
    return display_name or model_id


def infer_types(d: dict, group_type: str) -> list[str]:
    ep = set(d["endpoints"])
    out_keys = {k.lower() for k in d["_output_keys"]}
    mid = d["model_name"].lower()
    types: list[str] = []

    def add(t: str) -> None:
        if t not in types:
            types.append(t)

    if d["_reasoning"]:
        add("Reasoning Models")
    if ep & {"Chat Completions", "Responses"} and "text" in out_keys:
        add("Chat Models")
    if ep & {"Realtime", "Live", "Realtime translation"}:
        add("Realtime Models")
    if ep & {"Image generation", "Image edit"} or "image" in out_keys:
        add("Image Generation Models")
    if "Speech generation" in ep:
        add("Text-to-Speech Models")
    if ep & {"Transcription", "Translation", "Realtime transcription"}:
        add("Speech-to-Text Models")
    if "Embeddings" in ep:
        add("Embedding Models")
    if "Moderation" in ep:
        add("Moderation Models")
    if "audio" in out_keys and "Chat Completions" in ep:
        add("Audio Models")
    if "Completions (legacy)" in ep and "Chat Completions" not in ep:
        add("Completion Models")
    if "codex" in mid:
        add("Coding Models")
    if "deep-research" in mid:
        add("Deep Research Models")
    if group_type:
        add(group_type)
    return types or ["Other"]


# ----------------------------------------------------------------------------
# 详情页解析
# ----------------------------------------------------------------------------
def parse_detail(md: str, slug: str, meta: dict) -> dict:
    h1 = re.search(r"^#\s+(.+?)\s*$", md, re.M)
    display_name = clean_md(h1.group(1)) if h1 else slug
    tagline_m = re.search(r"^>\s+(?!For the complete)(.+?)\s*$", md, re.M)
    tagline = clean_md(tagline_m.group(1)) if tagline_m else ""
    id_m = re.search(r"Model ID:\s*`([^`]+)`", md)
    model_id = id_m.group(1) if id_m else slug

    intro, secs = split_h2(md)

    # 描述：Model ID 之后、第一个 "##" 之前的正文
    body = intro.split(id_m.group(0), 1)[1] if id_m else intro
    paragraphs = [clean_md(p) for p in re.split(r"\n\s*\n", body) if clean_md(p)]
    paragraphs = [p for p in paragraphs if not p.startswith(">")]
    description = "\n\n".join(paragraphs) or tagline

    efforts: list[str] = []
    em = re.search(r"reasoning\.effort`?\s+supports\s+(.+?)\.\s", intro + " ", re.S)
    if em:
        efforts = re.findall(r"`([^`]+)`", em.group(1))

    # Model details
    details = bullets(secs.get("Model details", ""))
    info = {
        "snapshot": None, "in": [], "out": [], "ctx": None, "max_in": None,
        "max_out": None, "max_cot": None, "cutoff_raw": None, "reasoning": False,
    }
    for b in details:
        low = b.lower()
        if low.startswith("default snapshot"):
            info["snapshot"] = (re.search(r"`([^`]+)`", b) or re.search(r":\s*(.+)", b)).group(1).strip()
        elif low.startswith("input modalities"):
            info["in"] = [x.strip() for x in b.split(":", 1)[1].split(",") if x.strip()]
        elif low.startswith("output modalities"):
            info["out"] = [x.strip() for x in b.split(":", 1)[1].split(",") if x.strip()]
        elif low.startswith("maximum input tokens"):
            info["max_in"] = to_int(b.split(":", 1)[1])
        elif re.search(r"context window", low):
            info["ctx"] = to_int(re.match(r"\s*([\d,]*\.?\d+\s*(?:[KkMm]\b)?)", b).group(1))
        elif re.search(r"reasoning tokens", low) and re.match(r"\s*[\d,.]", b):
            info["max_cot"] = to_int(re.match(r"\s*([\d,]*\.?\d+\s*(?:[KkMm]\b)?)", b).group(1))
        elif re.search(r"max(imum)? output tokens", low):
            info["max_out"] = to_int(re.match(r"\s*([\d,]*\.?\d+\s*(?:[KkMm]\b)?)", b).group(1))
        elif "knowledge cutoff" in low:
            info["cutoff_raw"] = re.sub(r"\s*knowledge cutoff.*", "", b, flags=re.I).strip()
        elif "reasoning token support" in low:
            info["reasoning"] = True

    # 价格（支持 $/M tokens、$/分钟、$/张 等多种计价单位）
    price_entries: list[dict] = []
    price_extra: list[dict] = []
    pricing_sec = secs.get("Pricing", "")
    sections: dict[str, str] = {}
    pre = re.split(r"^###\s", pricing_sec, maxsplit=1, flags=re.M)[0]
    if "|" in pre:
        sections["Pricing"] = pre
    sections.update(split_h3(pricing_sec))
    for sub_name, sub_body in sections.items():
        header, rows = parse_table(sub_body)
        if not header:
            continue
        default_mod = modality_from_text(sub_name, "text")
        if header[0].strip().lower() == "metric":
            for e in metric_table_entries(rows, default_mod):
                add_entry(price_entries, e)
            continue
        pairs, unp = rows_to_entries(header, rows, default_mod, sub_name)
        for _, e in pairs:
            add_entry(price_entries, e)
        price_extra += [{"section": sub_name, **u} for u in unp]
    prices = build_primary(price_entries)
    price_notes = bullets(pricing_sec)

    # 接口
    endpoints: list[str] = []
    _, rows = parse_table(secs.get("Endpoints", ""))
    for r in rows:
        if len(r) >= 3 and r[2].strip().lower() == "supported":
            endpoints.append(r[0])

    features = bullets(secs.get("Supported features", ""))
    unsupported = bullets(secs.get("Unsupported features", ""))
    tools = bullets(secs.get("Supported tools", ""))
    snapshots = [s.strip("`") for s in bullets(secs.get("Snapshots", ""))]

    d = {
        "model_name": model_id,
        "display_name": display_name,
        "vendor": VENDOR,
        "homepage": f"{BASE}/api/docs/models/{slug}",
        "series": infer_series(model_id, display_name),
        "description": description,
        "tagline": tagline,
        "input_modalities": modality_labels(info["in"]),
        "output_modalities": modality_labels(info["out"]),
        "context_length": info["ctx"],
        "max_input_tokens": info["max_in"],
        "max_output_tokens": info["max_out"],
        "max_reasoning_tokens": info["max_cot"],
        "knowledge_cutoff": norm_date(info["cutoff_raw"]),
        "endpoints": endpoints,
        "features": features,
        "unsupported_features": unsupported,
        "reasoning_efforts": efforts,
        "tools": tools,
        "default_snapshot": info["snapshot"],
        "snapshots": snapshots,
        "release_date": None,
        "release_date_source": "",
        "pricing": prices,
        "pricing_all": price_entries,
        "pricing_source": "",
        "pricing_notes": price_notes,
        "pricing_unparsed": price_extra,
        "deprecated": bool(meta.get("deprecated")),
        "icon_url": None,
        "icon_file": None,
        # 内部字段（推断类型用），写文件前删除
        "_output_keys": info["out"],
        "_reasoning": info["reasoning"] or bool(efforts),
    }
    d["model_types"] = infer_types(d, meta.get("group", ""))

    # 发布日期：快照名里的日期（取最早）
    dates = []
    for s in snapshots + ([info["snapshot"]] if info["snapshot"] else []):
        m = re.search(r"-(\d{4}-\d{2}-\d{2})$", s or "")
        if m:
            dates.append(m.group(1))
    if dates:
        d["release_date"], d["release_date_source"] = min(dates), "snapshot"
    return d


# ----------------------------------------------------------------------------
# 发布日期兜底：更新日志
# ----------------------------------------------------------------------------
DATE_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2})|((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2},? \d{4})"
)


def changelog_first_mentions(md: str, ids: list[str]) -> dict[str, str]:
    pats = {i: re.compile(r"(?<![\w.-])" + re.escape(i) + r"(?![\w-])(?!\.\w)") for i in ids}
    result: dict[str, str] = {}
    current: str | None = None
    for line in md.splitlines():
        if line.lstrip().startswith("#"):
            m = DATE_RE.search(line)
            if m:
                current = norm_date((m.group(1) or m.group(2)).replace(".", "").replace(",", ",")) or current
                if m.group(2):
                    current = norm_date(re.sub(r"\.", "", m.group(2))) or current
        if not current:
            continue
        for i, p in pats.items():
            if p.search(line) and (i not in result or current < result[i]):
                result[i] = current
    return result


# ----------------------------------------------------------------------------
# 图标
# ----------------------------------------------------------------------------
def fetch_image(session: requests.Session, url: str) -> tuple[bytes, str] | None:
    """下载图片，返回 (字节, 扩展名)。"""
    try:
        r = http_get(session, url)
    except requests.RequestException as e:
        print(f"[warn] 图标下载失败 {url}: {e}", file=sys.stderr)
        return None
    ext = Path(urlparse(url).path).suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".ico"}:
        ct = r.headers.get("Content-Type", "")
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/svg+xml": ".svg",
               "image/webp": ".webp", "image/gif": ".gif"}.get(ct.split(";")[0], ".png")
    return r.content, ext


# ----------------------------------------------------------------------------
# 价格：支持多种计价单位（$/M tokens、$/分钟、$/张、$/秒、$/M 字符 ...）
#
# 每个价格条目（entry）= 一个 (模态, 计价单位, 规格标签) 组合：
#   {"modality": "image", "unit": "$/张", "label": "high · 1024x1024",
#    "input": "-", "output": 0.167, "cache_read": "-", "cache_write": "-", "cache_storage": "-"}
# 全部条目放在 pricing_all；pricing 是每个模态挑出的一个主价格（优先 $/M tokens），
# 方便直接对应 CSV 的 19~22 项。
# ----------------------------------------------------------------------------
UNIT_NOUNS = [
    (r"gb[\s-]*days?", "GB·天"),
    (r"tokens?|tok", "tokens"),
    (r"images?|img|pictures?|photos?", "张"),
    (r"minutes?|mins?", "分钟"),
    (r"seconds?|secs?", "秒"),
    (r"hours?|hrs?", "小时"),
    (r"characters?|chars?", "字符"),
    (r"videos?|clips?", "个视频"),
    (r"calls?|invocations?", "次调用"),
    (r"requests?", "次请求"),
    (r"quer(?:y|ies)", "次查询"),
    (r"sessions?", "个会话"),
    (r"containers?", "个容器"),
    (r"gb", "GB"),
]
UNIT_FIND = re.compile(
    r"(?:/|\bper\b)\s*((?:\d[\d,.]*\s*[kmb]?\s*)?[a-z]+(?:\s+[a-z]+)?)", re.I
)
MOD_KEYWORDS = [
    ("audio", r"audio|speech|transcri|whisper|tts|voice"),
    ("video", r"video|sora"),
    ("image", r"image|picture|vision|dall"),
    ("text", r"text|embedding|moderation|token"),
]
GENERATION_UNITS = ("$/张", "$/个视频")  # 按张/按视频计价且没标明输入输出时，视为输出价格
GENERIC_PRICE_HEADER = re.compile(r"price|cost|\$|\bper\b|/")


def _find_noun(t: str) -> tuple[str, int, int] | None:
    t = re.sub(r"\b(\d*)\s*([kmb])tok\b", r"\1\2 tokens", t)
    for pat, zh in UNIT_NOUNS:
        m = re.search(rf"\b(?:{pat})\b", t)
        if m:
            return zh, m.start(), m.end()
    return None


def find_unit(text: str | None) -> str | None:
    """从 "$0.04 / image"、"Price (per minute)"、"$10 per 1M tokens" 里找计价单位文本。"""
    for m in UNIT_FIND.finditer(text or ""):
        cand = m.group(1)
        if _find_noun(cand.lower()):
            return cand
    return None


def normalize_unit(text: str | None, default: str = "1M tokens") -> str:
    """"1M tokens"->"$/M tokens"；"image"->"$/张"；"minute"->"$/分钟"；"1K calls"->"$/1K次调用"。"""
    t = (text or "").strip() or default
    t = t.lower().replace("$", " ").replace("/", " ")
    t = re.sub(r"\bper\b", " ", t)
    t = re.sub(r"\b(\d*)\s*([kmb])tok\b", r"\1\2 tokens", t)
    t = re.sub(r"\s+", " ", t).strip()
    hit = _find_noun(t)
    if not hit:
        return f"$/{t}" if t else "-"
    noun, start, _ = hit
    cm = re.search(r"(\d[\d,]*(?:\.\d+)?)?\s*([kmb])?$", t[:start].strip())
    mult = {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}
    value = (float(cm.group(1).replace(",", "")) if cm and cm.group(1) else 1) * mult[
        (cm.group(2) or "") if cm else ""
    ]
    if value == 1:
        disp = ""
    elif value >= 1e9 and value % 1e9 == 0:
        disp = f"{value / 1e9:g}B"
    elif value >= 1e6 and value % 1e6 == 0:
        disp = f"{value / 1e6:g}M"
    elif value >= 1e3 and value % 1e3 == 0:
        disp = f"{value / 1e3:g}K"
    else:
        disp = f"{value:g}"
    if noun == "tokens":
        if disp in ("1M", "1K", "1B"):
            disp = disp[1:]
        return f"$/{disp} tokens" if disp else "$/token"
    return f"$/{disp}{noun}"


def modality_from_text(s: str | None, default: str = "text") -> str:
    s = (s or "").lower()
    for mod, pat in MOD_KEYWORDS:
        if re.search(pat, s):
            return mod
    return default


def price_col_key(header: str) -> str | None:
    n = header.lower()
    if "long" in n:  # 只取 short context / 默认档，忽略 long context 列
        return None
    if "storage" in n:
        return "cache_storage"
    if "cache" in n and "write" in n:
        return "cache_write"
    if "cached" in n or ("cache" in n and ("read" in n or "hit" in n)):
        return "cache_read"
    if "input" in n:
        return "input"
    if "output" in n:
        return "output"
    return None


def new_entry(mod: str, unit: str, label: str = "") -> dict:
    return {"modality": mod, "unit": unit, "label": label, **{k: "-" for k in PRICE_FIELDS}}


def add_entry(store: list[dict], e: dict) -> None:
    """同 (模态, 单位, 标签) 的条目合并，只补全缺失的字段。"""
    for x in store:
        if (x["modality"], x["unit"], x["label"]) == (e["modality"], e["unit"], e["label"]):
            for k in PRICE_FIELDS:
                if x[k] == "-" and e[k] != "-":
                    x[k] = e[k]
            return
    store.append(copy.deepcopy(e))


def build_primary(entries: list[dict]) -> dict:
    """每个模态挑一个主价格：优先无标签的 $/M tokens，其次其他 tokens 单位，最后第一条。"""
    out: dict = {}
    for mod in PRICE_MODALITIES:
        cand = [e for e in entries if e["modality"] == mod]
        if not cand:
            out[mod] = empty_price()
            continue
        pick = (
            next((e for e in cand if e["unit"] == "$/M tokens" and not e["label"]), None)
            or next((e for e in cand if e["unit"].endswith("tokens") and not e["label"]), None)
            or cand[0]
        )
        out[mod] = {"unit": pick["unit"], **{k: pick[k] for k in PRICE_FIELDS}}
    return out


def metric_table_entries(rows: list[list[str]], mod: str) -> list[dict]:
    """详情页 | Metric | Price | Unit | 形式的表格。无法归到输入/输出/缓存的指标作为带标签的条目保留。"""
    entries: dict[tuple, dict] = {}
    for r in rows:
        if len(r) < 2:
            continue
        metric = clean_md(r[0])
        v = parse_price(r[1])
        if v == "-":
            continue
        unit = normalize_unit((r[2] if len(r) >= 3 and r[2].strip() else None) or find_unit(r[1]))
        key, label = metric_key(metric), ""
        if key is None:
            label = metric
            key = "output" if unit in GENERATION_UNITS else "input"
        e = entries.setdefault((unit, label), new_entry(mod, unit, label))
        e[key] = v
    return list(entries.values())


def rows_to_entries(
    header: list[str], rows: list[list[str]], default_mod: str = "text", hint: str = ""
) -> tuple[list[tuple[str | None, dict]], list[dict]]:
    """通用表格 -> [(模型ID或None, 条目)]。
    * 有 Model 列则按模型归属（空单元格沿用上一行模型）
    * 有 Modality / Category 列则据此判定模态，否则用 default_mod
    * 价格列：表头含 input/output/cached... 的，或表头像价格（price/cost/per..），或 ≥50% 单元格含 $ 的
    * 单位：单元格里的 "/ image" > 表头里的 "per minute" > hint > 默认 1M tokens
    * 其余列（质量、尺寸、类别等）拼成规格标签；矩阵表的列名也进标签
    """
    hl = [h.lower() for h in header]
    model_idx = next((k for k, h in enumerate(hl) if "model" in h and "categ" not in h), None)
    mod_idx = next((k for k, h in enumerate(hl) if h == "modality"), None)
    cat_idx = next((k for k, h in enumerate(hl) if "categ" in h), None)
    skip = {i for i in (model_idx, mod_idx) if i is not None}

    cols: dict[int, str | None] = {}
    for k, h in enumerate(header):
        if k in skip or "long" in hl[k]:
            continue
        key = price_col_key(h)
        cells = [r[k] for r in rows if k < len(r)]
        dollar_share = sum("$" in c for c in cells) / max(1, len(cells))
        if key or GENERIC_PRICE_HEADER.search(hl[k]) or dollar_share >= 0.5:
            cols[k] = key
    label_cols = [k for k in range(len(header)) if k not in skip and k not in cols and "long" not in hl[k]]
    hint_unit = find_unit(hint)

    out: list[tuple[str | None, dict]] = []
    unparsed: list[dict] = []
    last_model: str | None = None
    for r in rows:
        if model_idx is not None and model_idx < len(r):
            cell = clean_md(r[model_idx]).strip("` ")
            if re.fullmatch(r"[A-Za-z0-9][\w.\-]*", cell):
                last_model = cell
        model = last_model if model_idx is not None else None
        if model_idx is not None and not model:
            continue
        if mod_idx is not None and mod_idx < len(r) and r[mod_idx].strip():
            mod = modality_from_text(r[mod_idx], default_mod)
        elif cat_idx is not None and cat_idx < len(r):
            mod = modality_from_text(r[cat_idx], default_mod)
        else:
            mod = default_mod
        base_label = " · ".join(
            clean_md(r[k]) for k in label_cols
            if k < len(r) and r[k].strip() not in ("", "—", "-", "–")
        )
        row_entries: dict[tuple, dict] = {}
        for k, key in cols.items():
            if k >= len(r):
                continue
            v = parse_price(r[k])
            if v == "-":
                continue
            explicit = find_unit(r[k]) or find_unit(header[k]) or hint_unit
            col_label = ""
            if key is None and price_col_key(header[k]) is None and not GENERIC_PRICE_HEADER.search(hl[k]):
                col_label = clean_md(header[k])  # 矩阵表：列名（如 1024x1024）是规格
                if not explicit and mod == "image":
                    explicit = "image"  # 质量 x 尺寸的矩阵价格表按张计价
            unit = normalize_unit(explicit)
            label = " · ".join(x for x in (base_label, col_label) if x)
            if key is None:
                key = "output" if unit in GENERATION_UNITS else "input"
            e = row_entries.setdefault((unit, label), new_entry(mod, unit, label))
            e[key] = v
        if row_entries:
            out += [(model, e) for e in row_entries.values()]
        elif any("$" in c for c in r):
            unparsed.append({"model": model, "row": r})
    return out, unparsed


# ----------------------------------------------------------------------------
# 价格页（pricing）：用于补全详情页里没有的价格（如图片生成、转写、语音）
# ----------------------------------------------------------------------------
TIER_WORDS = ("standard", "batch", "flex", "priority", "ultrafast", "fast")


def parse_pricing_page(md: str) -> tuple[dict[str, list[dict]], list[dict]]:
    """解析价格页 Standard 档表格，返回 ({model_id: [条目...]}, 未能解析的行)。"""
    result: dict[str, list[dict]] = {}
    unparsed: list[dict] = []
    stack: dict[int, str] = {}
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        hm = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if hm:
            level = len(hm.group(1))
            stack = {k: v for k, v in stack.items() if k < level}
            stack[level] = clean_md(hm.group(2))
            i += 1
            continue
        if not line.lstrip().startswith("|"):
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            j += 1
        block = "\n".join(lines[i:j])
        i = j

        tier = None
        for lvl in sorted(stack, reverse=True):
            low = stack[lvl].lower()
            if any(w in low for w in TIER_WORDS):
                tier = low
                break
        if tier is not None and "standard" not in tier:
            continue

        header, rows = parse_table(block)
        if not header:
            continue
        default_mod = "text"
        for lvl in sorted(stack, reverse=True):
            m = modality_from_text(stack[lvl], "")
            if m:
                default_mod = m
                break
        pairs, unp = rows_to_entries(header, rows, default_mod, " ".join(stack.values()))
        for model, e in pairs:
            if model:
                add_entry(result.setdefault(model, []), e)
        unparsed += unp
    return result, unparsed


def merge_pricing(rec: dict, page_prices: dict[str, list[dict]]) -> None:
    """详情页没有价格的模态，用价格页补全；之后重新挑选主价格。"""
    entries = rec["pricing_all"]
    had = bool(entries)
    have_mods = {e["modality"] for e in entries}
    filled = False
    for e in page_prices.get(rec["model_name"], []):
        if e["modality"] not in have_mods:
            add_entry(entries, e)
            filled = True
    rec["pricing"] = build_primary(entries)
    rec["pricing_source"] = (
        "model_page+pricing_page" if had and filled else
        "pricing_page" if filled else
        "model_page" if had else ""
    )


def og_image_url(session: requests.Session, page_url: str) -> str | None:
    try:
        soup = BeautifulSoup(http_get(session, page_url).text, "html.parser")
    except requests.RequestException:
        return None
    tag = soup.find("meta", attrs={"property": "og:image"}) or soup.find(
        "meta", attrs={"name": "twitter:image"}
    )
    return tag.get("content") if tag and tag.get("content") else None


# ----------------------------------------------------------------------------
# 输出
# ----------------------------------------------------------------------------
def flatten(rec: dict) -> dict:
    row: dict = {}
    join = lambda v: "; ".join(map(str, v)) if isinstance(v, list) else v
    for k, v in rec.items():
        if k == "pricing":
            for mod, p in v.items():
                for f in ("unit", *PRICE_FIELDS):
                    row[f"price_{mod}_{f}"] = p[f]
        elif k in ("pricing_all", "pricing_unparsed"):
            row[k] = json.dumps(v, ensure_ascii=False) if v else ""
        else:
            row[k] = join(v)
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description="抓取 OpenAI 官网模型信息")
    ap.add_argument("--out", default="openai_models", help="输出目录")
    ap.add_argument("--only", default="", help="只抓取这些模型，逗号分隔（页面 slug / 模型名）")
    ap.add_argument("--exclude-deprecated", action="store_true", help="跳过已弃用模型")
    ap.add_argument("--icon", choices=("logo", "og", "none"), default="logo",
                    help="logo=统一用 OpenAI logo；og=每个模型页面的 og:image；none=不下载")
    ap.add_argument("--workers", type=int, default=4, help="并发数")
    ap.add_argument("--delay", type=float, default=0.2, help="每个请求前的等待秒数")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    session = make_session()

    print("发现模型列表 ...", file=sys.stderr)
    models = discover_models(session)
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        models = {s: m for s, m in models.items() if s in wanted}
        for w in wanted - models.keys():
            models[w] = {"deprecated": False, "group": ""}
    if args.exclude_deprecated:
        models = {s: m for s, m in models.items() if not m["deprecated"]}
    if not models:
        print("没有发现任何模型，请检查网络或页面结构是否变化。", file=sys.stderr)
        return 1
    print(f"共 {len(models)} 个模型", file=sys.stderr)

    def work(slug: str, meta: dict) -> tuple[dict, str]:
        time.sleep(args.delay)
        md = http_get(session, f"{BASE}/api/docs/models/{slug}.md").text
        return parse_detail(md, slug, meta), md

    records: dict[str, dict] = {}
    raw_md: dict[str, str] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(work, s, m): s for s, m in models.items()}
        for n, fut in enumerate(as_completed(futs), 1):
            slug = futs[fut]
            try:
                records[slug], raw_md[slug] = fut.result()
                print(f"[{n}/{len(models)}] {slug}", file=sys.stderr)
            except Exception as e:  # noqa: BLE001
                errors[slug] = str(e)
                print(f"[{n}/{len(models)}] {slug} 失败：{e}", file=sys.stderr)

    if not records:
        print("所有模型页面都抓取失败，未生成输出。请检查网络（是否需要代理）。", file=sys.stderr)
        return 1

    # 价格页补全
    try:
        page_prices, page_unparsed = parse_pricing_page(http_get(session, PRICING_URL).text)
        print(f"价格页解析到 {len(page_prices)} 个模型的价格", file=sys.stderr)
        if page_unparsed:
            print(f"[info] 价格页有 {len(page_unparsed)} 个非 token 计价单元格未纳入（按张/分钟等计价）", file=sys.stderr)
    except requests.RequestException as e:
        print(f"[warn] 价格页获取失败：{e}", file=sys.stderr)
        page_prices = {}
    for r in records.values():
        merge_pricing(r, page_prices)

    # 发布日期兜底
    missing = [r["model_name"] for r in records.values() if not r["release_date"]]
    if missing:
        try:
            cl = http_get(session, CHANGELOG_URL).text
            first = changelog_first_mentions(cl, missing)
            for r in records.values():
                if not r["release_date"] and r["model_name"] in first:
                    r["release_date"], r["release_date_source"] = first[r["model_name"]], "changelog"
        except requests.RequestException as e:
            print(f"[warn] 更新日志获取失败：{e}", file=sys.stderr)

    # 每个模型一个子目录：图标 + .md + .json
    shared_logo = fetch_image(session, LOGO_URL) if args.icon == "logo" else None
    for slug, r in records.items():
        mdir = out / slug
        mdir.mkdir(parents=True, exist_ok=True)

        img, url = None, None
        if args.icon == "logo":
            img, url = shared_logo, LOGO_URL
        elif args.icon == "og":
            url = og_image_url(session, r["homepage"]) or LOGO_URL
            img = fetch_image(session, url)
        r["icon_url"] = url
        r["icon_file"] = None
        if img:
            icon_path = mdir / f"icon{img[1]}"
            icon_path.write_bytes(img[0])
            r["icon_file"] = icon_path.relative_to(out).as_posix()

        (mdir / f"{slug}.md").write_text(raw_md[slug], encoding="utf-8")
        r["md_file"] = f"{slug}/{slug}.md"
        r["json_file"] = f"{slug}/{slug}.json"

        r.pop("_output_keys", None)
        r.pop("_reasoning", None)
        (mdir / f"{slug}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # 汇总 CSV（按列表页顺序）
    ordered = [records[s] for s in models if s in records]
    rows = [flatten(r) for r in ordered]
    fieldnames: list[str] = []
    for row in rows:
        fieldnames += [k for k in row if k not in fieldnames]
    with (out / "models.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"\n完成：{len(ordered)} 个模型 -> {out}/models.csv 及 {out}/<模型>/ 子目录", file=sys.stderr)
    if errors:
        print(f"失败 {len(errors)} 个：{', '.join(errors)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
