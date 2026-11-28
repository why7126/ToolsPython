#!/usr/bin/env python3
"""
飞书文档批量下载脚本
用法：python3 feishu_download.py [目录或单个.url文件] [输出目录]
需要：export FEISHU_COOKIE='...'  （浏览器 Copy as cURL 里 -b 的值）
"""

import sys
import os
import re
import time
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

try:
    import requests
except ImportError:
    print("缺少 requests 库，请先安装：pip3 install requests")
    sys.exit(1)

# ── 颜色输出 ──────────────────────────────────────────────────
def info(msg):  print(f"\033[34m[INFO]\033[0m  {msg}")
def ok(msg):    print(f"\033[32m[OK]\033[0m    {msg}")
def warn(msg):  print(f"\033[33m[WARN]\033[0m  {msg}")
def err(msg):   print(f"\033[31m[ERR]\033[0m   {msg}")

# ── 解析 .url 文件 ────────────────────────────────────────────
def parse_url_file(path: Path):
    text = None
    for enc in ('utf-8-sig', 'utf-16', 'latin-1'):
        try:
            text = path.read_text(encoding=enc)
            break
        except Exception:
            continue
    if text is None:
        raise ValueError(f"无法读取文件：{path}")

    url = token = ""
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'(?i)^URL=(.+)', line)
        if m:
            url = m.group(1).strip()
        m = re.match(r'(?i)^Object=(.+)', line)
        if m:
            token = m.group(1).strip()

    if not token and url:
        clean = re.sub(r'[?#].*', '', url)
        m = re.search(r'/([a-zA-Z0-9_-]{10,})$', clean)
        if m:
            token = m.group(1)

    if not url or not token:
        raise ValueError("找不到 URL 或 token")
    return url, token

# ── 文档类型 ──────────────────────────────────────────────────
def get_doc_type(url: str):
    if '/base/' in url:      return 'bitable'
    if '/slides/' in url:    return 'slides'
    if '/docx/' in url:      return 'docx'
    if '/docs/' in url:      return 'docs'
    if '/sheets/' in url:    return 'sheets'
    if '/wiki/' in url:      return 'wiki'
    if '/mindnotes/' in url: return 'mindnotes'
    if '/file/' in url:      return 'file'
    return 'unknown'

# ── 从 Cookie 字符串提取字段 ──────────────────────────────────
def cookie_get(cookie_str: str, name: str):
    for part in cookie_str.split(';'):
        part = part.strip()
        if part.startswith(name + '='):
            return part[len(name)+1:].strip()
    return ''

# ── 构造请求 Session ──────────────────────────────────────────
def make_session(cookie_str: str, origin: str, referer: str, csrf: str):
    s = requests.Session()
    for part in cookie_str.split(';'):
        part = part.strip()
        if '=' in part:
            k, v = part.split('=', 1)
            s.cookies.set(k.strip(), v.strip())
    s.headers.update({
        'accept': 'application/json, text/plain, */*',
        'content-type': 'application/json',
        'doc-biz': 'Lark',
        'doc-os': 'mac',
        'doc-platform': 'web',
        'origin': origin,
        'referer': referer,
        'x-csrftoken': csrf,
        'x-lgw-app-id': '1161',
        'x-lgw-os-type': '3',
        'x-lgw-terminal-type': '2',
        'x-lsc-bizid': '2',
        'x-lsc-terminal': 'web',
        'x-lsc-version': '1',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36',
    })
    return s

# ── 单次导出任务：创建 → 轮询 → 下载 ─────────────────────────
def _do_export(session, name: str, origin: str, raw_url: str,
               token: str, doc_type: str, file_ext: str, out_file: Path,
               extra_body: dict = None) -> bool:
    """执行一次完整的导出流程，成功写入 out_file 返回 True
    doc_type:   文档类型，如 docx/bitable（固定，与文档本身对应）
    file_ext:   导出格式，如 docx/markdown/xlsx/pdf
    extra_body: 额外的请求体字段（如 bitable 的 passback）
    """

    # Step 1: 创建导出任务
    info(f"[{name}] 创建导出任务 ({file_ext})...")
    body = {
        'token': token,
        'type': doc_type,           # 文档类型，固定值
        'file_extension': file_ext, # 导出格式
        'event_source': '1',
    }
    # slides 不支持 need_comment；其他类型加上
    if doc_type != 'slides':
        body['need_comment'] = False
    if extra_body:
        body.update(extra_body)
    try:
        resp = session.post(f"{origin}/space/api/export/create/", json=body, timeout=30)
        data = resp.json()
    except Exception as e:
        err(f"[{name}] 创建请求失败：{e}")
        return False

    info(f"[{name}] create 返回：{data}")
    ticket = data.get('data', {}).get('ticket', '')
    if not ticket:
        err(f"[{name}] 创建失败 code={data.get('code')} msg={data.get('msg')}")
        return False

    info(f"[{name}] ticket={ticket}，开始轮询...")

    # Step 2: 轮询结果（先等3秒让服务端处理，再开始轮询）
    file_token = ''
    time.sleep(3)
    for i in range(1, 20):
        time.sleep(3)
        try:
            resp = session.get(
                f"{origin}/space/api/export/result/{ticket}",
                params={'token': token, 'type': file_ext},
                timeout=30
            )
            info(f"[{name}]  轮询 {i}/30  HTTP={resp.status_code}  body={resp.text[:300]}")
            poll = resp.json()
        except Exception as e:
            warn(f"[{name}]  轮询 {i}/30 失败：{e}")
            continue

        code = poll.get('code', -1)
        status = poll.get('msg', '')
        file_token = poll.get('data', {}).get('result', {}).get('file_token', '')

        if status == 'success' and file_token:
            info(f"[{name}]  导出完成，file_token={file_token[:12]}...")
            break
        elif code == 1014:
            # export file token not found —— 任务还在处理中，继续等待
            info(f"[{name}]  轮询 {i}/19  任务处理中，继续等待...")
        elif status == 'fail' or (code not in (-1, 0, 1014)):
            err(f"[{name}] 导出失败 code={code}：{poll}")
            return False

    if not file_token:
        err(f"[{name}] 超时，未获取到 file_token")
        return False

    # Step 3: 下载
    p = urlparse(origin)
    download_origin = f"{p.scheme}://internal-api-drive-stream.{'.'.join(p.netloc.split('.')[-2:])}"
    info(f"[{name}] 下载 {file_ext} → {out_file}")
    try:
        dl_session = requests.Session()
        # requests 按域名匹配 cookie，下载域名与租户域名不同，需显式设置
        for cookie in session.cookies:
            dl_session.cookies.set(cookie.name, cookie.value, domain=urlparse(download_origin).netloc)
        dl_session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Referer': f"{origin}/",
            'User-Agent': session.headers['user-agent'],
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'iframe',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'same-site',
        })
        resp = dl_session.get(
            f"{download_origin}/space/api/box/stream/download/all/{file_token}/",
            timeout=60,
            stream=True
        )
        if resp.status_code != 200:
            err(f"[{name}] 下载失败 HTTP {resp.status_code}：{resp.text[:200]}")
            return False

        with open(out_file, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        size = out_file.stat().st_size
        if size < 100:
            err(f"[{name}] 文件异常（{size} bytes）")
            out_file.unlink(missing_ok=True)
            return False

        ok(f"[{name}] ✓ {file_ext} → {out_file}  ({size} bytes)")
        return True

    except Exception as e:
        err(f"[{name}] 下载异常：{e}")
        return False

# ── 导出文档（支持多格式，跳过已存在的）─────────────────────
def export_and_download(name: str, raw_url: str, token: str, doc_type: str,
                        formats: list,   # [('file_ext', Path), ...]
                        cookie_str: str,
                        extra_body: dict = None) -> bool:
    """
    doc_type:   文档类型（docx/bitable/sheet/mindnote），与文档本身对应
    formats:    [(file_ext, out_file), ...]
    extra_body: 额外请求体字段（如 bitable 的 passback）
    已存在且大小正常的格式直接跳过；全部完成返回 True，有任意失败返回 False
    """
    # 过滤掉已下载的格式
    todo = []
    for file_ext, out_file in formats:
        if out_file.exists() and out_file.stat().st_size > 100:
            warn(f"[{name}] 已存在，跳过：{out_file}")
        else:
            todo.append((file_ext, out_file))

    if not todo:
        ok(f"[{name}] 所有格式已下载，跳过")
        return None

    p = urlparse(raw_url)
    origin = f"{p.scheme}://{p.netloc}"
    csrf = cookie_get(cookie_str, '_csrf_token') or cookie_get(cookie_str, 'swp_csrf_token')
    if not csrf:
        err(f"[{name}] 无法提取 csrf token")
        return False

    info(f"[{name}] csrf={csrf[:16]}...")
    session = make_session(cookie_str, origin, raw_url, csrf)

    all_ok = True
    for file_ext, out_file in todo:
        if not _do_export(session, name, origin, raw_url, token, doc_type, file_ext, out_file, extra_body):
            all_ok = False
        # 每次导出之间稍作间隔，避免触发限流
        time.sleep(1)

    return all_ok

# ── 直接下载（普通附件）──────────────────────────────────────
def direct_download(name: str, raw_url: str, cookie_str: str, out_file: Path) -> bool:
    if out_file.exists() and out_file.stat().st_size > 100:
        warn(f"[{name}] 已存在，跳过：{out_file}")
        return True
    info(f"[{name}] 直接下载...")
    s = requests.Session()
    for part in cookie_str.split(';'):
        part = part.strip()
        if '=' in part:
            k, v = part.split('=', 1)
            s.cookies.set(k.strip(), v.strip())
    try:
        resp = s.get(raw_url, timeout=60, stream=True)
        if resp.status_code != 200:
            err(f"[{name}] 失败 HTTP {resp.status_code}")
            return False
        with open(out_file, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        ok(f"[{name}] ✓ → {out_file}")
        return True
    except Exception as e:
        err(f"[{name}] 异常：{e}")
        return False

# ── 处理单个 .url 文件 ────────────────────────────────────────
def process_url_file(url_file: Path, cookie_str: str, output_dir: Path, base_dir: Path) -> bool:
    name = url_file.stem

    # 复刻原始目录结构
    try:
        rel_dir = url_file.parent.relative_to(base_dir)
    except ValueError:
        rel_dir = Path('.')
    file_output_dir = output_dir / rel_dir
    file_output_dir.mkdir(parents=True, exist_ok=True)

    try:
        raw_url, token = parse_url_file(url_file)
    except Exception as e:
        warn(f"[{name}] 解析失败：{e}，跳过")
        return None

    info(f"[{name}] url={raw_url}")
    info(f"[{name}] token={token}")

    doc_type = get_doc_type(raw_url)
    info(f"[{name}] type={doc_type}")

    if doc_type == 'file':
        # 普通附件：直接下载，文件名保持原始
        out_file = file_output_dir / name
        return direct_download(name, raw_url, cookie_str, out_file)

    elif doc_type in ('docx', 'docs', 'wiki'):
        # type 字段：新版文档(/docx/)传 'docx'，旧版文档(/docs/)传 'doc'
        api_type = 'doc' if doc_type == 'docs' else 'docx'
        formats = [
            ('docx',     file_output_dir / f"{name}.docx"),
            ('markdown', file_output_dir / f"{name}.md"),
        ]
        return export_and_download(name, raw_url, token, api_type, formats, cookie_str)

    elif doc_type == 'sheets':
        formats = [
            ('xlsx', file_output_dir / f"{name}.xlsx"),
        ]
        return export_and_download(name, raw_url, token, 'sheet', formats, cookie_str)

    elif doc_type == 'bitable':
        # 从 URL 查询参数提取 table/view，构造 passback
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(raw_url).query)
        table_id = (qs.get('table') or [''])[0]
        view_id  = (qs.get('view')  or [''])[0]
        passback = {}
        if table_id:
            passback = {
                'scope_type': 0,
                'table_view_map': {table_id: view_id},
            }
        extra_body = {'passback': json.dumps(passback, ensure_ascii=False)} if passback else None
        formats = [
            ('xlsx', file_output_dir / f"{name}.xlsx"),
        ]
        return export_and_download(name, raw_url, token, 'bitable', formats, cookie_str, extra_body)

    elif doc_type == 'slides':
        formats = [
            ('pptx', file_output_dir / f"{name}.pptx"),
        ]
        return export_and_download(name, raw_url, token, 'slides', formats, cookie_str)

    elif doc_type == 'mindnotes':
        warn(f"[{name}] 思维导图为前端渲染导出，不支持通过脚本下载，请手动在浏览器中导出")
        return None

    else:
        warn(f"[{name}] 未知类型，跳过")
        return None

# ── 主流程 ────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description='飞书文档批量下载')
    parser.add_argument('input',  nargs='?', default='.',              help='目录或单个 .url 文件')
    parser.add_argument('output', nargs='?', default='./feishu_output', help='输出目录')
    args = parser.parse_args()

    cookie_str = os.environ.get('FEISHU_COOKIE', '').strip()
    if not cookie_str:
        err("未设置 FEISHU_COOKIE")
        print()
        print("  获取方法：")
        print("  1. 浏览器打开飞书文档，F12 → Network")
        print("  2. 点「···」→「导出为」→「Word」")
        print("  3. 找 export/create 请求 → 右键 Copy as cURL")
        print("  4. export FEISHU_COOKIE='<-b 后面的内容>'")
        sys.exit(1)

    input_path = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if input_path.is_file() and input_path.suffix.lower() == '.url':
        files = [input_path]
        base_dir = input_path.parent
    elif input_path.is_dir():
        files = sorted(input_path.rglob('*.url'))
        base_dir = input_path
    else:
        err(f"路径不存在：{input_path}")
        sys.exit(1)

    if not files:
        warn("未找到任何 .url 文件")
        sys.exit(0)

    print()
    print("=" * 50)
    print(f"  飞书文档批量下载  输入={input_path}  输出={output_dir}")
    print("=" * 50)
    print()
    info(f"共找到 {len(files)} 个 .url 文件")
    print()

    success = fail = skipped = 0
    for f in files:
        result = process_url_file(f, cookie_str, output_dir, base_dir)
        if result is True:
            success += 1
        elif result is False:
            fail += 1
        else:
            skipped += 1
        print()

    print("=" * 50)
    ok(f"完成：成功 {success}  失败 {fail}  跳过 {skipped}")
    print("=" * 50)

if __name__ == '__main__':
    main()
