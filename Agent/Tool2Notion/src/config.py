#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
config.py —— 配置与路径
=========================

职责：
    1. 从项目根目录的 .env 读取配置（已存在的系统环境变量优先级更高）。
    2. 提供全局 Settings（Notion 凭证、LLM 凭证、超时、UA 等）。
    3. 提供输出目录路径常量（md / json / logs / cache）。

设计约定：
    - 本模块不依赖任何第三方库，保证「没装依赖也能报出清晰的配置错误」。
    - 读取 Notion 的 API 版本默认用 2022-06-28；若你的库是「多数据源」新库，
      可通过 NOTION_VERSION 环境变量切到 2025-09-03。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

# src/config.py -> 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_MD_DIR = OUTPUT_DIR / "md"
OUTPUT_JSON_DIR = OUTPUT_DIR / "json"
LOG_DIR = PROJECT_ROOT / "logs"
CACHE_DIR = PROJECT_ROOT / ".cache"

for _d in (OUTPUT_MD_DIR, OUTPUT_JSON_DIR, LOG_DIR, CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# .env 解析
# ---------------------------------------------------------------------------

def load_env_file(path: Path | None = None) -> dict[str, str]:
    """
    解析 .env 并写入 os.environ（不覆盖已存在的系统环境变量）。

    支持写法：
        KEY=VALUE
        export KEY=VALUE
        KEY="VALUE"   /  KEY='VALUE'
        KEY=VALUE   # 行尾注释
        # 整行注释

    ⚠️ 两个易踩的坑（都有回归测试覆盖）：
        1. 注释行内容一律不解析。注释里写 "export FOO=bar" 只是文字说明，
           不会被当成赋值 —— 所以不要在注释里写真实密钥，写完也读不到。
        2. `export` 只认行首，且一行只解析一个赋值：`FOO=1 export BAR=2`
           只会得到 FOO=1，BAR 被忽略（不会把 "1 export BAR=2" 当成 FOO 的值）。
    """
    path = Path(path or ENV_FILE)
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded

    raw = path.read_text(encoding="utf-8", errors="replace")

    for line in raw.splitlines():
        line = line.strip()
        # 注释判断必须放在 export 剥离之前，且不能对全文做 export 替换
        if not line or line.startswith("#"):
            continue
        m_export = re.match(r"^export\s+", line)
        if m_export:
            line = line[m_export.end():].strip()
        if "=" not in line:
            continue

        key, _, value = line.partition("=")
        key = key.strip().upper()
        value = value.strip()
        # 一行只认一个赋值：截断掉后面可能跟着的 " export XXX=..."，避免脏值
        value = re.split(r"\s+export\s+", value, maxsplit=1)[0].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()

        if key and key not in os.environ:
            os.environ[key] = value
        if key:
            loaded[key] = value
    return loaded


# ---------------------------------------------------------------------------
# Notion ID 规整
# ---------------------------------------------------------------------------

_UUID_RE = re.compile(
    r"([0-9a-fA-F]{8})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{12})"
)


def normalize_notion_id(raw: str) -> str:
    """
    把 Notion 数据库 ID 统一成标准带横线格式。

    支持三种写法（都会正确处理，?v= 后面的视图 ID 会被丢弃）：
        - 32 位裸 ID：<DATABASE_ID>
        - 带横线 ID：70fb25c8-e09a-461a-92f9-b13b11df76
        - 整段分享链接：
          https://app.notion.com/p/<workspace>/<DATABASE_ID>?v=<VIEW_ID>
    """
    if not raw:
        return raw
    before_query = raw.split("?", 1)[0]
    m = _UUID_RE.search(before_query) or _UUID_RE.search(raw)
    if not m:
        return raw.strip()
    return "-".join(m.groups())


def extract_github_repo(url: str) -> tuple[str, str] | None:
    """从 GitHub 链接里提取 (owner, repo)，非 GitHub 链接返回 None。"""
    m = re.search(
        r"github\.com[/:]([^/\s]+)/([^/\s?#]+?)(?:\.git)?(?:[/?#]|$)",
        url or "",
        flags=re.I,
    )
    if not m:
        return None
    owner, repo = m.group(1), m.group(2)
    if owner.lower() in ("orgs", "users", "topics", "collections", "sponsors", "features"):
        return None
    return owner, repo


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@dataclass
class Settings:
    # --- Notion ---
    notion_token: str = ""
    notion_database_id: str = ""
    notion_version: str = "2022-06-28"

    # --- LLM（OpenAI 兼容）---
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.2
    llm_timeout: int = 120
    llm_max_retries: int = 2

    # --- 搜索（可选，不配就退化成 DuckDuckGo HTML / 纯 LLM 知识）---
    tavily_api_key: str = ""
    serper_api_key: str = ""
    search_enabled: bool = True

    # --- 网络 ---
    request_timeout: int = 20
    user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    # --- 行为开关 ---
    auto_confirm: bool = False
    dry_run: bool = False
    verbose: bool = False
    strict_notion: bool = False

    # --- 运行时填充 ---
    notes: list[str] = field(default_factory=list)

    # ---- 校验 ----

    def has_notion(self) -> bool:
        return bool(self.notion_token and self.notion_database_id)

    def has_llm(self) -> bool:
        return bool(self.llm_api_key)

    def require_notion(self) -> None:
        if not self.has_notion():
            raise SystemExit(
                "❌ 缺少 Notion 配置。请在项目根目录的 .env 里填写：\n"
                "     NOTION_TOKEN=ntn_xxx\n"
                "     NOTION_DATABASE_ID=<你的数据库 ID>\n"
                "   并确认该数据库已在 Notion 页面右上角「···」→「连接」中\n"
                "   添加了对应集成，否则接口会返回 404。"
            )
        self.notion_database_id = normalize_notion_id(self.notion_database_id)

    def require_llm(self) -> None:
        if not self.has_llm():
            raise SystemExit(
                "❌ 缺少大模型配置。请在 .env 里填写 LLM_API_KEY（OpenAI 兼容接口）。\n"
                "     DeepSeek 示例：\n"
                "       LLM_API_KEY=sk-xxx\n"
                "       LLM_BASE_URL=https://api.deepseek.com/v1\n"
                "       LLM_MODEL=deepseek-chat"
            )


def _bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "y", "on", "是")


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def load_settings(env_path: Path | None = None) -> Settings:
    """读取 .env + 环境变量，构造 Settings。"""
    load_env_file(env_path)

    s = Settings(
        notion_token=os.environ.get("NOTION_TOKEN", "").strip(),
        notion_database_id=normalize_notion_id(os.environ.get("NOTION_DATABASE_ID", "")),
        notion_version=os.environ.get("NOTION_VERSION", "2022-06-28").strip(),
        llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
        llm_base_url=(os.environ.get("LLM_BASE_URL", "") or "https://api.deepseek.com/v1").rstrip("/"),
        llm_model=(os.environ.get("LLM_MODEL", "") or "deepseek-chat").strip(),
        llm_temperature=_float("LLM_TEMPERATURE", 0.2),
        llm_timeout=_int("LLM_TIMEOUT", 120),
        llm_max_retries=_int("LLM_MAX_RETRIES", 2),
        tavily_api_key=os.environ.get("TAVILY_API_KEY", "").strip(),
        serper_api_key=os.environ.get("SERPER_API_KEY", "").strip(),
        search_enabled=_bool("SEARCH_ENABLED", True),
        request_timeout=_int("REQUEST_TIMEOUT", 20),
        auto_confirm=_bool("AUTO_CONFIRM", False),
        dry_run=_bool("DRY_RUN", False),
        verbose=_bool("VERBOSE", False),
        strict_notion=_bool("STRICT_NOTION", False),
    )
    return s
