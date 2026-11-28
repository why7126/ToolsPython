#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
获取 Notion 数据库表结构
==========================

作用：打印出数据库里每一列的"属性名"和"属性类型"，
      以及 select / multi_select 类型已有哪些可选项。
      这样就能准确知道写入脚本里每个字段该用哪种 xxx_prop() 构造函数。

用法：
    export NOTION_TOKEN=你的token
    export NOTION_DATABASE_ID=你的数据库ID
    python get_schema.py

安装依赖：
    pip install requests --break-system-packages
"""

import os
from pathlib import Path
import json
import requests

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


def load_env_file(path: str = ".env") -> None:
    """
    读取 .env 文件并写入 os.environ。
    优先用 python-dotenv（pip install python-dotenv --break-system-packages）；
    没装的话用下面的简单手动解析兜底（支持 KEY=VALUE 格式，忽略空行和 # 开头的注释）。
    """
    try:
        from dotenv import load_dotenv  # type: ignore
        load_dotenv(path)
        return
    except ImportError:
        pass

    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            # 已存在的环境变量不覆盖，跟 python-dotenv 默认行为保持一致
            os.environ.setdefault(key, value)


def clean_database_id(raw: str) -> str:
    """
    容错处理：如果用户直接把整个 Notion 网页 URL 贴进来了，
    自动截掉 "?v=xxx" 这类视图参数，只保留 32 位的数据库 ID。
    横线保留与否都可以，Notion API 两种格式都认。
    """
    raw = raw.strip()
    # 去掉查询字符串（?v=... 等）
    raw = raw.split("?")[0]
    # 如果贴的是完整 URL，取最后一段路径
    raw = raw.rstrip("/").split("/")[-1]
    return raw


def get_database_schema(token: str, database_id: str) -> dict:
    url = f"{NOTION_API_BASE}/databases/{database_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
    }
    resp = requests.get(url, headers=headers)
    resp.raise_for_status()
    return resp.json()


def print_schema(data: dict) -> None:
    # 数据库标题
    title_parts = data.get("title", [])
    db_title = "".join(t.get("plain_text", "") for t in title_parts) or "(无标题)"
    print(f"数据库名称: {db_title}")
    print(f"数据库 ID:  {data.get('id')}")
    print("-" * 60)

    properties = data.get("properties", {})
    for name, prop in properties.items():
        ptype = prop.get("type")
        line = f"字段名: {name:<12} 类型: {ptype}"

        # 如果是 select / multi_select / status，把已有选项也列出来，方便对照
        if ptype in ("select", "multi_select", "status"):
            options = prop.get(ptype, {}).get("options", [])
            option_names = [o["name"] for o in options]
            if option_names:
                line += f"  可选项: {option_names}"

        # 标题字段特别标注一下，这个名字就是写脚本时 TITLE_PROPERTY_NAME 要用的值
        if ptype == "title":
            line += "   <-- 这是标题属性"

        print(line)


if __name__ == "__main__":
    # 从 Notion 目录的 .env 文件加载环境变量（.env 里写 NOTION_TOKEN=xxx 这种格式）
    load_env_file(str(Path(__file__).resolve().parents[1] / ".env"))

    # 方式一（推荐）：.env 文件，或者先 export NOTION_TOKEN / NOTION_DATABASE_ID
    # 方式二：图省事直接把下面两行的默认值换成你的真实 token 和 database_id
    NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "")
    DATABASE_ID = os.environ.get("NOTION_DATABASE_ID", "")

    if not NOTION_TOKEN or not DATABASE_ID:
        raise SystemExit(
            "❌ 没有读到 NOTION_TOKEN 或 NOTION_DATABASE_ID。\n"
            "请先在终端执行：\n"
            "  export NOTION_TOKEN=你的token\n"
            "  export NOTION_DATABASE_ID=你的数据库ID\n"
            "或者直接把本文件里这两行的默认值改成真实值。"
        )

    DATABASE_ID = clean_database_id(DATABASE_ID)
    data = get_database_schema(NOTION_TOKEN, DATABASE_ID)
    print_schema(data)

    # 如果想看完整原始 JSON（比如查看 Files & media / rollup / formula 等复杂字段的细节）
    # 取消下面这行注释即可
    # print(json.dumps(data, ensure_ascii=False, indent=2))
