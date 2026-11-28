#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wechat_archiver.py
给定一个微信公众号文章 URL，自动完成：
    1. 在指定目录下创建以文章标题命名的子目录（已存在则跳过整个流程，不覆盖）。
    2. 在该子目录下生成三个文件：
         - article_meta.md   文章标题 / URL / 是否原创 / 发布时间（yyyymmdd hh:mm）
         - article.md        文章正文转换后的 Markdown
         - article.html      文章正文转换后的单文件 HTML（图片以 base64 内嵌，离线可看）

用法：
    python wechat_archiver.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx"
    python wechat_archiver.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" --output-dir ./archive
    python wechat_archiver.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" --download-images-for-md

依赖：
    pip install requests beautifulsoup4 html2text --break-system-packages
"""

import argparse
import base64
import hashlib
import mimetypes
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
    import html2text
except ImportError as e:
    print(f"缺少依赖库：{e}\n请先运行：pip install requests beautifulsoup4 html2text --break-system-packages")
    sys.exit(1)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Referer": "https://mp.weixin.qq.com/",
}


# ---------------------------------------------------------------------------
# 抓取与基础解析
# ---------------------------------------------------------------------------

def fetch_html(url: str, timeout: int = 15) -> str:
    """下载文章 HTML 源码，尽量准确判断编码，避免中文乱码"""
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    raw = resp.content

    encoding = None
    match = re.search(rb'charset=["\']?\s*([a-zA-Z0-9_\-]+)', raw[:2000], re.IGNORECASE)
    if match:
        encoding = match.group(1).decode("ascii", errors="ignore").strip().lower()

    for enc in (encoding, "utf-8", resp.apparent_encoding, "gb18030"):
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="ignore")


def clean_filename(name: str) -> str:
    """清理标题中的非法字符，用作目录/文件名"""
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", name).strip()
    name = re.sub(r"\s+", " ", name)
    name = name.rstrip(". ")  # Windows 不允许目录名以点或空格结尾
    return name[:100] if name else "wechat_article"


def strip_hidden_style(content_div):
    """
    微信正文容器自带 style="visibility: hidden; opacity: 0;"（页面加载后由微信自己的 JS
    改回可见），静态抓取时如果原样保留会导致正文"看起来是空的"，这里主动清除。
    """
    if content_div is None:
        return
    if content_div.has_attr("style"):
        style = content_div["style"]
        style = re.sub(r'visibility\s*:\s*hidden\s*;?', "", style, flags=re.IGNORECASE)
        style = re.sub(r'opacity\s*:\s*0(\.\d+)?\s*;?', "", style, flags=re.IGNORECASE)
        content_div["style"] = style.strip()
        if not content_div["style"]:
            del content_div["style"]


def extract_article(html: str):
    """从 HTML 中提取标题、公众号名称、发布时间原始文本、正文节点"""
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("h1", id="activity-name") or soup.find("h1", class_="rich_media_title")
    title = title_tag.get_text(strip=True) if title_tag else "未命名文章"

    # 公众号名称（账号昵称，例如"八零后闲观"）
    account_tag = (
        soup.find("a", id="js_name")
        or soup.find("strong", class_="profile_nickname")
    )
    account_name = account_tag.get_text(strip=True) if account_tag else ""

    time_tag = soup.find("em", id="publish_time") or soup.find(id="publish_time")
    publish_time_raw = time_tag.get_text(strip=True) if time_tag else ""

    content_div = soup.find("div", id="js_content")
    if content_div is None:
        content_div = soup.find("div", class_="rich_media_content")
    strip_hidden_style(content_div)

    return title, account_name, publish_time_raw, content_div


def extract_original_author(html: str, soup: BeautifulSoup, account_name: str) -> str:
    """
    提取"原创作者"（文章署名的实际作者，可能和公众号昵称不同，也可能相同）。
    优先级：
        1. 页面里单独的作者署名节点 #js_author_name
        2. <meta name="author" content="...">
        3. meta_content 区域里，不是账号昵称本身的 rich_media_meta_text 文本
        4. 都取不到时，如果文章带有原创标识，退化为使用公众号昵称本身
    找不到任何依据则返回空字符串（由调用方显示为"未知"）。
    """
    author_tag = soup.find(id="js_author_name")
    if author_tag:
        text = author_tag.get_text(strip=True)
        if text:
            return text

    meta_author = soup.find("meta", attrs={"name": "author"})
    if meta_author and meta_author.get("content"):
        return meta_author["content"].strip()

    for span in soup.find_all("span", class_="rich_media_meta_text"):
        text = span.get_text(strip=True)
        if text and text != account_name:
            return text

    if account_name and _has_original_marker(html):
        return account_name

    return ""


def _has_original_marker(html: str) -> bool:
    """页面内是否带有"原创"标识（用于在拿不到独立署名时判断能否退化用公众号昵称代替）"""
    if re.search(r"var\s+is_original\s*=\s*['\"]?1", html):
        return True
    if re.search(r'class="original_tag_ico"', html) or "copyright_logo" in html:
        return True
    if re.search(r'id="js_tags_preview_toast"[^>]*>\s*原创', html):
        return True
    return False


def extract_description(soup: BeautifulSoup) -> str:
    """提取文章摘要（og:description / description meta 标签）"""
    for attrs in ({"property": "og:description"}, {"name": "description"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def extract_cover_image(soup: BeautifulSoup) -> str:
    """提取文章封面图 URL（og:image meta 标签）"""
    tag = soup.find("meta", attrs={"property": "og:image"})
    if tag and tag.get("content"):
        return tag["content"].strip()
    return ""


def extract_publish_time(html: str, publish_time_raw: str) -> str:
    """
    提取发布时间，统一格式化为 yyyymmdd hh:mm。
    优先从页面里的时间戳变量取（最可靠），取不到再尝试解析 em#publish_time 里的文本。
    解析失败则返回空字符串。
    """
    # 微信页面常见内嵌变量：createTime / oriCreateTime，值为 10 位（秒）或 13 位（毫秒）Unix 时间戳
    m = re.search(r"var\s+(?:createTime|oriCreateTime)\s*=\s*['\"](\d{10,13})['\"]", html)
    if m:
        ts = int(m.group(1))
        if ts > 10 ** 12:
            ts //= 1000
        try:
            dt = datetime.fromtimestamp(ts)
            return dt.strftime("%Y%m%d %H:%M")
        except (OSError, OverflowError, ValueError):
            pass

    if publish_time_raw:
        m2 = re.search(
            r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})(?:\D+(\d{1,2}):(\d{2}))?",
            publish_time_raw,
        )
        if m2:
            y, mo, d, h, mi = m2.groups()
            h = h or "00"
            mi = mi or "00"
            try:
                dt = datetime(int(y), int(mo), int(d), int(h), int(mi))
                return dt.strftime("%Y%m%d %H:%M")
            except ValueError:
                pass

    return ""


# ---------------------------------------------------------------------------
# 生成 article.md（正文转 Markdown，图片保留原始链接）
# ---------------------------------------------------------------------------

def process_images_for_markdown(content_div, base_url: str):
    if content_div is None:
        return
    for img in content_div.find_all("img"):
        real_src = img.get("data-src") or img.get("src") or ""
        if not real_src:
            continue
        img["src"] = urljoin(base_url, real_src)
        for attr in ("data-src", "data-backh", "data-backw", "data-ratio", "data-w"):
            if img.has_attr(attr):
                del img[attr]


def html_to_markdown(content_div) -> str:
    if content_div is None:
        return "*未能提取到正文内容，请检查文章链接是否有效，或微信页面结构是否已变更。*"
    converter = html2text.HTML2Text()
    converter.body_width = 0
    converter.ignore_links = False
    converter.ignore_images = False
    converter.protect_links = True
    converter.unicode_snob = True
    return converter.handle(str(content_div))


def build_markdown_doc(title: str, account_name: str, publish_time: str, url: str, body_md: str) -> str:
    lines = [f"# {title}", ""]
    meta_parts = []
    if account_name:
        meta_parts.append(f"公众号：{account_name}")
    if publish_time:
        meta_parts.append(f"发布时间：{publish_time}")
    meta_parts.append(f"原文链接：{url}")
    lines.append("> " + " | ".join(meta_parts))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(body_md.strip())
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 生成 article.html（正文转单文件 HTML，图片 base64 内嵌）
# ---------------------------------------------------------------------------

def image_to_data_uri(img_url: str, session: requests.Session) -> str:
    try:
        resp = session.get(img_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "").split(";")[0].strip()
        if not content_type or not content_type.startswith("image/"):
            guessed, _ = mimetypes.guess_type(img_url)
            content_type = guessed or "image/jpeg"
        b64 = base64.b64encode(resp.content).decode("ascii")
        return f"data:{content_type};base64,{b64}"
    except Exception as e:
        print(f"  ! 图片处理失败，将保留原始链接：{img_url}  ({e})")
        return img_url


def process_images_for_html(content_div, base_url: str, inline_images: bool):
    if content_div is None:
        return
    imgs = content_div.find_all("img")
    if not imgs:
        return
    session = requests.Session() if inline_images else None
    for i, img in enumerate(imgs, 1):
        real_src = img.get("data-src") or img.get("src") or ""
        if not real_src:
            continue
        real_src = urljoin(base_url, real_src)
        if inline_images:
            print(f"  内嵌图片 {i}/{len(imgs)}: {real_src}")
            img["src"] = image_to_data_uri(real_src, session)
        else:
            img["src"] = real_src
        for attr in ("data-src", "data-backh", "data-backw", "data-ratio", "data-w", "data-type"):
            if img.has_attr(attr):
                del img[attr]
        if img.has_attr("class"):
            del img["class"]


HTML_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  body {{
    max-width: 760px;
    margin: 40px auto;
    padding: 0 20px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                 "Microsoft YaHei", Helvetica, Arial, sans-serif;
    line-height: 1.75;
    color: #1a1a1a;
    background: #fff;
    word-wrap: break-word;
  }}
  h1.article-title {{
    font-size: 26px;
    line-height: 1.4;
    margin-bottom: 8px;
  }}
  .article-meta {{
    color: #888;
    font-size: 13px;
    margin-bottom: 24px;
    padding-bottom: 16px;
    border-bottom: 1px solid #eee;
  }}
  .article-meta a {{
    color: #576b95;
    text-decoration: none;
  }}
  #js_content img,
  .article-body img {{
    max-width: 100%;
    height: auto;
    display: block;
    margin: 10px auto;
  }}
  #js_content p,
  .article-body p {{
    margin: 0 0 1em 0;
  }}
  pre, code {{
    white-space: pre-wrap;
    word-break: break-all;
  }}
  #js_content,
  .article-body {{
    visibility: visible !important;
    opacity: 1 !important;
  }}
</style>
</head>
<body>
<h1 class="article-title">{title}</h1>
<div class="article-meta">{meta}</div>
<div class="article-body">
{content}
</div>
</body>
</html>
"""


def build_html_doc(title: str, account_name: str, publish_time: str, url: str, content_div) -> str:
    meta_parts = []
    if account_name:
        meta_parts.append(f"公众号：{account_name}")
    if publish_time:
        meta_parts.append(f"发布时间：{publish_time}")
    meta_parts.append(f'原文链接：<a href="{url}" target="_blank" rel="noopener">{url}</a>')
    meta = " ｜ ".join(meta_parts)

    content_html = str(content_div) if content_div is not None else (
        "<p><em>未能提取到正文内容，请检查文章链接是否有效，或微信页面结构是否已变更。</em></p>"
    )
    return HTML_PAGE_TEMPLATE.format(title=title, meta=meta, content=content_html)


# ---------------------------------------------------------------------------
# article_meta.md
# ---------------------------------------------------------------------------

def build_meta_doc(
    title: str,
    url: str,
    account_name: str,
    original_author: str,
    publish_time: str,
    description: str = "",
    cover_image: str = "",
    archived_at: str = "",
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- 标题：{title}",
        f"- 公众号：{account_name if account_name else '未知'}",
        f"- 原创作者：{original_author if original_author else '未知'}",
        f"- URL：{url}",
        f"- 发布时间：{publish_time if publish_time else '未知'}",
    ]
    if description:
        lines.append(f"- 摘要：{description}")
    if cover_image:
        lines.append(f"- 封面图：{cover_image}")
    if archived_at:
        lines.append(f"- 抓取时间：{archived_at}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="归档微信公众号文章：建目录 + 元数据 + Markdown + 单文件 HTML")
    parser.add_argument("url", help="微信公众号文章链接，例如 https://mp.weixin.qq.com/s/xxxx")
    parser.add_argument("--output-dir", default=".", help="存放文章子目录的根目录（默认当前目录）")
    parser.add_argument(
        "--download-images-for-md",
        action="store_true",
        help="article.md 中的图片默认保留微信原始链接；加此参数则会下载到子目录下的 images 文件夹并改成相对路径",
    )
    parser.add_argument(
        "--no-inline-images-for-html",
        action="store_true",
        help="article.html 默认把图片内嵌为 base64；加此参数则只保留原始图片链接（文件更小，但离线时图片打不开）",
    )
    args = parser.parse_args()

    parsed = urlparse(args.url)
    if "mp.weixin.qq.com" not in parsed.netloc:
        print("警告：该链接看起来不是微信公众号文章链接，脚本仍会尝试解析。")

    print(f"正在获取文章：{args.url}")
    try:
        html = fetch_html(args.url)
    except requests.RequestException as e:
        print(f"下载失败：{e}")
        sys.exit(1)

    title, account_name, publish_time_raw, _ = extract_article(html)
    meta_soup = BeautifulSoup(html, "html.parser")
    original_author = extract_original_author(html, meta_soup, account_name)
    description = extract_description(meta_soup)
    cover_image = extract_cover_image(meta_soup)
    publish_time = extract_publish_time(html, publish_time_raw)
    archived_at = datetime.now().strftime("%Y%m%d %H:%M")

    print(f"标题：{title}")
    if account_name:
        print(f"公众号：{account_name}")
    print(f"原创作者：{original_author or '未知'}")
    print(f"发布时间：{publish_time or '未知'}")

    article_dir = Path(args.output_dir) / clean_filename(title)
    if article_dir.exists():
        print(f"目录已存在，将覆盖：{article_dir}")
    article_dir.mkdir(parents=True, exist_ok=True)
    print(f"目录：{article_dir}")

    # 1) article_meta.md
    meta_text = build_meta_doc(
        title, args.url, account_name, original_author, publish_time,
        description, cover_image, archived_at,
    )
    (article_dir / "article_meta.md").write_text(meta_text, encoding="utf-8")
    print("已生成 article_meta.md")

    # 2) article.md（正文重新解析一份独立的 soup，避免和 html 版本的图片处理互相干扰）
    _, _, _, content_div_md = extract_article(html)
    if args.download_images_for_md:
        image_dir = article_dir / "images"
        session = requests.Session()
        imgs = content_div_md.find_all("img") if content_div_md is not None else []
        for i, img in enumerate(imgs, 1):
            real_src = img.get("data-src") or img.get("src") or ""
            if not real_src:
                continue
            real_src = urljoin(args.url, real_src)
            print(f"  下载图片 {i}/{len(imgs)}: {real_src}")
            image_dir.mkdir(exist_ok=True)
            try:
                resp = session.get(real_src, headers=HEADERS, timeout=15)
                resp.raise_for_status()
                ext = mimetypes.guess_extension(resp.headers.get("Content-Type", "").split(";")[0]) or ".jpg"
                filename = hashlib.md5(real_src.encode("utf-8")).hexdigest()[:16] + ext
                (image_dir / filename).write_bytes(resp.content)
                img["src"] = f"images/{filename}"
            except Exception as e:
                print(f"  ! 图片下载失败：{real_src}  ({e})")
                img["src"] = real_src
            for attr in ("data-src", "data-backh", "data-backw", "data-ratio", "data-w"):
                if img.has_attr(attr):
                    del img[attr]
    else:
        process_images_for_markdown(content_div_md, args.url)

    body_md = html_to_markdown(content_div_md)
    markdown_text = build_markdown_doc(title, account_name, publish_time, args.url, body_md)
    (article_dir / "article.md").write_text(markdown_text, encoding="utf-8")
    print("已生成 article.md")

    # 3) article.html（单独再解析一份独立的 soup）
    _, _, _, content_div_html = extract_article(html)
    inline_images = not args.no_inline_images_for_html
    process_images_for_html(content_div_html, args.url, inline_images)
    html_text = build_html_doc(title, account_name, publish_time, args.url, content_div_html)
    (article_dir / "article.html").write_text(html_text, encoding="utf-8")
    print("已生成 article.html")

    print(f"\n✅ 归档完成：{article_dir}")


if __name__ == "__main__":
    main()
