#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
喔图(alltuu.com)相册原图下载器

用法:
    python alltuu_downloader.py "<相册URL>" [下载目录]

依赖:
    pip install requests playwright
    playwright install chromium

原理:
    1. 用无头浏览器(模拟手机)打开相册页，自动下滑加载全部照片；
    2. 同时监听所有接口响应(JSON)并扫描页面 DOM，收集全部图片地址；
    3. 去掉地址上的缩略图/水印/样式参数，还原为原图地址下载；
       原图不可访问时自动回退到页面给出的地址。

说明:
    仅下载你本来就有权访问的相册；脚本不会绕过喔图的权限/付费/密码限制。
"""
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, unquote

import requests
from playwright.sync_api import sync_playwright

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".heic")
# 明显不是相册照片的地址关键字(头像、图标、二维码等)
SKIP_KEYWORDS = ("avatar", "logo", "icon", "qrcode", "qr_code", "favicon",
                 "sprite", "emoji", "banner", "/static/", "loading")
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1")

URL_RE = re.compile(r"""(?:https?:)?//[^\s"'<>\\()]+""", re.I)

SCROLL_JS = """
() => {
  window.scrollTo(0, document.documentElement.scrollHeight);
  document.querySelectorAll('*').forEach(e => {
    if (e.scrollHeight > e.clientHeight + 50) {
      const oy = getComputedStyle(e).overflowY;
      if (oy === 'auto' || oy === 'scroll') e.scrollTop = e.scrollHeight;
    }
  });
}
"""

DOM_JS = """
() => {
  const out = [];
  document.querySelectorAll('img').forEach(i => {
    ['src','data-src','data-original','data-lazy-src'].forEach(k => {
      const v = i.getAttribute(k); if (v) out.push(v);
    });
  });
  document.querySelectorAll('*').forEach(e => {
    const bg = getComputedStyle(e).backgroundImage;
    if (bg && bg.startsWith('url(')) out.push(bg.slice(4, -1).replace(/["']/g, ''));
  });
  return out;
}
"""


# ---------------------------------------------------------------- 工具函数
def default_dir_name(url: str) -> str:
    """从链接提取相册ID -> album-<id>；取不到则用 YYYYMMDDHH。"""
    m = re.search(r"/album/([0-9A-Za-z_-]+)", urlsplit(url).path)
    if m:
        return f"album-{m.group(1)}"
    return datetime.now().strftime("%Y%m%d%H")


def normalize(u: str) -> str:
    u = u.strip().replace("\\/", "/")
    if u.startswith("//"):
        u = "https:" + u
    return u


def is_photo_url(u: str) -> bool:
    if not u.lower().startswith(("http://", "https://")):
        return False
    path = unquote(urlsplit(u).path).lower().split("!")[0]
    if not path.endswith(IMG_EXTS):
        return False
    return not any(k in u.lower() for k in SKIP_KEYWORDS)


def to_original(u: str) -> str:
    """去掉缩略图/水印/样式参数(?x-oss-process=...、!style 等)，得到原图地址。"""
    p = urlsplit(u)
    path = p.path.split("!")[0]
    return urlunsplit((p.scheme, p.netloc, path, "", ""))


def dedupe_key(u: str) -> str:
    p = urlsplit(to_original(u))
    return p.netloc + p.path


# ---------------------------------------------------------------- 收集图片地址
def collect_urls(album_url: str, headless: bool, pause: float, max_idle: int,
                 dump_dir: Path = None):
    found = {}  # key -> 页面里出现的原始地址(保持出现顺序)
    dumped = []

    def add(raw: str):
        u = normalize(raw)
        if is_photo_url(u):
            found.setdefault(dedupe_key(u), u)

    def on_response(resp):
        try:
            ct = (resp.headers.get("content-type") or "").lower()
            if "json" in ct or "javascript" in ct or "text" in ct:
                body = resp.text()
                if dump_dir is not None and "json" in ct:
                    dumped.append({"url": resp.url, "body": body[:200000]})
                for m in URL_RE.findall(body.replace("\\/", "/")):
                    add(m)
        except Exception:
            pass

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        ctx = browser.new_context(**pw.devices["iPhone 13"], locale="zh-CN")
        page = ctx.new_page()
        page.on("response", on_response)
        print(f"[*] 打开相册: {album_url}")
        page.goto(album_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        idle, last = 0, -1
        while idle < max_idle:
            try:
                page.evaluate(SCROLL_JS)
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(int(pause * 1000))
                for raw in page.evaluate(DOM_JS):
                    add(raw)
            except Exception as e:  # 页面跳转等瞬时错误
                print(f"[!] 滚动异常: {e}")
            cur = len(found)
            idle = idle + 1 if cur == last else 0
            last = cur
            print(f"\r[*] 已发现图片: {cur} 张 (无新增轮次 {idle}/{max_idle})",
                  end="", flush=True)
        print()
        browser.close()

    if dump_dir is not None and dumped:
        dump_dir.mkdir(parents=True, exist_ok=True)
        (dump_dir / "_api_dump.json").write_text(
            json.dumps(dumped, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[*] 接口响应已保存到 {dump_dir / '_api_dump.json'}")
    return list(found.values())


# ---------------------------------------------------------------- 下载
def ext_from_ct(ct: str) -> str:
    ct = (ct or "").lower()
    for k, v in (("jpeg", ".jpg"), ("png", ".png"), ("webp", ".webp"), ("heic", ".heic")):
        if k in ct:
            return v
    return ".jpg"


def fetch(session, url, timeout=60):
    r = session.get(url, timeout=timeout, stream=True)
    ct = r.headers.get("content-type", "")
    if r.status_code == 200 and ct.lower().startswith("image"):
        return r.content, ct
    return None, ct


def probe(session, url, timeout=30):
    """探测候选地址：返回 (体积, 地址, 已下载内容或None, content-type)；不可用返回 None。"""
    try:
        r = session.get(url, timeout=timeout, stream=True)
        ct = r.headers.get("content-type", "")
        if r.status_code != 200 or not ct.lower().startswith("image"):
            r.close()
            return None
        cl = r.headers.get("content-length")
        if cl and cl.isdigit():
            r.close()
            return int(cl), url, None, ct
        data = r.content  # 没有 content-length，只能读全文
        return len(data), url, data, ct
    except Exception:
        return None


def download_one(session, idx, raw_urls, out_dir: Path, min_size, retries=3):
    """raw_urls: 同一张照片(同文件名)的所有候选地址，只保留体积最大的一份。"""
    cands = []
    for u in raw_urls:
        for c in (to_original(u), u):
            if c not in cands:
                cands.append(c)

    base = Path(unquote(urlsplit(cands[0]).path)).name or f"{idx}.jpg"
    stem = Path(base).stem

    # 已存在则跳过(断点续传)
    for f in out_dir.glob(f"{idx:04d}_*"):
        if f.stat().st_size > 0:
            return idx, "skip", f.name

    for attempt in range(retries):
        probes = [p for p in (probe(session, c) for c in cands) if p]
        probes.sort(key=lambda p: p[0], reverse=True)  # 体积从大到小
        for size, url, data, ct in probes:
            if data is None:
                data, ct = fetch(session, url)
            if not data:
                continue
            if len(data) < min_size:
                return idx, "small", url
            ext = Path(base).suffix.lower()
            if ext not in IMG_EXTS:
                ext = ext_from_ct(ct)
            name = f"{idx:04d}_{stem}{ext}"
            (out_dir / name).write_bytes(data)
            return idx, "ok", name
        time.sleep(1 + attempt)
    return idx, "fail", raw_urls[0]


def group_by_name(urls):
    """按文件名分组：同名 = 同一张照片的不同尺寸/版本。保持首次出现的顺序。"""
    groups = {}
    for u in urls:
        name = Path(unquote(urlsplit(u).path.split("!")[0])).name.lower()
        groups.setdefault(name, []).append(u)
    return list(groups.values())


def main():
    ap = argparse.ArgumentParser(description="喔图相册原图批量下载")
    ap.add_argument("url", help="相册链接(必填)")
    ap.add_argument("output", nargs="?", default=None,
                    help="下载目录，默认在当前目录创建 album-<相册ID>，取不到则用 YYYYMMDDHH")
    ap.add_argument("--show", action="store_true", help="显示浏览器窗口(调试用)")
    ap.add_argument("--pause", type=float, default=1.5, help="每次滚动后的等待秒数")
    ap.add_argument("--idle", type=int, default=6, help="连续多少轮无新增图片即认为加载完毕")
    ap.add_argument("--workers", type=int, default=6, help="并发下载数")
    ap.add_argument("--min-size", type=int, default=30 * 1024,
                    help="小于该字节数的图片视为缩略图/图标并丢弃，默认30KB")
    ap.add_argument("--no-merge", action="store_true",
                    help="不按文件名合并(默认：同名文件视为同一张照片的不同尺寸，只留最大的)")
    ap.add_argument("--dump", action="store_true", help="保存接口响应JSON，便于排查")
    args = ap.parse_args()

    out_dir = Path(args.output) if args.output else Path.cwd() / default_dir_name(args.url)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[*] 下载目录: {out_dir.resolve()}")

    urls = collect_urls(args.url, headless=not args.show, pause=args.pause,
                        max_idle=args.idle, dump_dir=out_dir if args.dump else None)
    if not urls:
        print("[x] 没有发现任何图片。可能原因：链接无效/相册需密码或登录/页面结构变化。\n"
              "    可加 --show --dump 重试，查看浏览器与接口数据。")
        sys.exit(1)
    groups = [[u] for u in urls] if args.no_merge else group_by_name(urls)
    print(f"[*] 发现地址 {len(urls)} 个，合并后共 {len(groups)} 张照片，开始下载原图 ...")

    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Referer": "https://m.alltuu.com/"})

    stat = {"ok": 0, "skip": 0, "small": 0, "fail": 0}
    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(download_one, session, i, g, out_dir, args.min_size)
                for i, g in enumerate(groups, 1)]
        for n, fu in enumerate(as_completed(futs), 1):
            idx, st, info = fu.result()
            stat[st] += 1
            if st == "fail":
                failed.append(info)
            print(f"\r[*] 进度 {n}/{len(groups)}  成功{stat['ok']} 跳过{stat['skip']} "
                  f"过小{stat['small']} 失败{stat['fail']}", end="", flush=True)
    print()
    if failed:
        (out_dir / "_failed_urls.txt").write_text("\n".join(failed), encoding="utf-8")
        print(f"[!] {len(failed)} 张失败，地址已写入 _failed_urls.txt，重新运行即可续传")
    print(f"[✓] 完成，保存在: {out_dir.resolve()}")


if __name__ == "__main__":
    main()