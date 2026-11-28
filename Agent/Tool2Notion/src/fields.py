#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fields.py —— 字段规范（canonical schema）与 Notion 属性名映射
==============================================================

这是整个 Agent 的"中间层"：不论输入是工具名、GitHub 地址还是公众号文章，
最终都会被归一化成同一套 canonical 字段（key 用英文，label 用中文），
再映射到 Notion 数据库里实际存在的列上。

为什么要有中间层：
    1. Notion 库的列名是中文（甚至可能改名），而代码里用中文 key 很别扭；
    2. 同一含义在 Notion 里可能叫「工具描述」也可能叫「描述」或「Description」，
       靠 aliases 做容错匹配，避免库一改名脚本就崩；
    3. canonical 字段是全项目的稳定契约，md / json / Notion 三处输出共用。

注意：不在这里硬编码"某个库长什么样"。真实列结构由 notion_client.read_schema()
在运行时读取，本文件只负责"猜哪个列对应哪个字段"。
"""

from __future__ import annotations

import re
from datetime import datetime

# ---------------------------------------------------------------------------
# canonical 字段定义（顺序即 Markdown / 卡片里的展示顺序）
# ---------------------------------------------------------------------------

# kind 说明：
#   title      —— Notion 标题列，唯一且必填
#   text       —— 单行文本
#   long_text  —— 多行文本（描述、套餐等）
#   list       —— 列表（章节/标签/平台），Notion 侧多为 multi_select
#   url        —— 链接列
#   number     —— 数值列
#
# derived 说明（默认 False）：
#   True 表示这个字段**不由大模型填写**，而是由代码从已有信息派生（如"了解渠道"来自输入
#   类型、"最新版本"来自 GitHub 仓库地址）。这样可以避免模型在这类字段上乱猜，
#   也让 prompt 更短。llm.py 会跳过 derived 字段，research.build_card() 负责填充。

FIELD_SPECS: list[dict] = [
    {
        "key": "tool_name",
        "label": "工具名称",
        "kind": "title",
        "aliases": [
            "工具名称", "名称", "工具名", "工具", "产品名称", "工具英文名",
            "英文名", "name", "title", "tool", "tool_name",
        ],
    },
    {
        "key": "description",
        "label": "工具描述",
        "kind": "long_text",
        "aliases": ["工具描述", "描述", "简介", "一句话描述", "介绍", "description", "summary", "desc"],
    },
    {
        "key": "highlights",
        "label": "核心功能点",
        "kind": "list",
        "aliases": ["核心功能点", "核心功能", "功能点", "亮点", "核心亮点", "主要功能", "features", "highlights"],
    },
    {
        "key": "is_ai",
        "label": "是否AI工具",
        "kind": "text",
        "aliases": ["是否AI工具", "是否ai", "是否AI", "AI工具", "是否智能工具", "is_ai", "ai"],
    },
    {
        "key": "category",
        "label": "工具分类",
        "kind": "list",
        "aliases": ["工具分类", "分类", "一级分类", "category", "大类"],
    },
    {
        "key": "sub_category",
        "label": "工具子类",
        "kind": "list",
        "aliases": ["工具子类", "子类", "二级分类", "细分分类", "sub_category", "subcategory"],
    },
    {
        "key": "tags",
        "label": "工具标签",
        "kind": "list",
        "aliases": ["工具标签", "标签", "tags", "tag", "关键词"],
    },
    {
        "key": "is_open_source",
        "label": "是否开源",
        "kind": "text",
        "aliases": ["是否开源", "开源", "开源情况", "open_source", "is_open_source", "opensource"],
    },
    {
        "key": "company",
        "label": "所属公司",
        "kind": "list",
        "aliases": ["所属公司", "公司", "开发方", "开发商", "团队", "company", "vendor", "org"],
    },
    {
        "key": "platforms",
        "label": "适用平台",
        "kind": "list",
        # 注意：不要把"客户端"放进来 —— 库里「客户端」是独立的 select(有/无) 列
        "aliases": ["适用平台", "平台", "支持平台", "运行平台", "platforms", "platform"],
    },
    {
        "key": "has_client",
        "label": "客户端",
        "kind": "text",
        "aliases": ["客户端", "有无客户端", "是否客户端", "has_client", "client"],
    },
    {
        "key": "pricing",
        "label": "套餐订阅",
        "kind": "long_text",
        "aliases": ["套餐订阅", "套餐", "订阅", "订阅费用", "价格", "定价", "收费方式", "pricing", "price"],
    },
    {
        "key": "rating",
        "label": "推荐星级",
        "kind": "text",
        "derived": True,
        "aliases": ["推荐星级", "星级", "推荐指数", "rating", "stars_rating"],
    },
    {
        "key": "review",
        "label": "使用评价",
        "kind": "long_text",
        "derived": True,
        "aliases": ["使用评价", "评价", "使用感受", "点评", "review", "comment"],
    },
    {
        "key": "website",
        "label": "官网",
        "kind": "url",
        "aliases": ["官网", "官方网站", "主页", "website", "homepage", "site", "url"],
    },
    {
        "key": "github_url",
        "label": "GitHub地址",
        "kind": "url",
        "aliases": ["github地址", "github", "github链接", "github地址url", "仓库地址"],
    },
    {
        "key": "github_stars",
        "label": "GitHub星数",
        "kind": "text",
        "aliases": ["github星数", "githubstars", "星数", "star数", "stars", "star"],
    },
    {
        "key": "gitee_url",
        "label": "Gitee地址",
        "kind": "url",
        "aliases": ["gitee地址", "gitee", "码云", "gitee链接"],
    },
    {
        "key": "demo_url",
        "label": "Demo地址",
        "kind": "url",
        "aliases": ["demo地址", "demo", "在线体验", "体验地址", "playground"],
    },
    {
        "key": "docs_url",
        "label": "文档",
        "kind": "url",
        "aliases": ["文档", "文档地址", "官方文档", "docs", "document", "documentation"],
    },
    {
        "key": "latest_release_url",
        "label": "最新版本",
        "kind": "url",
        "derived": True,
        "aliases": ["最新版本", "最新release", "latest_release", "latest_version", "release_url"],
    },
    {
        "key": "release_history_url",
        "label": "历史版本",
        "kind": "url",
        "derived": True,
        "aliases": ["历史版本", "版本历史", "更新日志", "changelog", "release_history", "releases"],
    },
    {
        "key": "local_port",
        "label": "本地默认端口",
        "kind": "list",
        "aliases": ["本地默认端口", "默认端口", "端口", "localport", "port"],
    },
    {
        "key": "port_range",
        "label": "自定义端口范围",
        "kind": "long_text",
        "aliases": ["自定义端口范围", "端口范围", "自定义端口", "port_range", "portrange"],
    },
    {
        "key": "discovery_channel",
        "label": "了解渠道",
        "kind": "text",
        "derived": True,
        "aliases": ["了解渠道", "来源渠道", "渠道", "discovery_channel", "channel"],
    },
    {
        "key": "discovery_url",
        "label": "了解链接",
        "kind": "url",
        "derived": True,
        "aliases": ["了解链接", "了解地址", "discovery_url", "learn_url"],
    },
    # ---- 以下为"可选扩展列"：库里没有就自动跳过，不报错 ----
    {
        "key": "source_url",
        "label": "来源链接",
        "kind": "url",
        "optional": True,
        "aliases": ["来源链接", "来源", "参考链接", "原始链接", "source", "source_url"],
    },
    {
        "key": "collected_at",
        "label": "收录时间",
        "kind": "text",
        "optional": True,
        "aliases": ["收录时间", "采集时间", "录入时间", "collected_at", "created"],
    },
]

DERIVED_KEYS = {f["key"] for f in FIELD_SPECS if f.get("derived")}
LLM_KEYS = [f["key"] for f in FIELD_SPECS if not f.get("derived")]

FIELD_BY_KEY = {f["key"]: f for f in FIELD_SPECS}
CANONICAL_KEYS = [f["key"] for f in FIELD_SPECS]
LIST_KEYS = [f["key"] for f in FIELD_SPECS if f["kind"] == "list"]


# ---------------------------------------------------------------------------
# 名称归一化 + 别名索引
# ---------------------------------------------------------------------------

_PUNCT_RE = re.compile(r"[\s_\-·、,，.。/\\|()（）\[\]【】{}<>《》:：;；#'\"“”‘’!！?？+*=&]+")


def norm_key(name: str) -> str:
    """把属性名归一化，用于容错匹配：「工具 名称」「工具-Name」「工具（名称）」等价。"""
    return _PUNCT_RE.sub("", (name or "").strip().lower())


def _build_alias_index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for spec in FIELD_SPECS:
        for alias in spec["aliases"] + [spec["label"], spec["key"]]:
            nk = norm_key(alias)
            if nk:
                idx.setdefault(nk, spec["key"])
    return idx


ALIAS_INDEX = _build_alias_index()


def match_canonical(notion_property_name: str) -> str | None:
    """把 Notion 里的列名映射成 canonical key；匹配不上返回 None。"""
    return ALIAS_INDEX.get(norm_key(notion_property_name))


# ---------------------------------------------------------------------------
# select / multi_select 选项归一化
# ---------------------------------------------------------------------------
#
# 库里的枚举列（「是否开源」只有 是/否，「推荐星级」只有 ⭐~⭐⭐⭐⭐⭐/待评价，
# 「工具分类」有 80+ 个既定选项…）是"封闭"的。模型产出的值诸如
# "是（MIT）"、"部分开源"、"⭐⭐⭐⭐"、"文件管理" 都需要先对齐到既有选项，
# 否则要么写不进去，要么在库里堆出一堆语义重复的新选项，把库搞脏。

# "是/否/有/无" 这类二值枚举的语义归一化线索
_NEG_PREFIX = ("否", "不是", "非", "无", "不", "no", "false", "n")
_POS_PREFIX = ("是", "有", "支持", "内置", "true", "yes", "y")
_POS_CONTAINS = ("开源", "免费", "内置", "自带", "ai", "智能", "部分", "集成")

_STAR_RE = re.compile(r"[⭐★✦✩]")
MIN_SUBSTR_LEN = 3  # 子串匹配的最小长度：太短（如 "AI"）会产生大量误命中


def _star_count(text: str) -> int:
    return len(_STAR_RE.findall(text or ""))


def _bool_like(value: str, options: list[str]) -> str | None:
    """选项集是 {是,否} 或 {有,无} 时，按语义把各种说法归一化过去。"""
    by_norm = {norm_key(o).lower(): o for o in options}
    has_yes_no = "是" in by_norm and "否" in by_norm
    has_have_none = "有" in by_norm and "无" in by_norm
    if not (has_yes_no or has_have_none):
        return None

    nv = norm_key(value).lower()
    neg_target = by_norm.get("否") if has_yes_no else by_norm.get("无")
    pos_target = by_norm.get("是") if has_yes_no else by_norm.get("有")

    # 先判否定：否则 "不适用" 会因为含 "适" 之类被误判
    if nv.startswith(_NEG_PREFIX):
        return neg_target
    if nv.startswith(_POS_PREFIX):
        return pos_target
    if any(tok in nv for tok in _POS_CONTAINS):
        return pos_target
    return None


def match_option(value, options: list[str] | None) -> str | None:
    """
    把任意取值对齐到库里已有的某个选项名。

    返回匹配到的选项名；匹配不上返回 None（由调用方决定是"丢弃"还是"新建选项"）。
    匹配顺序：精确 → 归一化 → 星级个数 → 是/否语义 → 唯一子串命中。
    """
    options = options or []
    if not options:
        return None

    v = as_text(value)
    if not v:
        return None

    # 1) 精确
    if v in options:
        return v

    # 2) 归一化（忽略大小写/空格/标点）
    nv = norm_key(v)
    for o in options:
        if norm_key(o) == nv:
            return o

    # 3) 星级：按星星个数对齐（"4星" / "⭐⭐⭐⭐" → 库里对应的那一档）
    want_stars = _star_count(v)
    if not want_stars:
        m = re.search(r"([1-5])\s*(?:星|分|/\s*5)", v)
        if m:
            want_stars = int(m.group(1))
    if want_stars:
        for o in options:
            if _star_count(o) == want_stars:
                return o

    # 4) 是/否语义
    b = _bool_like(v, options)
    if b:
        return b

    # 5) 子串命中：两个方向都试
    #      值的语义落在选项里： "文件管理" → "FileManage>>文件管理"
    #      选项落在值的语义里： "mac os"  → "Mac"
    #    只在恰好命中一个时采纳 —— 多个候选说明有歧义（如 "浏览器" 同时命中
    #    "Browser>>浏览器" 与 "浏览器插件"），此时宁可不猜。
    if len(nv) >= MIN_SUBSTR_LEN:
        subs = [o for o in options if nv and (nv in norm_key(o) or norm_key(o) in nv)]
        if len(subs) == 1:
            return subs[0]

    return None


# ---------------------------------------------------------------------------
# 取值/清洗工具
# ---------------------------------------------------------------------------

PLACEHOLDER_VALUES = {
    "未公开", "未知", "不适用", "无", "暂无", "n/a", "na", "none", "null",
    "-", "—", "待补充", "未找到", "未提供", "不明确",
}


def is_placeholder(value) -> bool:
    """判断一个值是不是"查不到"的占位表述（这类值不写进 Notion，留空更干净）。"""
    if value is None:
        return True
    if isinstance(value, (list, tuple)):
        return len(value) == 0 or all(is_placeholder(v) for v in value)
    text = str(value).strip()
    if not text:  # 空串/纯空白同样视为"没填"
        return True
    return text.lower() in PLACEHOLDER_VALUES


def as_list(value) -> list[str]:
    """把任意值统一成字符串列表（支持逗号/#号/顿号/换行分隔）。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        items = [str(v) for v in value]
    else:
        text = str(value)
        items = re.split(r"[,\n，、;；]|(?<!\w)#", text)
    out: list[str] = []
    for it in items:
        it = it.strip().strip("#").strip()
        if it and not is_placeholder(it) and it not in out:
            out.append(it)
    return out


def as_text(value) -> str:
    """把任意值统一成一行/多行字符串。"""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "\n".join(str(v).strip() for v in value if str(v).strip())
    return str(value).strip()


def normalize_tool(raw: dict) -> dict:
    """把 LLM/规则产出的原始 dict 归一化成规范结构（类型正确、去占位、键齐全）。"""
    tool: dict = {}
    for spec in FIELD_SPECS:
        key, kind = spec["key"], spec["kind"]
        val = raw.get(key)
        if val is None:  # 容忍 LLM 用了中文 label
            for alias in spec["aliases"]:
                if alias in raw:
                    val = raw[alias]
                    break
        if kind == "list":
            tool[key] = as_list(val)
        elif kind == "text" or kind == "title":
            tool[key] = as_text(val)
        elif kind in ("long_text", "url"):
            tool[key] = as_text(val)
        else:
            tool[key] = as_text(val)
    return tool


def slugify(name: str) -> str:
    """把工具名转成安全文件名。"""
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", (name or "tool").strip()).strip("-")
    return (s or "tool")[:80]


# ---------------------------------------------------------------------------
# Markdown 渲染
# ---------------------------------------------------------------------------

def _fmt_list_in_table(items: list[str]) -> str:
    if not items:
        return ""
    return "<br>".join(f"· {i}" for i in items)


def render_markdown(tool: dict, meta: dict | None = None) -> str:
    """
    生成工具信息卡片的 Markdown 文档。

    tool: normalize_tool() 产出的规范 dict
    meta: {"collected_at":..., "input_type":..., "input":..., "sources":[...], "notes":[...]}
    """
    meta = meta or {}
    name = tool.get("tool_name") or "未命名工具"
    collected_at = meta.get("collected_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines: list[str] = []
    lines.append(f"# {name} 信息卡片")
    lines.append("")
    lines.append(f"> 自动采集时间：{collected_at}")
    if meta.get("input_type"):
        lines.append(f"> 输入类型：{meta['input_type']}")
    if meta.get("input"):
        lines.append(f"> 原始输入：{meta['input']}")
    lines.append("")

    # ---- 核心功能点单独抽出来放前面，便于快速浏览 ----
    highlights = tool.get("highlights") or []
    if highlights:
        lines.append("## 核心功能点（亮点）")
        lines.append("")
        for h in highlights:
            lines.append(f"- {h}")
        lines.append("")

    # ---- 全字段表 ----
    lines.append("## 字段明细")
    lines.append("")
    lines.append("| 字段 | 内容 |")
    lines.append("|---|---|")
    for spec in FIELD_SPECS:
        key, label, kind = spec["key"], spec["label"], spec["kind"]
        if key == "highlights":
            continue
        val = tool.get(key)
        if kind == "list":
            cell = _fmt_list_in_table(val or [])
        else:
            cell = str(val or "").replace("|", "／").replace("\n", "<br>")
        lines.append(f"| {label} | {cell} |")
    lines.append("")

    # ---- 来源 ----
    sources = meta.get("sources") or []
    if sources:
        lines.append("## 数据来源")
        lines.append("")
        for s in sources:
            if isinstance(s, dict):
                lines.append(f"- [{s.get('title') or s.get('url')}]({s.get('url')})")
            else:
                lines.append(f"- {s}")
        lines.append("")

    notes = meta.get("notes") or []
    if notes:
        lines.append("## 采集备注")
        lines.append("")
        for n in notes:
            lines.append(f"- {n}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_notion_blocks(tool: dict, meta: dict | None = None) -> list[dict]:
    """
    生成写入 Notion 正文的 block 列表（不依赖外部库，直接构造 API 结构）。

    结构：概览表 → 核心功能点 → 数据来源。
    """
    meta = meta or {}
    blocks: list[dict] = []

    def para(text: str):
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": text[:2000]}}]},
        })

    def heading(text: str, level: int = 2):
        key = f"heading_{level}"
        blocks.append({
            "object": "block",
            "type": key,
            key: {"rich_text": [{"type": "text", "text": {"content": text}}]},
        })

    def bullet(text: str):
        blocks.append({
            "object": "block",
            "type": "bulleted_list_item",
            "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": text[:2000]}}]},
        })

    heading("字段明细", 2)
    for spec in FIELD_SPECS:
        key, label, kind = spec["key"], spec["label"], spec["kind"]
        if key in ("highlights", "tool_name"):
            continue
        val = tool.get(key)
        if kind == "list":
            text = "、".join(val or [])
        else:
            text = str(val or "")
        if not text:
            continue
        bullet(f"{label}：{text}")

    highlights = tool.get("highlights") or []
    if highlights:
        heading("核心功能点（亮点）", 2)
        for h in highlights:
            bullet(h)

    sources = meta.get("sources") or []
    if sources:
        heading("数据来源", 2)
        for s in sources:
            bullet(s.get("url") if isinstance(s, dict) else str(s))

    if meta.get("notes"):
        heading("采集备注", 2)
        for n in meta["notes"]:
            bullet(str(n))

    return blocks
