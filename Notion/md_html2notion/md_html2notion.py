#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md_html2notion.py
将本地 Markdown (.md) 或 HTML (.html) 文档内容，按照 Notion 数据库的实际结构，
自动创建为该数据库中的一条新页面（record）。

核心思路：
    1. 调用 Notion API 读取目标数据库的 schema（有哪些属性列、各列是什么类型）。
    2. 解析文档：
         - Markdown 文件开头的 YAML Front Matter（--- ... ---）会被当作属性来源
           （例如 tags: 技术, 摘要: xxx）。
         - 正文内容会被转换成 Notion 的 block 结构（标题/段落/列表/引用/代码块/图片/分割线等），
           并保留加粗、斜体、行内代码、链接等行内样式。
    3. 把解析出的属性值，按数据库 schema 里各列的真实类型（title/rich_text/select/
       multi_select/date/number/checkbox/url 等）转换成 Notion API 需要的格式。
    4. 调用 Notion API 创建页面，并把正文 block 分批 append 进去。

用法示例：
    方式一：在 Notion/ 目录放一个 .env 文件（脚本会自动读取，无需手动 export）：
        NOTION_TOKEN="secret_xxx"
        NOTION_DATABASE_ID="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

        python md_html2notion.py article.md

    方式二：手动 export 环境变量：
        export NOTION_TOKEN="secret_xxx"
        export NOTION_DATABASE_ID="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
        python md_html2notion.py article.md

    方式三：命令行直接传（优先级最高）：
        python md_html2notion.py article.html --title "自定义标题"
        python md_html2notion.py article.md --props '{"标签": ["AI","效率"], "状态": "已发布"}'
        python md_html2notion.py article.md --database-id xxxx --token secret_xxx
        python md_html2notion.py article.md --env-file config/.env.notion

依赖：
    pip install requests beautifulsoup4 pyyaml --break-system-packages
    （pyyaml 可选，没装的话脚本会用一个简化的 Front Matter 解析器兜底）
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("缺少依赖：requests\n请先运行：pip install requests --break-system-packages")
    sys.exit(1)

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  # 只有处理 .html 文件时才需要，惰性报错

try:
    import yaml
except ImportError:
    yaml = None  # 没装 pyyaml 时用简化解析器兜底

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def load_env_file(path: str = ".env"):
    """
    读取 .env 文件并写入 os.environ（已存在的系统环境变量优先级更高，不会被覆盖）。
    支持：
        - 注释行（# 开头）和行内注释
        - export 前缀，可有可无
        - 变量名大小写不敏感（notion_token / NOTION_TOKEN 都认，统一转成大写存入 os.environ）
        - 同一行写多个 export，用空格隔开
    """
    p = Path(path)
    if not p.exists():
        return

    raw = p.read_text(encoding="utf-8", errors="replace")
    # 把 "export A=1 export B=2" 这种同一行多个 export 的写法拆开
    raw = re.sub(r"\s+export\s+", "\nexport ", raw)

    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()

        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().upper()  # 统一转大写，兼容 notion_token 这种小写写法
        value = value.strip()
        # 去掉引号，并处理行尾可能跟着的注释
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()

        if key and key not in os.environ:
            os.environ[key] = value


_ID_PATTERN = re.compile(
    r"([0-9a-fA-F]{8})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{12})"
)


def normalize_notion_id(raw: str) -> str:
    """
    把用户贴的 database_id 统一成标准格式。
    支持直接传 32 位 ID，也支持整段 Notion 分享链接，例如：
        <ID>?v=<ID>
        https://www.notion.so/xxxx/<ID>?v=...
    规则：数据库/页面的 ID 是链接里紧跟在页面名之后、"?" 之前的那一段 32 位十六进制串
    （分享链接里 "?v=" 后面那一串是视图 ID，不是数据库 ID，会被忽略）。
    """
    if not raw:
        return raw
    before_query = raw.split("?", 1)[0]
    match = _ID_PATTERN.search(before_query) or _ID_PATTERN.search(raw)
    if not match:
        return raw
    return "-".join(match.groups())

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
RICH_TEXT_LIMIT = 2000   # Notion 单个 text 对象的字符上限
BLOCKS_PER_REQUEST = 100  # Notion 单次请求最多附加的 block 数


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------

def notion_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def chunk_list(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


def split_text(text: str, limit: int = RICH_TEXT_LIMIT):
    """把过长的文本切成多段，避免超过 Notion 单个 text 对象的字符上限"""
    if not text:
        return [""]
    return [text[i:i + limit] for i in range(0, len(text), limit)] or [""]


# ---------------------------------------------------------------------------
# 行内样式解析（**加粗** *斜体* `代码` [文字](链接)）-> Notion rich_text 数组
# ---------------------------------------------------------------------------

_INLINE_PATTERN = re.compile(
    r"(\*\*.+?\*\*|__.+?__|`.+?`|\[.+?\]\(.+?\)|\*.+?\*|_.+?_)"
)


def inline_to_rich_text(text: str):
    """把一段带 Markdown 行内语法的文本，转换成 Notion rich_text 数组"""
    if text is None:
        return []
    text = text.strip("\n")
    if text == "":
        return []

    rich_text = []
    pos = 0
    for m in _INLINE_PATTERN.finditer(text):
        if m.start() > pos:
            rich_text.extend(_plain_rich_text(text[pos:m.start()]))
        token = m.group(0)
        rich_text.extend(_token_to_rich_text(token))
        pos = m.end()
    if pos < len(text):
        rich_text.extend(_plain_rich_text(text[pos:]))

    return rich_text if rich_text else _plain_rich_text(text)


def _plain_rich_text(text: str):
    if text == "":
        return []
    return [
        {"type": "text", "text": {"content": chunk}}
        for chunk in split_text(text)
    ]


def _token_to_rich_text(token: str):
    if token.startswith("**") and token.endswith("**"):
        content = token[2:-2]
        annotations = {"bold": True}
    elif token.startswith("__") and token.endswith("__"):
        content = token[2:-2]
        annotations = {"bold": True}
    elif token.startswith("`") and token.endswith("`"):
        content = token[1:-1]
        annotations = {"code": True}
    elif token.startswith("[") and "](" in token and token.endswith(")"):
        text_part = token[1:token.index("](")]
        url_part = token[token.index("](") + 2:-1]
        return [
            {
                "type": "text",
                "text": {"content": chunk, "link": {"url": url_part} if idx == 0 else None},
            }
            for idx, chunk in enumerate(split_text(text_part))
        ]
    elif token.startswith("*") and token.endswith("*"):
        content = token[1:-1]
        annotations = {"italic": True}
    elif token.startswith("_") and token.endswith("_"):
        content = token[1:-1]
        annotations = {"italic": True}
    else:
        content = token
        annotations = {}

    return [
        {"type": "text", "text": {"content": chunk}, "annotations": annotations}
        for chunk in split_text(content)
    ]


# ---------------------------------------------------------------------------
# Markdown -> Notion blocks
# ---------------------------------------------------------------------------

def parse_front_matter(text: str):
    """解析文件开头的 YAML Front Matter，返回 (属性字典, 去掉 front matter 后的正文)"""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    raw_fm, body = parts[1], parts[2]

    if yaml is not None:
        try:
            data = yaml.safe_load(raw_fm) or {}
            if isinstance(data, dict):
                return data, body.lstrip("\n")
        except Exception:
            pass

    # 简化兜底解析：仅支持 "key: value" 一行一个字段（不支持嵌套结构）
    data = {}
    for line in raw_fm.strip().splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip(), val.strip()
        if val.startswith("[") and val.endswith("]"):
            val = [v.strip().strip('"\'') for v in val[1:-1].split(",") if v.strip()]
        else:
            val = val.strip('"\'')
        data[key] = val
    return data, body.lstrip("\n")


def markdown_to_blocks(md_text: str):
    """把 Markdown 正文转换为 Notion block 列表"""
    blocks = []
    lines = md_text.splitlines()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if stripped == "":
            i += 1
            continue

        # 代码块 ```lang ... ```
        if stripped.startswith("```"):
            lang = stripped[3:].strip() or "plain text"
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # 跳过结尾 ```
            code_text = "\n".join(code_lines)
            blocks.append({
                "object": "block",
                "type": "code",
                "code": {
                    "rich_text": _plain_rich_text(code_text) or [{"type": "text", "text": {"content": ""}}],
                    "language": _normalize_code_lang(lang),
                },
            })
            continue

        # 分割线
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            blocks.append({"object": "block", "type": "divider", "divider": {}})
            i += 1
            continue

        # 标题
        heading_match = re.match(r"^(#{1,3})\s+(.*)", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            content = heading_match.group(2)
            key = f"heading_{level}"
            blocks.append({
                "object": "block",
                "type": key,
                key: {"rich_text": inline_to_rich_text(content)},
            })
            i += 1
            continue

        # 图片 ![alt](url)
        img_match = re.match(r"^!\[.*?\]\((\S+?)(?:\s+\".*?\")?\)$", stripped)
        if img_match:
            url = img_match.group(1)
            if url.startswith("http"):
                blocks.append({
                    "object": "block",
                    "type": "image",
                    "image": {"type": "external", "external": {"url": url}},
                })
            i += 1
            continue

        # 引用
        if stripped.startswith(">"):
            quote_lines = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append({
                "object": "block",
                "type": "quote",
                "quote": {"rich_text": inline_to_rich_text(" ".join(quote_lines))},
            })
            continue

        # 无序列表
        if re.match(r"^[-*+]\s+", stripped):
            content = re.sub(r"^[-*+]\s+", "", stripped)
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": inline_to_rich_text(content)},
            })
            i += 1
            continue

        # 有序列表
        if re.match(r"^\d+[.)]\s+", stripped):
            content = re.sub(r"^\d+[.)]\s+", "", stripped)
            blocks.append({
                "object": "block",
                "type": "numbered_list_item",
                "numbered_list_item": {"rich_text": inline_to_rich_text(content)},
            })
            i += 1
            continue

        # 普通段落（把连续非空行合并成一段）
        para_lines = [stripped]
        i += 1
        while i < n and lines[i].strip() != "" and not _looks_like_block_start(lines[i].strip()):
            para_lines.append(lines[i].strip())
            i += 1
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": inline_to_rich_text(" ".join(para_lines))},
        })

    return blocks


def _looks_like_block_start(stripped: str) -> bool:
    return bool(
        stripped.startswith("```")
        or stripped.startswith("#")
        or stripped.startswith(">")
        or re.match(r"^[-*+]\s+", stripped)
        or re.match(r"^\d+[.)]\s+", stripped)
        or re.match(r"^!\[.*?\]\(.+?\)$", stripped)
        or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped)
    )


_CODE_LANG_MAP = {
    "js": "javascript", "ts": "typescript", "py": "python", "sh": "shell",
    "bash": "shell", "yml": "yaml", "md": "markdown", "": "plain text",
}


def _normalize_code_lang(lang: str) -> str:
    return _CODE_LANG_MAP.get(lang.lower(), lang.lower()) or "plain text"


# ---------------------------------------------------------------------------
# HTML -> Notion blocks
# ---------------------------------------------------------------------------

def html_to_blocks(html_text: str):
    if BeautifulSoup is None:
        print("处理 .html 文件需要 beautifulsoup4：pip install beautifulsoup4 --break-system-packages")
        sys.exit(1)

    soup = BeautifulSoup(html_text, "html.parser")
    container = (
        soup.find("div", class_="article-body")
        or soup.find("div", id="js_content")
        or soup.body
        or soup
    )

    blocks = []
    for el in container.find_all(recursive=False):
        blocks.extend(_html_element_to_blocks(el))
    return blocks


def _html_element_to_blocks(el):
    name = el.name
    text = el.get_text(" ", strip=True)

    if name in ("h1", "h2", "h3"):
        level = int(name[1])
        return [{
            "object": "block",
            "type": f"heading_{level}",
            f"heading_{level}": {"rich_text": _plain_rich_text(text)},
        }]
    if name == "h4" or name == "h5" or name == "h6":
        return [{
            "object": "block",
            "type": "heading_3",
            "heading_3": {"rich_text": _plain_rich_text(text)},
        }]
    if name == "p":
        blocks = []
        img = el.find("img")
        if img and img.get("src", "").startswith("http"):
            blocks.append({
                "object": "block",
                "type": "image",
                "image": {"type": "external", "external": {"url": img["src"]}},
            })
        if text:
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": _plain_rich_text(text)},
            })
        return blocks
    if name == "img":
        src = el.get("src", "")
        if src.startswith("http"):
            return [{
                "object": "block",
                "type": "image",
                "image": {"type": "external", "external": {"url": src}},
            }]
        return []
    if name == "blockquote":
        return [{
            "object": "block",
            "type": "quote",
            "quote": {"rich_text": _plain_rich_text(text)},
        }]
    if name in ("pre", "code"):
        return [{
            "object": "block",
            "type": "code",
            "code": {
                "rich_text": _plain_rich_text(text) or [{"type": "text", "text": {"content": ""}}],
                "language": "plain text",
            },
        }]
    if name == "hr":
        return [{"object": "block", "type": "divider", "divider": {}}]
    if name == "ul":
        return [
            {
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": _plain_rich_text(li.get_text(" ", strip=True))},
            }
            for li in el.find_all("li", recursive=False)
        ]
    if name == "ol":
        return [
            {
                "object": "block",
                "type": "numbered_list_item",
                "numbered_list_item": {"rich_text": _plain_rich_text(li.get_text(" ", strip=True))},
            }
            for li in el.find_all("li", recursive=False)
        ]
    if text:
        return [{
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": _plain_rich_text(text)},
        }]
    return []


# ---------------------------------------------------------------------------
# Notion 数据库 schema 相关
# ---------------------------------------------------------------------------

def get_database_schema(token: str, database_id: str) -> dict:
    resp = requests.get(
        f"{NOTION_API}/databases/{database_id}",
        headers=notion_headers(token),
        timeout=15,
    )
    if resp.status_code != 200:
        print(f"读取数据库结构失败（HTTP {resp.status_code}）：{resp.text}")
        sys.exit(1)
    return resp.json()


def find_title_property(schema: dict) -> str:
    for name, conf in schema.get("properties", {}).items():
        if conf.get("type") == "title":
            return name
    return "Name"


def build_property_value(prop_type: str, value):
    """把 Python 原生值，按 Notion 属性类型转换成 API 需要的结构"""
    if value is None:
        return None

    if prop_type == "title":
        text = value if isinstance(value, str) else str(value)
        return {"title": _plain_rich_text(text) or [{"type": "text", "text": {"content": ""}}]}

    if prop_type == "rich_text":
        text = value if isinstance(value, str) else str(value)
        return {"rich_text": _plain_rich_text(text)}

    if prop_type == "select":
        return {"select": {"name": str(value)}}

    if prop_type == "multi_select":
        items = value if isinstance(value, list) else [v.strip() for v in str(value).split(",") if v.strip()]
        return {"multi_select": [{"name": str(v)} for v in items]}

    if prop_type == "status":
        return {"status": {"name": str(value)}}

    if prop_type == "number":
        try:
            return {"number": float(value)}
        except (TypeError, ValueError):
            return None

    if prop_type == "checkbox":
        if isinstance(value, bool):
            b = value
        else:
            b = str(value).strip().lower() in ("true", "1", "yes", "是")
        return {"checkbox": b}

    if prop_type == "date":
        return {"date": {"start": str(value)}}

    if prop_type == "url":
        return {"url": str(value)}

    if prop_type == "email":
        return {"email": str(value)}

    if prop_type == "phone_number":
        return {"phone_number": str(value)}

    # 不支持自动写入的类型（people / relation / files / formula / rollup 等）直接跳过
    return None


def build_properties(schema: dict, title_text: str, extra_props: dict):
    props_schema = schema.get("properties", {})
    title_prop_name = find_title_property(schema)

    payload = {title_prop_name: build_property_value("title", title_text)}

    for name, raw_value in (extra_props or {}).items():
        if name not in props_schema:
            print(f"  ! 跳过未知属性 \"{name}\"（数据库里没有这一列）")
            continue
        prop_type = props_schema[name]["type"]
        value = build_property_value(prop_type, raw_value)
        if value is None:
            print(f"  ! 跳过属性 \"{name}\"（类型 {prop_type} 暂不支持自动写入，或值无法转换）")
            continue
        payload[name] = value

    return payload


# ---------------------------------------------------------------------------
# 创建页面
# ---------------------------------------------------------------------------

def create_page(token: str, database_id: str, properties: dict, blocks: list) -> dict:
    first_batch, rest = blocks[:BLOCKS_PER_REQUEST], blocks[BLOCKS_PER_REQUEST:]

    resp = requests.post(
        f"{NOTION_API}/pages",
        headers=notion_headers(token),
        json={
            "parent": {"database_id": database_id},
            "properties": properties,
            "children": first_batch,
        },
        timeout=30,
    )
    if resp.status_code not in (200, 201):
        print(f"创建页面失败（HTTP {resp.status_code}）：{resp.text}")
        sys.exit(1)
    page = resp.json()
    page_id = page["id"]

    for batch in chunk_list(rest, BLOCKS_PER_REQUEST):
        r = requests.patch(
            f"{NOTION_API}/blocks/{page_id}/children",
            headers=notion_headers(token),
            json={"children": batch},
            timeout=30,
        )
        if r.status_code != 200:
            print(f"追加正文内容失败（HTTP {r.status_code}）：{r.text}")
            sys.exit(1)

    return page


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    # 先加载 .env（如果存在），再读取环境变量作为命令行参数默认值
    env_file_arg = "--env-file"
    default_env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_file_arg in sys.argv:
        idx = sys.argv.index(env_file_arg)
        if idx + 1 < len(sys.argv):
            default_env_path = sys.argv[idx + 1]
    load_env_file(default_env_path)

    parser = argparse.ArgumentParser(description="将 Markdown/HTML 文档写入 Notion 数据库")
    parser.add_argument("input", help="本地 .md 或 .html 文件路径")
    parser.add_argument("--token", default=os.environ.get("NOTION_TOKEN"),
                         help="Notion Integration Token（默认读取 .env 或环境变量 NOTION_TOKEN）")
    parser.add_argument("--database-id", default=os.environ.get("NOTION_DATABASE_ID"),
                         help="目标数据库 ID（默认读取 .env 或环境变量 NOTION_DATABASE_ID）")
    parser.add_argument("--title", help="页面标题，默认取 Front Matter 的 title 或文件名")
    parser.add_argument("--props", help='额外属性，JSON 字符串，如 \'{"标签":["AI","效率"],"状态":"已发布"}\'')
    parser.add_argument("--env-file", default=default_env_path, help="指定 .env 文件路径（默认 Notion/.env）")
    args = parser.parse_args()

    if not args.token:
        print("缺少 Notion Token，请用 --token 传入，或设置环境变量 NOTION_TOKEN")
        sys.exit(1)
    if not args.database_id:
        print("缺少数据库 ID，请用 --database-id 传入，或设置环境变量 NOTION_DATABASE_ID")
        sys.exit(1)

    normalized_id = normalize_notion_id(args.database_id)
    if normalized_id != args.database_id.strip():
        print(f"已从提供的内容中提取出数据库 ID：{normalized_id}")
    args.database_id = normalized_id

    path = Path(args.input)
    if not path.exists():
        print(f"文件不存在：{path}")
        sys.exit(1)

    raw_text = path.read_text(encoding="utf-8", errors="replace")
    ext = path.suffix.lower()

    front_matter = {}
    if ext in (".md", ".markdown"):
        front_matter, body = parse_front_matter(raw_text)
        blocks = markdown_to_blocks(body)
    elif ext in (".html", ".htm"):
        blocks = html_to_blocks(raw_text)
    else:
        print(f"暂不支持的文件类型：{ext}（目前支持 .md / .html）")
        sys.exit(1)

    title_text = (
        args.title
        or front_matter.get("title")
        or front_matter.get("标题")
        or path.stem
    )

    extra_props = dict(front_matter)
    extra_props.pop("title", None)
    extra_props.pop("标题", None)
    if args.props:
        try:
            cli_props = json.loads(args.props)
        except json.JSONDecodeError as e:
            print(f"--props 不是合法的 JSON：{e}")
            sys.exit(1)
        extra_props.update(cli_props)

    print(f"正在读取数据库结构：{args.database_id}")
    schema = get_database_schema(args.token, args.database_id)

    properties = build_properties(schema, title_text, extra_props)

    print(f"标题：{title_text}")
    print(f"共解析出 {len(blocks)} 个内容块，正在写入 Notion ...")

    page = create_page(args.token, args.database_id, properties, blocks)

    page_url = page.get("url", "")
    print(f"\n✅ 已成功写入 Notion 数据库")
    if page_url:
        print(f"页面链接：{page_url}")


if __name__ == "__main__":
    main()
