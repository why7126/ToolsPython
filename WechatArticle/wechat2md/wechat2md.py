#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wechat2md.py
将指定的微信公众号文章链接自动转换为 Markdown 文件。

用法：
    python wechat2md.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" -o output.md
    python wechat2md.py "https://mp.weixin.qq.com/s/xxxxxxxxxxxx" --download-images

依赖：
    pip install requests beautifulsoup4 html2text --break-system-packages
"""

import argparse
import os
import re
import sys
import time
import hashlib
from urllib.parse import urljoin, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
    import html2text
except ImportError as e:
    print(f"缺少依赖库：{e}\n请先运行：pip install requests beautifulsoup4 html2text --break-system-packages")
    sys.exit(1)

# ---------------------------------------------------------------------------
# 解决 Windows 控制台打印中文乱码问题：强制标准输出使用 UTF-8
# （如果当前环境不支持 reconfigure，比如极老版本 Python，静默忽略即可）
# ---------------------------------------------------------------------------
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
    """下载文章 HTML 源码，尽量准确地判断编码，避免中文乱码"""
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    raw = resp.content

    # 微信文章页面固定使用 UTF-8，但优先尝试从 HTML 的 <meta charset> 里确认，
    # 避免 requests/chardet 误判成 GBK 等编码导致中文乱码。
    encoding = None
    head_bytes = raw[:2000]
    match = re.search(
        rb'charset=["\']?\s*([a-zA-Z0-9_\-]+)', head_bytes, re.IGNORECASE
    )
    if match:
        encoding = match.group(1).decode("ascii", errors="ignore").strip().lower()

    candidates = [encoding, "utf-8", resp.apparent_encoding, "gb18030"]
    for enc in candidates:
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue

    # 兜底：忽略无法解码的字节，保证脚本不中断
    return raw.decode("utf-8", errors="ignore")


def clean_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", name).strip()
    return name[:80] if name else "wechat_article"


def download_image(img_url: str, save_dir: str, session: requests.Session) -> str:
    """下载图片到本地，返回相对路径；失败则返回原始 URL"""
    try:
        os.makedirs(save_dir, exist_ok=True)
        resp = session.get(img_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        if "png" in content_type:
            ext = ".png"
        elif "gif" in content_type:
            ext = ".gif"
        elif "webp" in content_type:
            ext = ".webp"
        else:
            ext = ".jpg"
        filename = hashlib.md5(img_url.encode("utf-8")).hexdigest()[:16] + ext
        filepath = os.path.join(save_dir, filename)
        with open(filepath, "wb") as f:
            f.write(resp.content)
        return os.path.join(os.path.basename(save_dir), filename)
    except Exception as e:
        print(f"  ! 图片下载失败：{img_url}  ({e})")
        return img_url


def extract_article(html: str):
    """从 HTML 中提取标题、作者、发布时间、正文节点"""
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
        # 兜底：有些页面结构不同，尝试常见容器
        content_div = soup.find("div", class_="rich_media_content")

    return title, author, publish_time, content_div


def process_images(content_div, base_url: str, download_images: bool, image_dir: str):
    """处理正文中的图片标签：把 data-src 补到 src，可选下载到本地"""
    if content_div is None:
        return

    session = requests.Session()
    imgs = content_div.find_all("img")
    for i, img in enumerate(imgs, 1):
        real_src = img.get("data-src") or img.get("src") or ""
        if not real_src:
            continue
        real_src = urljoin(base_url, real_src)

        if download_images:
            print(f"  下载图片 {i}/{len(imgs)}: {real_src}")
            local_path = download_image(real_src, image_dir, session)
            img["src"] = local_path
        else:
            img["src"] = real_src

        # 去掉懒加载相关属性，避免转换时产生干扰
        for attr in ("data-src", "data-backh", "data-backw", "data-ratio", "data-w"):
            if img.has_attr(attr):
                del img[attr]


def html_to_markdown(content_div) -> str:
    """把正文 HTML 转成 Markdown 文本"""
    if content_div is None:
        return "*未能提取到正文内容，请检查文章链接是否有效，或微信页面结构是否已变更。*"

    converter = html2text.HTML2Text()
    converter.body_width = 0          # 不自动折行
    converter.ignore_links = False
    converter.ignore_images = False
    converter.protect_links = True
    converter.unicode_snob = True
    return converter.handle(str(content_div))


def build_markdown(title: str, author: str, publish_time: str, url: str, body_md: str) -> str:
    lines = [f"# {title}", ""]
    meta_parts = []
    if author:
        meta_parts.append(f"作者：{author}")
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


def main():
    parser = argparse.ArgumentParser(description="将微信公众号文章转换为 Markdown 文件")
    parser.add_argument("url", help="微信公众号文章链接，例如 https://mp.weixin.qq.com/s/xxxx")
    parser.add_argument("-o", "--output", help="输出的 Markdown 文件路径（默认根据标题自动命名）")
    parser.add_argument(
        "--download-images",
        action="store_true",
        help="将文章中的图片下载到本地（默认只保留微信原始图片链接）",
    )
    parser.add_argument(
        "--image-dir",
        default=None,
        help="图片保存目录（默认与输出文件同名的 _images 文件夹）",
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

    output_path = args.output or (clean_filename(title) + ".md")
    image_dir = args.image_dir or (os.path.splitext(output_path)[0] + "_images")

    process_images(content_div, args.url, args.download_images, image_dir)

    body_md = html_to_markdown(content_div)
    markdown_text = build_markdown(title, author, publish_time, args.url, body_md)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(markdown_text)

    print(f"\n✅ 转换完成，已保存至：{output_path}")
    if args.download_images:
        print(f"图片已保存至：{image_dir}")


if __name__ == "__main__":
    main()
