---
id: "tool2notion"
name: "Tool2Notion"
description: "采集工具信息并生成结构化文档，可写入 Notion 工具库。"
tags: ["Agent", "工具采集", "Notion", "LLM"]
entry: "main.py"
command: "python3 main.py \"工具名称\" --yes --dry-run"
docs: ["skill/tool2notion/SKILL.md"]
---

# tool2notion

> 分类：`Agent` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](main.py)

从项目根目录进入本工具：

```bash
cd "Agent/Tool2Notion"
```


> 从零开发的信息采集 Agent：把「工具名 / GitHub 地址 / 网文链接」变成 Notion 工具库里的一条结构化记录。

---

## 它解决什么问题

平时看到一款新工具，要手工查官网、查 GitHub 星数、判断是否开源、整理成卡片，再粘进 Notion——
重复且容易漏字段。这个 Agent 把整条链路自动化了：

```
输入（工具名 / GitHub 地址 / 网文链接）
  ↓ ① 解析并确定工具名        —— 不明确就问你
  ↓ ② 查重                    —— Notion 里已有？告知并结束，不重复写
  ↓ ③ 采集证据 + 生成卡片      —— GitHub API 实时星数 + 官网正文 + 搜索 + 你的原文
  ↓ ④ 落盘                    —— outputs/md/*.md + outputs/json/*.json
  ↓ ⑤ 写入 Notion
```

---

## 目录结构

```
tool2notion/
├── main.py                    # CLI 入口
├── requirements.txt
├── .env                       # 你的凭证（已被 .gitignore 忽略，权限 600）
├── .env.example               # 配置模板
├── src/
│   ├── config.py              # 配置、路径、Notion ID 归一化
│   ├── fields.py              # 字段规范 + 别名映射 + Markdown 渲染
│   ├── resolve.py             # ① 输入解析与工具名消歧
│   ├── notion_client.py       # ② ⑤ 查重 / 读库结构 / 写入
│   ├── research.py            # ③ 证据采集与卡片生成
│   ├── llm.py                 # 大模型适配层（OpenAI 兼容）
│   ├── web.py                 # 网页抓取 / 正文抽取 / GitHub API / 搜索
│   ├── store.py               # ④ md + json 落盘
│   └── agent.py               # 主编排
├── outputs/{md,json}/         # 产出文档
└── skill/tool2notion/         # WorkBuddy 技能封装
    ├── SKILL.md
    └── scripts/run.sh
```

---

## 快速开始

### 1. 装依赖

```bash
cd Agent/Tool2Notion
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

> 后续命令请先运行 `source .venv/bin/activate`，或使用 `.venv/bin/python`。

### 2. 配置 `.env`

配置集中在本工具目录的 **`.env`**。从 `.env.example` 复制后填写自己的凭证，勿提交真实密钥。

全新环境下从模板生成：

```bash
cp .env.example .env && chmod 600 .env
```

整份配置**只剩一处要填** —— 第 12 行的 `LLM_API_KEY`：

```ini
# ① 大模型 API Key（必填）
LLM_API_KEY=                        # ← 把 key 粘在等号右边，不要加引号、不要留空格
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

| 变量 | 状态 | 说明 |
|---|---|---|
| `LLM_API_KEY` | **待填** | OpenAI 兼容接口的 key（DeepSeek / OpenAI / 通义 / 智谱 / Kimi 均可） |
| `LLM_BASE_URL` / `LLM_MODEL` | 已给默认值 | 换服务商只改这两行，代码不用动 |
| `NOTION_TOKEN` | 已填 | Notion 集成密钥（`ntn_...`） |
| `NOTION_DATABASE_ID` | 已填 | 目标库 ID，也可整段粘分享链接，脚本自动提取 |
| `TAVILY_API_KEY` / `SERPER_API_KEY` | 可选 | 不填则搜索自动退化为 DuckDuckGo HTML |

不想把 key 落盘时，可用环境变量临时覆盖（**系统环境变量的优先级高于 `.env`**）：

```bash
LLM_API_KEY=sk-xxx python main.py "Cursor"
```

> **解析规则的两个坑**（都有回归测试）：
> 1. **注释行不参与解析** —— 别把真实 key 写在 `#` 注释里，那样读不到（注释里出现 `export FOO=bar` 也只是一句文字）。
> 2. `export KEY=VALUE` **只认行首**，一行只解析一个赋值。

### 3. ⚠️ 最关键的一步：给集成授权

Notion 集成**默认看不到任何页面**。必须手动把库连上去，否则接口只会返回 404：

> 打开目标数据库页面 → 右上角「···」→「连接 / Connections」→ 添加集成（本机现有集成为 **zhizunbao**）

### 4. 自检

```bash
python main.py --check
```

不只看配置有没有填 —— 它**会真的调用一次模型**，所以 key 填错、base_url 写错、额度耗尽都会在这一步暴露出来，不用等到正式跑才发现。

`--show-schema` 可以直接看到库里真实有哪些列、脚本会把它们映射成什么字段。

---

## 用法

```bash
# 情况一：工具名
python main.py "Cursor"

# 情况二：GitHub 地址（也支持 owner/repo 简写）
python main.py "https://github.com/stablyai/orca"
python main.py stablyai/orca

# 情况三：网文（微信公众号 / 知乎 / 掘金 / 博客 / 本地 md 文件）
python main.py "https://mp.weixin.qq.com/s/xxxxxxxx"
python main.py ./某篇文章.md
```

其它：

```bash
python main.py --check                  # 自检
python main.py --show-schema            # 看目标库的列结构与字段映射
python main.py --list-fields            # 看 canonical 字段模板
python main.py "Dify" --dry-run         # 只生成本地 md/json
python main.py "Dify" --name "Dify 社区版" --deep --yes
python main.py "https://github.com/xxx/yyy" --no-search --yes
python main.py --batch inputs.txt       # 批量，每行一个输入
```

参数速查：

| 参数 | 作用 |
|---|---|
| `--name` | 直接指定工具名，跳过消歧 |
| `--yes` / `-y` | 非交互，多候选时自动取第一个 |
| `--deep` | 追加一次模型复核，质量更稳、成本略高 |
| `--dry-run` | 不写 Notion |
| `--no-notion` | 完全跳过 Notion |
| `--no-search` | 跳过联网搜索 |
| `--strict-notion` | Notion 不可用时直接报错退出（默认降级为只生成文档） |
| `--batch` | 批量处理 |

---

## 字段是怎么落到 Notion 上的

`src/fields.py` 定义了一套 **canonical 字段**（英文 key + 中文 label），这是全项目的稳定契约：

```
tool_name  description  highlights  is_ai       category      sub_category
tags       is_open_source  company  platforms   has_client    pricing
rating★    review★      website     github_url  github_stars  gitee_url
demo_url   docs_url     latest_release_url★     release_history_url★
local_port port_range   discovery_channel★      discovery_url★
source_url*  collected_at*
```

（带 `*` 的为可选列，库里没有就自动跳过；带 `★` 的是**派生字段** —— 不由模型填写，
由代码从输入类型 / 仓库地址推导出来，详见下表）

### 派生字段：为什么不问模型

模型在「这个工具是几星」「这篇文从哪看来的」这类问题上只会猜。这些值其实都有确定来源：

| 派生字段 | 来源 |
|---|---|
| `discovery_channel` 了解渠道 | 输入若是微信公众号 / 知乎文章 → 自动判定；否则留空 |
| `discovery_url` 了解链接 | 原始文章链接 / GitHub 仓库地址 |
| `latest_release_url` 最新版本 | `{仓库}/releases/latest` |
| `release_history_url` 历史版本 | `{仓库}/releases` |
| `rating` 推荐星级 | 主观评价，新建记录默认落「待评价」，留给你自己回填 |
| `review` 使用评价 | 主观评价，留空 |
| `has_client` 客户端 | 模型优先判断；判不出时由 `platforms` 兜底推导 |

**不硬编码列名**。运行时读取目标库真实结构，靠别名表做容错匹配：

```
Notion 列「工具描述」/「描述」/「Description」  →  description
Notion 列「GitHub 地址」/「github」             →  github_url
```

所以库改列名一般不用改代码，最多在 `FIELD_SPECS` 的 `aliases` 里补一个词。

### 选项对齐（避免把库搞脏）

像「是否开源」这种列在库里是**封闭枚举**（只有 是 / 否），「推荐星级」只有 ⭐ ~ ⭐⭐⭐⭐⭐ / 待评价。
模型输出的是「是（MIT 协议）」「4 星」这种说法，直接写进去会在库里堆出一堆语义重复的选项。

所以写入前会先做选项对齐：精确匹配 → 归一化（忽略大小写/空格/标点）→ 星级按星星个数 →
是/否 语义归一 → 唯一子串命中。

- **select 列**（单选、封闭枚举）：对不上就**不写**，并在输出里说明，绝不新建选项。
- **multi_select 列**（分类/标签这类本来就在扩张的）：优先对齐已有选项，对不上才按原值新建。

### 类型转换

按列类型走：`multi_select` → 拆列表；`rich_text` → 拼一行；
`number` → 提取数字（支持「90402」「约 9.0 万」「1.2k」这些写法）；
`url` → 校验必须 http 开头；`select` 选项名超 100 字自动截断；
不支持的类型（relation / files / formula…）自动跳过并在输出里列明，值仍保留在本地 md/json。

---

## 质量保障设计

几个刻意的约束，避免 Agent 变成"胡说八道生成器"：

1. **先证据、后生成**：模型只能基于采集到的材料写卡片，提示词里明确要求查不到就留空。
2. **星数硬校验**：GitHub 星数一律以 API 实测值覆盖模型输出；拿不到 API 数据时，
   模型若填了数字会被**主动清空**，防止过期数值污染知识库。
3. **URL 合法性校验**：不规范链接直接置空，不写进 Notion。
4. **查重三级策略**：标题精确 → 标题归一化（忽略大小写/空格/符号）→ GitHub 地址，
   最后还有个全量扫描兜底，避免「Cursor」和「cursor」被当成两个工具。
5. **读不到 ≠ 不存在**：Notion 无权限时会明确报错并降级，绝不把"读失败"当成"没有重复"。
6. **失败留痕**：任何一步失败，前面已产出的内容都留在 md/json 里，不会白跑。

---

## 常见问题

**接口报 404 `object_not_found`**
库里没把集成加进「连接」。见上文第 3 步。这是最高频的失败原因，且只能由你在 Notion 界面操作。

**抓不到公众号/知乎的正文**
平台有反爬。把正文复制成 `.md` 或 `.txt` 文件，用文件路径作为输入即可。

**某个字段在 Notion 里是空的**
要么库里没这列，要么该列类型不支持自动写入。命令输出会列明原因，值在本地 md/json 里都在。

**想换大模型**
只改 `.env` 的 `LLM_BASE_URL` 和 `LLM_MODEL`，代码不用动。

**项目移动了位置**
技能脚本用 `TOOL2NOTION_HOME` 指路，不用改脚本：
```bash
TOOL2NOTION_HOME=/新路径 sh skill/tool2notion/scripts/run.sh "Cursor" --yes
```

---

## 安全

- `.env` 已被 `.gitignore` 忽略，权限设为 `600`。
- 密钥只在内存中使用，不会被打进 md/json，也不会出现在日志里。
- 采集过程只**读**外部网站；唯一的写操作是往目标 Notion 库建一条记录。
