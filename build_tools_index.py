#!/usr/bin/env python3
"""Build offline tools.html and TOOLS.md from all category READMEs (including nested tools).

Metadata is a deliberately small YAML subset: each value must use JSON syntax
(double-quoted strings or arrays). No third-party dependencies are required.
Run: python3 build_tools_index.py [--check]
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CATEGORY_LABELS = {
    'WechatArticle': '微信文章', 'Voices': '语音制作', 'Notion': 'Notion 工具',
    'Model': '模型信息', 'Macbook': '文件与系统', 'Agent': '智能代理',
    'Docker': '容器镜像', 'Download': '下载工具', 'Feishu': '飞书工具',
    'FormatConvert': '格式转换', 'cursor': 'Cursor 工具',
    'firecrawl': '网页采集', 'json': 'JSON 数据', 'monitor': '状态监控',
}
# Infrastructure and generated content are not tool categories.
IGNORED_DIRS = {'node_modules', '__pycache__', 'venv', 'env', 'tests',
                'dist', 'build', 'coverage'}


def categories():
    return {p.name: CATEGORY_LABELS.get(p.name, p.name)
            for p in sorted(ROOT.iterdir(), key=lambda p: p.name.casefold())
            if p.is_dir() and not p.is_symlink()
            and not p.name.startswith('.') and p.name not in IGNORED_DIRS}


def tool_directories(directory):
    """Recurse through grouping folders; stop at a registered tool boundary.

    Source modules, vendored projects and output data inside that boundary
    belong to the tool rather than becoming duplicate index entries.
    """
    readme = directory / 'README.md'
    if readme.is_file() and readme.read_text(encoding='utf-8').startswith('---\n'):
        yield directory
        return
    children = sorted(directory.iterdir())
    if any(p.is_file() and p.suffix in {'.py', '.sh'} for p in children):
        raise ValueError(f'{directory}: 含脚本但缺少带索引元数据的 README.md')
    for child in children:
        if (child.is_dir() and not child.is_symlink()
                and not child.name.startswith('.') and child.name not in IGNORED_DIRS):
            yield from tool_directories(child)


def local_file(directory, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError(f'{directory}: 文件路径必须是非空相对路径')
    path = (directory / value).resolve()
    if not path.is_relative_to(directory.resolve()) or not path.is_file():
        raise ValueError(f'{directory}: 文件不存在或越出工具目录: {value}')
    return path.relative_to(ROOT).as_posix()


def collect():
    tools, ids = [], set()
    for category in categories():
        for directory in tool_directories(ROOT / category):
            readme = directory / 'README.md'
            if not readme.is_file():
                raise ValueError(f'{directory}: 缺少 README.md')
            match = re.match(r'\A---\n(.*?)\n---\n', readme.read_text(encoding='utf-8'), re.S)
            if not match:
                raise ValueError(f'{readme}: 缺少元数据')
            data = {}
            for line in match[1].splitlines():
                key, sep, value = line.partition(':')
                if not sep or key in data:
                    raise ValueError(f'{readme}: 元数据格式错误或重复字段 {key}')
                data[key] = json.loads(value.strip())
            for key in ('id', 'name', 'description', 'entry', 'command'):
                if not isinstance(data.get(key), str) or not data[key].strip():
                    raise ValueError(f'{readme}: 缺少有效字段 {key}')
            if not re.fullmatch(r'[a-z0-9-]+', data['id']) or data['id'] in ids:
                raise ValueError(f'{readme}: 非法或重复 id')
            ids.add(data['id'])
            if not isinstance(data.get('tags'), list) or not data['tags'] or any(
                    not isinstance(tag, str) or not tag.strip() for tag in data['tags']):
                raise ValueError(f'{readme}: tags 必须是非空字符串数组')
            docs = data.get('docs', [])
            if not isinstance(docs, list):
                raise ValueError(f'{readme}: docs 必须是相对路径数组')
            data.update(category=category, directory=directory.relative_to(ROOT).as_posix(),
                        readme=readme.relative_to(ROOT).as_posix(),
                        script=local_file(directory, data['entry']),
                        docs=[local_file(directory, doc) for doc in docs])
            tools.append(data)
    return tools


def link(label, path):
    return f'[{label}]({quote(path, safe="/")})'


def markdown(tools):
    lines = ['# 工具索引', '', f'共 **{len(tools)} 个工具 / {len(categories())} 个分类**。'
             '自动涵盖项目下所有业务分类目录及嵌套工具。', '',
             '[打开 HTML 搜索导航](tools.html) · 使用编辑器搜索查找工具名、用途或标签。', '',
             '## 分类导航', '']
    lines += [f'- [{name} · {category}](#{category.lower()}) — '
              f'{sum(t["category"] == category for t in tools)} 个工具' for category, name in categories().items()]
    for category, name in categories().items():
        lines += ['', f'<a id="{category.lower()}"></a>', '', f'## {name} · {category}', '',
                  '| 工具 | 用途 | 标签 | 文档 |', '|---|---|---|---|']
        for t in tools:
            if t['category'] != category:
                continue
            esc = lambda text: text.replace('|', r'\|').replace('\n', ' ')
            lines.append(f'| {esc(t["name"])} | {esc(t["description"])} | {esc(" / ".join(t["tags"]))} | {link("README", t["readme"])} |')
        for t in tools:
            if t['category'] != category:
                continue
            lines += ['', f'### {t["name"]}', '', f'- 目录：`{t["directory"]}/`',
                      f'- 入口：{link(t["entry"], t["script"])}',
                      f'- 文档：{link("README", t["readme"])}']
            lines += [f'- 相关文档：{link(Path(doc).name, doc)}' for doc in t['docs']]
            lines += ['', '在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：', '',
                      '```bash', f'cd "{t["directory"]}"', t['command'], '```']
    lines += ['', '## 维护索引', '',
              '为每个工具创建独立子目录，并在 README.md 顶部维护元数据；支持多层分组。'
              '一级业务目录自动成为分类，无需修改生成器白名单。发现带元数据的 README 后，内部源码、模型数据、音频分段和内附项目均归属该工具，不重复收录。隐藏目录、虚拟环境、测试和构建目录不计为业务分类；空目录不会生成工具记录。', '',
              '元数据采用 YAML 的简单子集：字符串使用 JSON 双引号，标签和相关文档使用 JSON 数组；'
              '不支持多行 YAML、注释或未加引号的值。分类从目录自动取得。', '',
              '```yaml', '---', 'id: "my-tool"', 'name: "工具名称"',
              'description: "一句话用途"', 'tags: ["标签一", "标签二"]',
              'entry: "main.py"', 'command: "python3 main.py --help"',
              'docs: ["docs/usage.md"]', '---', '```', '',
              '`id`、`name`、`description`、`tags`、`entry`、`command` 为必填项；`docs` 可省略。'
              '入口和相关文档必须是工具目录内真实存在的文件。', '',
              '```bash', 'python3 build_tools_index.py          # 同时更新 HTML 和 Markdown',
              'python3 build_tools_index.py --check  # 校验元数据、链接目标及索引是否过期', '```', '',
              'HTML 内嵌数据、样式和脚本，支持离线打开。搜索多个词时须全部匹配；'
              '分类与搜索、标签组合生效；多选标签采用“同时包含”。Markdown 提供文本搜索和相对文档链接。', '',
              '目录整理后，旧的散落脚本路径已迁入同名工具子目录；外部定时任务或快捷命令如引用旧路径，需要同步更新。', '']
    return '\n'.join(lines)


PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>工具目录 · ToolsPython</title>
<style>
:root{--paper:#f5f3ec;--ink:#222c28;--muted:#5e6963;--line:#d8ddd3;--green:#255b45;--lime:#dceba9}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 "Avenir Next","PingFang SC","Microsoft YaHei",sans-serif}button,input{font:inherit}button,a,input{ -webkit-tap-highlight-color:transparent}button{cursor:pointer}a{color:var(--green);text-underline-offset:4px}button:focus-visible,a:focus-visible,input:focus-visible{outline:3px solid #ba7720;outline-offset:3px}
.shell{max-width:1440px;margin:auto;padding:30px 48px}.masthead{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--ink);padding-bottom:17px}.brand{font-family:Menlo,monospace;font-size:13px;letter-spacing:2px}.masthead a{font-size:13px}.hero{display:flex;justify-content:space-between;align-items:end;padding:48px 0 35px}.eyebrow{color:var(--green);font-size:12px;letter-spacing:3px;font-weight:700}h1{font:500 clamp(36px,5vw,58px)/1.2 "Songti SC","STSong",serif;margin:13px 0}p{margin:0}.intro{color:var(--muted)}.stats{display:flex;gap:35px}.stat strong{display:block;font:38px/1.2 Menlo,monospace}.stat span{color:var(--muted);font-size:12px}
.layout{display:grid;grid-template-columns:200px 1fr;gap:38px}aside{border-top:1px solid var(--line);padding-top:18px}aside h2{font-size:12px;color:var(--muted);font-weight:500;margin:0 0 15px;letter-spacing:2px}#categories{display:grid;gap:6px}.category{display:flex;align-items:center;justify-content:space-between;border:0;background:transparent;color:var(--ink);padding:12px;text-align:left;border-radius:5px}.category[aria-pressed=true]{background:var(--green);color:white}.category small{font-family:Menlo,monospace}.aside-note{border-top:1px solid var(--line);padding-top:18px;margin-top:26px;font-size:12px;color:var(--muted)}
.search-wrap{position:relative}#search{width:100%;padding:15px 18px;border:1px solid #aab7ac;border-radius:7px;background:white;color:var(--ink)}.search-label{display:block;font-size:12px;margin-bottom:7px;color:var(--muted)}.tag-label{font-size:12px;color:var(--muted);margin:18px 0 8px}.tags{display:flex;gap:7px;flex-wrap:wrap}.tag{border:1px solid var(--line);background:transparent;color:var(--muted);padding:4px 10px;border-radius:20px;font-size:12px}.tag[aria-pressed=true]{background:var(--lime);border-color:#708b36;color:#24340f}.tag:hover{border-color:var(--green)}.toolbar{display:flex;justify-content:space-between;align-items:center;margin:26px 0 16px;font-size:13px;color:var(--muted)}#reset{border:0;background:transparent;color:var(--green);text-decoration:underline;text-underline-offset:4px;padding:5px}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.card{background:#fffef9;border:1px solid var(--line);border-radius:8px;padding:24px;display:flex;flex-direction:column;min-width:0;transition:border-color .15s}.card:hover{border-color:#829b86}.card-top{display:flex;justify-content:space-between;color:var(--green);font:11px Menlo,monospace;letter-spacing:.7px}.number{color:#879286}.card h2{font-size:21px;margin:15px 0 8px;line-height:1.4;font-weight:600}.description{font-size:14px;color:var(--muted);min-height:47px}.card-tags{margin:17px 0 12px;display:flex;gap:6px;flex-wrap:wrap}.pill{font-size:11px;color:#455a4c;background:#eef2e7;padding:2px 8px;border-radius:3px}.path{font:11px/1.6 Menlo,monospace;color:var(--muted);overflow-wrap:anywhere}.links{display:flex;flex-wrap:wrap;gap:15px;margin-top:18px;font-size:13px}.command{margin-top:auto;padding-top:17px}details{border-top:1px solid var(--line);padding-top:10px;font-size:12px}summary{cursor:pointer;color:var(--muted)}pre{font:11px/1.7 Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#eef1e9;padding:12px;border-radius:4px}#empty{padding:50px;text-align:center;border:1px dashed var(--line);border-radius:8px}#empty strong{display:block;font-size:20px;margin-bottom:8px}#empty p{color:var(--muted);font-size:14px}footer{margin-top:40px;padding:20px 0;border-top:1px solid var(--line);color:var(--muted);font-size:12px;display:flex;justify-content:space-between;gap:16px}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}[hidden]{display:none!important}
@media(max-width:1000px){.shell{padding:24px}.layout{grid-template-columns:170px 1fr;gap:22px}.grid{grid-template-columns:1fr}.hero{padding:35px 0}.stats{gap:20px}}@media(max-width:650px){.shell{padding:18px}.hero{display:block}.stats{margin-top:22px}.stat strong{font-size:26px}.layout{display:block}aside{margin-bottom:22px}#categories{display:flex;flex-wrap:wrap;gap:5px}.category{padding:7px 10px;gap:10px;font-size:12px}.aside-note{display:none}.card{padding:20px}.tag{padding:5px 10px}footer{display:block}.masthead{gap:12px}.brand{font-size:11px}}
</style></head><body><div class="shell">
<header class="masthead"><div class="brand">TP / TOOLSPYTHON</div><a href="TOOLS.md">Markdown 索引 ↗</a></header>
<section class="hero"><div><div class="eyebrow">PERSONAL TOOL LIBRARY / 01</div><h1>让好用的工具，随手可得。</h1><p class="intro">从文章归档到智能代理，找到下一步需要的脚本。</p></div><div class="stats"><div class="stat"><strong id="total">0</strong><span>独立工具</span></div><div class="stat"><strong id="category-total">0</strong><span>主题分类</span></div></div></section>
<div class="layout"><aside><h2>浏览分类 / CATEGORIES</h2><nav id="categories" aria-label="工具分类"></nav><p class="aside-note">每个工具独立归档。<br>脚本、说明与相关资料，<br>在同一处找到。</p></aside>
<main><label class="search-label" for="search">搜索工具</label><div class="search-wrap"><input id="search" type="search" placeholder="搜索名称、用途、标签或脚本路径…" autocomplete="off"></div>
<p class="tag-label">按标签缩小范围 · 多选时同时匹配</p><div id="tags" class="tags" role="group" aria-label="标签筛选"></div>
<div class="toolbar"><span id="count" role="status" aria-live="polite"></span><button id="reset" type="button">清空筛选</button></div>
<div id="cards" class="grid"></div><div id="empty" hidden><strong>没有找到匹配的工具</strong><p>试试更短的关键词，或清空分类与标签筛选。</p></div><noscript>请启用 JavaScript 使用筛选，或打开上方 Markdown 索引查看全部工具。</noscript></main></div>
<footer><span>LOCAL FIRST · 离线可用，无外部依赖</span><span>工具信息来自各目录 README · 运行前请阅读说明</span></footer></div>
<script id="tool-data" type="application/json">__DATA__</script>
<script>
'use strict';
const {tools,categories}=JSON.parse(document.getElementById('tool-data').textContent);
const $=id=>document.getElementById(id);
let category=''; const selected=new Set();
const esc=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const href=path=>path.split('/').map(encodeURIComponent).join('/');
const anchor=(text,path)=>`<a href="${href(path)}">${esc(text)}</a>`;
$('total').textContent=String(tools.length).padStart(2,'0');
$('category-total').textContent=String(Object.keys(categories).length).padStart(2,'0');
for(const [key,label] of [['','全部工具'],...Object.entries(categories)]){
 const b=document.createElement('button');b.type='button';b.className='category';b.dataset.category=key;
 b.innerHTML=`<span>${esc(label)}</span><small>${key?tools.filter(t=>t.category===key).length:tools.length}</small>`;
 b.addEventListener('click',()=>{category=key;render()});$('categories').append(b);
}
for(const tag of [...new Set(tools.flatMap(t=>t.tags))].sort((a,b)=>a.localeCompare(b,'zh-CN'))){
 const b=document.createElement('button');b.type='button';b.className='tag';b.textContent=tag;b.dataset.tag=tag;
 b.addEventListener('click',()=>{selected.has(tag)?selected.delete(tag):selected.add(tag);render()});$('tags').append(b);
}
function render(){
 const words=$('search').value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
 const result=tools.filter(t=>{
  const haystack=[t.name,t.description,t.category,categories[t.category],t.directory,t.entry,...t.tags].join(' ').toLocaleLowerCase();
  return (!category||t.category===category)&&[...selected].every(tag=>t.tags.includes(tag))&&words.every(w=>haystack.includes(w));
 });
 document.querySelectorAll('[data-category]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.category===category)));
 document.querySelectorAll('[data-tag]').forEach(b=>b.setAttribute('aria-pressed',String(selected.has(b.dataset.tag))));
 $('count').textContent=`显示 ${result.length} / ${tools.length} 个工具`;
 $('empty').hidden=result.length!==0;
 $('cards').innerHTML=result.map(t=>`<article class="card" data-id="${esc(t.id)}"><div class="card-top"><span>${esc(t.category)}</span><span class="number">${String(tools.indexOf(t)+1).padStart(2,'0')}</span></div><h2>${esc(t.name)}</h2><p class="description">${esc(t.description)}</p><div class="card-tags">${t.tags.map(tag=>`<span class="pill">${esc(tag)}</span>`).join('')}</div><p class="path">${esc(t.directory)}/</p><div class="links">${anchor('阅读文档 ↗',t.readme)}${anchor('脚本入口',t.script)}${t.docs.map(doc=>anchor(doc.split('/').pop(),doc)).join('')}</div><div class="command"><details><summary>运行示例</summary><pre>${esc('cd "'+t.directory+'"\n'+t.command)}</pre><p>从项目根目录执行，先按 README 安装依赖与配置环境。</p></details></div></article>`).join('');
}
$('search').addEventListener('input',render);
$('reset').addEventListener('click',()=>{category='';selected.clear();$('search').value='';render()});
render();
</script></body></html>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='检查索引是否为最新，不写文件')
    args = parser.parse_args()
    try:
        tools = collect()
        data = json.dumps({'tools': tools, 'categories': categories()}, ensure_ascii=False).replace('<', '\\u003c')
        outputs = {'TOOLS.md': markdown(tools), 'tools.html': PAGE.replace('__DATA__', data)}
        for name, content in outputs.items():
            path = ROOT / name
            if args.check:
                if not path.exists() or path.read_text(encoding='utf-8') != content:
                    raise ValueError(f'{name} 不存在或已过期，请运行 python3 build_tools_index.py')
            else:
                path.write_text(content, encoding='utf-8')
        print(f'{"校验通过" if args.check else "生成完成"}: {len(tools)} 个工具，{len(categories())} 个分类')
    except (ValueError, OSError) as exc:
        parser.exit(1, f'错误: {exc}\n')


if __name__ == '__main__':
    main()
