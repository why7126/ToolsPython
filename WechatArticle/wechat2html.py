#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wechat2html.py
将指定的微信公众号文章链接转换为一个自包含的单文件 HTML
（图片默认以 base64 内嵌，脱离网络也能正常打开查看）。

用法：
    python wechat2html.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx"
    python wechat2html.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" -o article.html
    python wechat2html.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" --no-inline-images

依赖：
    pip install requests beautifulsoup4 --break-system-packages
"""

import argparse
import base64
import mimetypes
import os
import re
import sys
from urllib.parse import urljoin, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError as e:
    print(f"缺少依赖库：{e}\n请先运行：pip install requests beautifulsoup4 --break-system-packages")
    sys.exit(1)

# 强制标准输出使用 UTF-8，避免 Windows 控制台打印中文乱码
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
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", name).strip()
    return name[:80] if name else "wechat_article"


def extract_article(html: str):
    """提取标题、作者、发布时间、正文节点"""
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("h1", id="activity-name") or soup.find("h1", class_="rich_media_title")
    title = title_tag.get_text(strip=True) if title_tag else "未命名文章"

    author_tag = (
        soup.find("a", id="js_name")
        or soup.find("span", class_="rich_media_meta rich_media_meta_text")
        or soup.find("strong", class_="profile_nickname")
    )
    author = author_tag.get_text(strip=True) if author_tag else ""

    time_tag = soup.find("em", id="publish_time") or soup.find(id="publish_time")
    publish_time = time_tag.get_text(strip=True) if time_tag else ""

    content_div = soup.find("div", id="js_content")
    if content_div is None:
        content_div = soup.find("div", class_="rich_media_content")

    strip_hidden_style(content_div)

    return title, author, publish_time, content_div


def strip_hidden_style(content_div):
    """
    微信正文容器 <div id="js_content"> 自带 style="visibility: hidden; opacity: 0;"，
    这是微信用来做"页面加载完后渐显"的效果，依赖它自己的 JS 才会改回可见。
    我们抓取的是静态 HTML，没有那段 JS，如果照抄这个内联样式，
    生成的页面看起来就会像"没有内容"（其实内容都在，只是被隐藏了）。
    这里直接把这类隐藏相关的样式清掉。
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


def image_to_data_uri(img_url: str, session: requests.Session) -> str:
    """下载图片并转成 base64 data URI；失败返回原链接"""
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


def process_images(content_div, base_url: str, inline_images: bool):
    """把 data-src 补到 src；可选把图片内嵌为 base64"""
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
        # 避免懒加载 class 影响显示
        if img.has_attr("class"):
            del img["class"]


PAGE_TEMPLATE = """<!DOCTYPE html>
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
  /* 兜底：防止微信原始内联样式（渐显动画用）导致正文不可见 */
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


def build_html(title: str, author: str, publish_time: str, url: str, content_div) -> str:
    meta_parts = []
    if author:
        meta_parts.append(f"作者：{author}")
    if publish_time:
        meta_parts.append(f"发布时间：{publish_time}")
    meta_parts.append(f'原文链接：<a href="{url}" target="_blank" rel="noopener">{url}</a>')
    meta = " ｜ ".join(meta_parts)

    content_html = str(content_div) if content_div is not None else (
        "<p><em>未能提取到正文内容，请检查文章链接是否有效，或微信页面结构是否已变更。</em></p>"
    )

    return PAGE_TEMPLATE.format(title=title, meta=meta, content=content_html)


def main():
    parser = argparse.ArgumentParser(description="将微信公众号文章转换为单文件 HTML")
    parser.add_argument("url", help="微信公众号文章链接，例如 https://mp.weixin.qq.com/s/xxxx")
    parser.add_argument("-o", "--output", help="输出的 HTML 文件路径（默认根据标题自动命名）")
    parser.add_argument(
        "--no-inline-images",
        action="store_true",
        help="不内嵌图片为 base64，只保留原始图片链接（生成文件更小，但离线/链接失效时图片会显示不出来）",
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

    title, author, publish_time, content_div = extract_article(html)
    print(f"标题：{title}")
    if author:
        print(f"作者：{author}")

    inline_images = not args.no_inline_images
    process_images(content_div, args.url, inline_images)

    output_path = args.output or (clean_filename(title) + ".html")
    html_out = build_html(title, author, publish_time, args.url, content_div)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_out)

    size_kb = os.path.getsize(output_path) / 1024
    print(f"\n✅ 转换完成，已保存至：{output_path}（{size_kb:.1f} KB）")
    if inline_images:
        print("（图片已内嵌为 base64，文件可离线独立打开）")


if __name__ == "__main__":
    main()
