#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agent.py —— 主编排（把 5 个步骤串起来）
=========================================

    [输入]
      ↓  1. 解析并确定工具名（不明确则询问用户）
      ↓  2. 查重：Notion 里是否已有记录 → 有则告知并结束
      ↓  3. 采集证据（GitHub API / 官网 / 搜索 / 原文）并生成信息卡片
      ↓  4. 落盘 md + json
      ↓  5. 写入 Notion
    [结束]

每一步都可以被单独降级（--no-notion / --dry-run / --no-search），
保证"临门一脚失败"时前面的成果仍在 md/json 里留存。
"""

from __future__ import annotations

import sys
from datetime import datetime

from .config import Settings
from .fields import render_notion_blocks
from .llm import LLM
from .notion_client import NotionClient, NotionError
from .research import build_card, gather_evidence
from .resolve import Resolved, resolve_input
from .store import save_outputs
from .web import Fetcher


def _say(msg: str = "") -> None:
    print(msg, flush=True)


def _step(n: int, text: str) -> None:
    _say(f"\n[{n}/5] {text}")
    _say("-" * 62)


class ToolAgent:
    def __init__(self, settings: Settings):
        self.s = settings
        self.fetcher = Fetcher(settings)
        self.llm: LLM | None = None
        self.notion: NotionClient | None = None

    # ------------------------------------------------------------------
    # 依赖按需初始化（这样 --no-notion 时不要求 Notion 配置）
    # ------------------------------------------------------------------

    def _llm(self) -> LLM:
        if self.llm is None:
            self.s.require_llm()
            self.llm = LLM(self.s)
        return self.llm

    def _notion_or_none(self) -> NotionClient | None:
        if self.notion is not None:
            return self.notion
        if not self.s.has_notion():
            return None
        self.notion = NotionClient(self.s)
        return self.notion

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------

    def run(self, raw_input: str, name_override: str | None = None, deep: bool = False,
            dry_run: bool = False, skip_notion: bool = False, auto_yes: bool = False) -> dict:
        t0 = datetime.now()

        # ---------- 1. 解析 + 确认工具名 ----------
        _step(1, "解析输入，确定工具名称")
        llm = None
        try:
            llm = self._llm()
        except SystemExit:
            if not skip_notion:
                raise
            _say("  · 未配置大模型，文章类输入将无法解析（工具名输入仍可用）")

        resolved = resolve_input(raw_input, self.s, self.fetcher, llm, name_override=name_override)
        _say(f"  · 输入类型：{self._kind_label(resolved.input_type)}")
        for n in resolved.notes:
            _say(f"  · {n}")

        tool_name = self._confirm_name(resolved, auto_yes)
        _say(f"  ✔ 已确定工具名称：{tool_name}")

        # ---------- 2. 查重 ----------
        _step(2, "检查 Notion 中是否已有该工具的记录")
        notion = None if skip_notion else self._notion_or_none()
        if notion is None:
            _say("  · 跳过查重（未启用 Notion 或未配置凭证）")
        else:
            existing = None
            try:
                existing = notion.find_existing(
                    tool_name,
                    (resolved.github or {}).get("html_url", "") if resolved.github else "",
                )
            except NotionError as e:
                # 读不到库 ≠ 库里没有。此时继续采集也只会在最后一步写入失败，
                # 所以降级为"只生成本地 md/json"，并明确告知原因。
                _say(f"  ⚠️ 无法读取 Notion 库：{e}")
                if self.s.strict_notion:
                    raise
                _say("  · 已降级：本次跳过查重与写入，只生成 md/json。"
                     "（修好后重跑即可；加 --strict-notion 可让此类情况直接报错退出）")
                notion = None

            if existing:
                url = existing.get("url", "")
                title = notion._page_title(existing, notion.title_property())  # noqa: SLF001
                _say(f"  ⛔ 记录已存在（{existing.get('_match_reason', '命中')}）：「{title}」")
                if url:
                    _say(f"     {url}")
                _say("\n已存在，流程结束，未做任何写入。")
                return {
                    "status": "exists",
                    "tool_name": title or tool_name,
                    "page_url": url,
                    "message": "Notion 中已有该工具记录",
                }
            if notion is not None:
                _say("  ✔ 未发现重复记录，继续采集")

        # ---------- 3. 采集证据 + 生成卡片 ----------
        _step(3, "采集证据并生成工具信息卡片")
        evidence = gather_evidence(tool_name, resolved, self.s, self.fetcher, llm)
        _say(f"  · 证据来源 {len(evidence['sources'])} 条"
             + (f"，GitHub 实时数据：{evidence['github']['full_name']}"
                f"（★{evidence['github']['stars']}）" if evidence.get("github") else "，无 GitHub 数据"))
        for n in evidence["notes"]:
            _say(f"  · {n}")

        card = build_card(tool_name, evidence, self.s, llm, deep=deep, resolved=resolved)
        _say(f"  ✔ 卡片已生成：{card.get('tool_name')}")

        collected_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meta = {
            "collected_at": collected_at,
            "input_type": resolved.input_type,
            "input": resolved.raw_input,
            "article": resolved.article or {},
            "sources": evidence["sources"],
            "notes": resolved.notes + evidence["notes"],
            "evidence": {"github": evidence.get("github") or {}},
        }

        # ---------- 4. 落盘 ----------
        _step(4, "保存 md 与 json 文档")
        md_path, json_path = save_outputs(card, meta)
        _say(f"  ✔ md  ：{md_path}")
        _say(f"  ✔ json：{json_path}")

        # ---------- 5. 写入 Notion ----------
        _step(5, "写入 Notion")
        if dry_run:
            _say("  · --dry-run 已开启，跳过写入")
            meta["notion"] = {"written": False, "reason": "dry-run"}
            save_outputs(card, meta)
            return {
                "status": "dry_run",
                "tool_name": card.get("tool_name"),
                "md_path": str(md_path),
                "json_path": str(json_path),
                "message": "dry-run，仅生成本地文档",
            }

        if notion is None:
            _say("  · 未启用 Notion，跳过写入")
            return {
                "status": "saved_only",
                "tool_name": card.get("tool_name"),
                "md_path": str(md_path),
                "json_path": str(json_path),
                "message": "未写入 Notion（未配置或已跳过）",
            }

        try:
            blocks = render_notion_blocks(card, meta)
            page = notion.create_page(card, blocks)
        except NotionError as e:
            _say(f"  ❌ 写入失败：{e}")
            meta["notion"] = {"written": False, "error": str(e)}
            save_outputs(card, meta)
            return {
                "status": "write_failed",
                "tool_name": card.get("tool_name"),
                "md_path": str(md_path),
                "json_path": str(json_path),
                "message": f"写入 Notion 失败：{e}",
            }

        page_url = page.get("url", "")
        skipped = page.get("_skipped_fields") or []
        _say(f"  ✔ 已写入：{page_url}")
        if skipped:
            _say(f"  · 以下字段未写入库（本地 md/json 中已保留）：{'、'.join(skipped)}")

        meta["notion"] = {"written": True, "page_id": page.get("id"), "page_url": page_url,
                          "skipped_fields": skipped}
        save_outputs(card, meta)

        _say(f"\n✅ 全部完成，耗时 {(datetime.now() - t0).seconds}s")
        return {
            "status": "created",
            "tool_name": card.get("tool_name"),
            "md_path": str(md_path),
            "json_path": str(json_path),
            "page_url": page_url,
            "skipped_fields": skipped,
            "message": "已写入 Notion",
        }

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------

    @staticmethod
    def _kind_label(kind: str) -> str:
        return {
            "name": "工具名称",
            "github_url": "GitHub 地址",
            "article_url": "网文链接",
            "file": "本地文件",
        }.get(kind, kind)

    def _confirm_name(self, resolved: Resolved, auto_yes: bool) -> str:
        """工具名不明确时向用户确认。"""
        cands = resolved.candidates

        if not cands:
            raise SystemExit(
                "❌ 无法从输入中识别出任何工具。\n"
                "   请改用更明确的输入，或用 `--name \"工具名\"` 手动指定。"
            )

        picked = cands[0]["name"]
        need_ask = resolved.needs_confirm and not (auto_yes or self.s.auto_confirm)

        if not need_ask:
            if resolved.needs_confirm:
                _say(f"  · 已按 --yes 自动采纳第一候选：{picked}")
            return picked

        _say("  ⚠️ 工具名称不够明确，请确认：")
        for i, c in enumerate(cands, 1):
            conf = c.get("confidence")
            conf_txt = f"  置信度 {conf:.2f}" if isinstance(conf, (int, float)) else ""
            ev = (c.get("evidence") or "")[:70]
            _say(f"    {i}. {c['name']}{conf_txt}" + (f"\n       依据：{ev}" if ev else ""))
        if resolved.reason:
            _say(f"    说明：{resolved.reason}")

        if len(cands) > 1 and self.s.auto_confirm:
            return picked

        try:
            ans = input("  ↳ 请输入序号，或直接输入正确的工具名（回车=选 1，q=放弃）：").strip()
        except (EOFError, KeyboardInterrupt):
            _say("\n  · 非交互环境，自动选择第 1 项")
            return picked

        if ans.lower() in ("q", "quit", "exit"):
            raise SystemExit("已取消。")
        if not ans:
            return picked
        if ans.isdigit() and 1 <= int(ans) <= len(cands):
            return cands[int(ans) - 1]["name"]
        _say(f"  · 采用你输入的名称：{ans}")
        return ans
