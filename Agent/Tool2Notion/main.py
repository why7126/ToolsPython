#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tool2notion —— 命令行入口
==========================

用法：
    # 1) 直接给工具名
    python main.py "Cursor"

    # 2) 给 GitHub 地址
    python main.py "https://github.com/stablyai/orca"

    # 3) 给一篇网文（微信公众号 / 知乎 / 博客 / 本地 md 文件）
    python main.py "https://mp.weixin.qq.com/s/xxxxxxxx"

    # 其它
    python main.py --check                 # 自检：Notion + 大模型连通性
    python main.py --show-schema           # 打印目标 Notion 库的真实列结构
    python main.py --list-fields           # 打印 canonical 字段模板
    python main.py "Dify" --dry-run        # 只生成本地 md/json，不写 Notion
    python main.py "Dify" --name "Dify 社区版" --deep --yes
    python main.py --batch inputs.txt      # 批量：文件里每行一个输入
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import ToolAgent              # noqa: E402
from src.config import ENV_FILE, load_settings  # noqa: E402
from src.fields import FIELD_SPECS           # noqa: E402
from src.notion_client import NotionClient, NotionError  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tool2notion",
        description="采集工具信息（工具名 / GitHub 地址 / 网文）并写入 Notion 数据库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("input", nargs="?", help="工具名称、GitHub 地址、网文链接或本地 .md/.html 文件路径")
    p.add_argument("--name", help="直接指定工具名（跳过消歧确认）")
    p.add_argument("--batch", help="批量文件：每行一个输入")
    p.add_argument("--deep", action="store_true", help="启用二次复核（多花一次模型调用，质量更稳）")
    p.add_argument("--dry-run", action="store_true", help="只生成 md/json，不写 Notion")
    p.add_argument("--no-notion", action="store_true", help="完全跳过 Notion（不查重也不写入）")
    p.add_argument("--strict-notion", action="store_true",
                   help="Notion 不可用时直接报错退出（默认是降级为只生成本地文档）")
    p.add_argument("--no-search", action="store_true", help="跳过联网搜索，只用 GitHub API + 原文")
    p.add_argument("--yes", "-y", action="store_true", help="非交互模式：工具名不明确时自动取第一候选")
    p.add_argument("--show-schema", action="store_true", help="打印目标 Notion 库的列结构后退出")
    p.add_argument("--list-fields", action="store_true", help="打印字段模板后退出")
    p.add_argument("--check", action="store_true", help="自检 Notion 与大模型连通性后退出")
    p.add_argument("--env-file", default=str(ENV_FILE), help=f".env 路径（默认 {ENV_FILE}）")
    p.add_argument("--verbose", "-v", action="store_true", help="输出更多过程信息")
    return p


def cmd_list_fields() -> None:
    print("canonical 字段模板（写入时会自动映射到 Notion 库里对应的列）")
    print("-" * 62)
    for i, f in enumerate(FIELD_SPECS, 1):
        tag = "（可选）" if f.get("optional") else ""
        print(f"{i:>2}. {f['key']:<14} {f['label']}{tag}")
        print(f"    类型：{f['kind']}   别名：{'、'.join(f['aliases'][:6])}")


def cmd_show_schema(s) -> int:
    s.require_notion()
    try:
        client = NotionClient(s)
        print(client.describe_schema())
        print("-" * 62)
        pm = client.property_map()
        print("canonical key -> 实际列名：")
        for k, v in pm.items():
            print(f"  {k:<16} -> {v}")
        return 0
    except NotionError as e:
        print(f"❌ {e}")
        return 2


def cmd_check(s) -> int:
    ok = True
    print("① 大模型")
    if s.has_llm():
        print(f"   base_url = {s.llm_base_url}")
        print(f"   model    = {s.llm_model}")
        print(f"   api_key  = {s.llm_api_key[:6]}…（{len(s.llm_api_key)} 位）")
        try:
            from src.llm import LLM
            out = LLM(s).chat("你只输出 JSON。", '返回 {"ok": true}', max_tokens=50)
            print(f"   连通性   = OK（返回 {out.strip()[:40]}）")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"   连通性   = 失败：{e}")
    else:
        ok = False
        print("   未配置 LLM_API_KEY（.env）")

    print("\n② Notion")
    if s.has_notion():
        print(f"   database = {s.notion_database_id}")
        try:
            info = NotionClient(s).ping()
            print(f"   集成     = {info['bot']} @ {info['workspace']}")
            print(f"   数据库   = {info['database']}（{info['columns']} 列）")
            print("   连通性   = OK")
        except NotionError as e:
            ok = False
            print(f"   连通性   = 失败：{e}")
    else:
        ok = False
        print("   未配置 NOTION_TOKEN / NOTION_DATABASE_ID（.env）")

    print("\n" + ("✅ 自检通过" if ok else "⚠️ 存在问题，见上方提示"))
    return 0 if ok else 1


def main() -> int:
    args = build_parser().parse_args()
    s = load_settings(Path(args.env_file))
    s.verbose = s.verbose or args.verbose
    if args.no_search:
        s.search_enabled = False
    if args.dry_run:
        s.dry_run = True
    if args.yes:
        s.auto_confirm = True
    if args.strict_notion:
        s.strict_notion = True

    if args.list_fields:
        cmd_list_fields()
        return 0
    if args.show_schema:
        return cmd_show_schema(s)
    if args.check:
        return cmd_check(s)

    inputs: list[str] = []
    if args.batch:
        batch_path = Path(args.batch)
        if not batch_path.exists():
            print(f"❌ 批量文件不存在：{batch_path}")
            return 2
        inputs = [ln.strip() for ln in batch_path.read_text(encoding="utf-8").splitlines()
                  if ln.strip() and not ln.strip().startswith("#")]
        if not inputs:
            print("❌ 批量文件里没有有效输入")
            return 2
    elif args.input:
        inputs = [args.input]
    else:
        build_parser().print_help()
        return 2

    if not s.has_notion() and not args.no_notion and not args.dry_run:
        print("⚠️ 未检测到 Notion 配置（NOTION_TOKEN / NOTION_DATABASE_ID）。")
        print("   本次将只生成 md/json；如需写入请补全 .env。\n")

    agent = ToolAgent(s)
    summary: list[dict] = []

    for idx, raw in enumerate(inputs, 1):
        if len(inputs) > 1:
            print("\n" + "=" * 62)
            print(f"({idx}/{len(inputs)}) {raw}")
            print("=" * 62)
        try:
            result = agent.run(
                raw,
                name_override=args.name if len(inputs) == 1 else None,
                deep=args.deep,
                dry_run=args.dry_run,
                skip_notion=args.no_notion,
                auto_yes=args.yes,
            )
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            result = {"status": "error", "input": raw, "message": str(e)}
            print(f"❌ 处理「{raw}」时出错：{e}")
        summary.append({"input": raw, **result})

    if len(inputs) > 1:
        print("\n" + "=" * 62)
        print("批量结果汇总")
        print("=" * 62)
        for r in summary:
            icon = {"created": "✅", "exists": "⛔", "dry_run": "🧪",
                    "saved_only": "📄", "write_failed": "⚠️", "error": "❌"}.get(r["status"], "•")
            print(f"{icon} [{r['status']}] {r['input']}  {r.get('page_url') or r.get('message', '')}")

    return 0 if all(r["status"] not in ("error", "write_failed") for r in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
