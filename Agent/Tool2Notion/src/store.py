#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
store.py —— md / json 落盘（Agent 的第 4 步）
=============================================

每次采集都产出两份文件：
    outputs/md/{slug}.md     人读的信息卡片
    outputs/json/{slug}.json 机读的完整结构（含证据与 Notion 回执）

json 里会带上证据摘要与来源列表，便于日后审计"这个字段是从哪儿来的"。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .config import OUTPUT_JSON_DIR, OUTPUT_MD_DIR
from .fields import render_markdown, slugify


def build_json_document(tool: dict, meta: dict) -> dict:
    """组装规范化的 json 文档。"""
    return {
        "schema_version": "1.0",
        "generated_by": "tool2notion",
        "collected_at": meta.get("collected_at") or datetime.now().isoformat(timespec="seconds"),
        "source": {
            "input_type": meta.get("input_type", ""),
            "input": meta.get("input", ""),
            "article_title": (meta.get("article") or {}).get("title", ""),
            "article_url": (meta.get("article") or {}).get("url", ""),
            "article_site": (meta.get("article") or {}).get("site", ""),
        },
        "tool": tool,
        "sources": meta.get("sources", []),
        "evidence": meta.get("evidence", {}),
        "notes": meta.get("notes", []),
        "notion": meta.get("notion", {"written": False}),
    }


def save_outputs(tool: dict, meta: dict) -> tuple[Path, Path]:
    """写 md 与 json，返回 (md_path, json_path)。"""
    slug = slugify(tool.get("tool_name", "tool"))
    md_path = OUTPUT_MD_DIR / f"{slug}.md"
    json_path = OUTPUT_JSON_DIR / f"{slug}.json"

    md_path.write_text(render_markdown(tool, meta), encoding="utf-8")
    json_path.write_text(
        json.dumps(build_json_document(tool, meta), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return md_path, json_path
