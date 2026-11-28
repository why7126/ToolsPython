# 工具索引

共 **30 个工具 / 14 个分类**。自动涵盖项目下所有业务分类目录及嵌套工具。

[打开 HTML 搜索导航](tools.html) · 使用编辑器搜索查找工具名、用途或标签。

## 分类导航

- [智能代理 · Agent](#agent) — 5 个工具
- [Cursor 工具 · cursor](#cursor) — 1 个工具
- [容器镜像 · Docker](#docker) — 2 个工具
- [下载工具 · Download](#download) — 1 个工具
- [飞书工具 · Feishu](#feishu) — 2 个工具
- [网页采集 · firecrawl](#firecrawl) — 6 个工具
- [格式转换 · FormatConvert](#formatconvert) — 1 个工具
- [JSON 数据 · json](#json) — 1 个工具
- [文件与系统 · Macbook](#macbook) — 3 个工具
- [模型信息 · Model](#model) — 1 个工具
- [状态监控 · monitor](#monitor) — 1 个工具
- [Notion 工具 · Notion](#notion) — 2 个工具
- [语音制作 · Voices](#voices) — 1 个工具
- [微信文章 · WechatArticle](#wechatarticle) — 3 个工具

<a id="agent"></a>

## 智能代理 · Agent

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 基础 LLM 客户端 | 封装 OpenAI 兼容接口和流式响应，供 Agent 示例共享。 | LLM / API / 共享模块 | [README](Agent/AgentModes/LLM/README.md) |
| 规划与执行智能体 | 将问题拆为行动计划，再逐步执行得出答案。 | Agent / 规划 / 推理 | [README](Agent/AgentModes/PlanAndSolveAgent/README.md) |
| ReAct 智能体 | 交替进行推理和工具调用，使用搜索工具获取外部信息。 | Agent / ReAct / 搜索 | [README](Agent/AgentModes/ReActAgent/README.md) |
| 反思智能体 | 生成代码后进行反思评审并迭代优化。 | Agent / 反思 / 代码生成 | [README](Agent/AgentModes/ReflectionAgent/README.md) |
| Tool2Notion | 采集工具信息并生成结构化文档，可写入 Notion 工具库。 | Agent / 工具采集 / Notion / LLM | [README](Agent/Tool2Notion/README.md) |

### 基础 LLM 客户端

- 目录：`Agent/AgentModes/LLM/`
- 入口：[BasicLLM.py](Agent/AgentModes/LLM/BasicLLM.py)
- 文档：[README](Agent/AgentModes/LLM/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Agent/AgentModes/LLM"
python3 BasicLLM.py
```

### 规划与执行智能体

- 目录：`Agent/AgentModes/PlanAndSolveAgent/`
- 入口：[PlanAndSolveAgent.py](Agent/AgentModes/PlanAndSolveAgent/PlanAndSolveAgent.py)
- 文档：[README](Agent/AgentModes/PlanAndSolveAgent/README.md)
- 相关文档：[PlanAndSolveAgent.md](Agent/AgentModes/PlanAndSolveAgent/PlanAndSolveAgent.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Agent/AgentModes/PlanAndSolveAgent"
python3 PlanAndSolveAgent.py
```

### ReAct 智能体

- 目录：`Agent/AgentModes/ReActAgent/`
- 入口：[ReActAgent.py](Agent/AgentModes/ReActAgent/ReActAgent.py)
- 文档：[README](Agent/AgentModes/ReActAgent/README.md)
- 相关文档：[ReActAgent.md](Agent/AgentModes/ReActAgent/ReActAgent.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Agent/AgentModes/ReActAgent"
python3 ReActAgent.py
```

### 反思智能体

- 目录：`Agent/AgentModes/ReflectionAgent/`
- 入口：[ReflectionAgent.py](Agent/AgentModes/ReflectionAgent/ReflectionAgent.py)
- 文档：[README](Agent/AgentModes/ReflectionAgent/README.md)
- 相关文档：[ReflectionAgent.md](Agent/AgentModes/ReflectionAgent/ReflectionAgent.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Agent/AgentModes/ReflectionAgent"
python3 ReflectionAgent.py
```

### Tool2Notion

- 目录：`Agent/Tool2Notion/`
- 入口：[main.py](Agent/Tool2Notion/main.py)
- 文档：[README](Agent/Tool2Notion/README.md)
- 相关文档：[SKILL.md](Agent/Tool2Notion/skill/tool2notion/SKILL.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Agent/Tool2Notion"
python3 main.py "工具名称" --yes --dry-run
```

<a id="cursor"></a>

## Cursor 工具 · cursor

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| Cursor 聊天记录导出 | 读取 Cursor 本地工作区数据库，发现聊天并导出为 Markdown。 | Cursor / 聊天记录 / Markdown / 文档导出 | [README](cursor/chat_export/README.md) |

### Cursor 聊天记录导出

- 目录：`cursor/chat_export/`
- 入口：[cursor-chat-export/chat.py](cursor/chat_export/cursor-chat-export/chat.py)
- 文档：[README](cursor/chat_export/README.md)
- 相关文档：[README.md](cursor/chat_export/cursor-chat-export/README.md)
- 相关文档：[export-methods.md](cursor/chat_export/docs/export-methods.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "cursor/chat_export"
cd cursor-chat-export && python3 chat.py --help
```

<a id="docker"></a>

## 容器镜像 · Docker

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| Docker 镜像清理 | 按仓库、标签及日期筛选镜像，保留最近版本，默认仅预览。 | Docker / 镜像 / 文件清理 / 预览 | [README](Docker/docker_image_cleanup/README.md) |
| Docker 镜像打包 | 拉取镜像、重命名并保存为压缩归档，可选择保留源镜像。 | Docker / 镜像 / 打包 | [README](Docker/docker_image_pack/README.md) |

### Docker 镜像清理

- 目录：`Docker/docker_image_cleanup/`
- 入口：[docker_image_cleanup.py](Docker/docker_image_cleanup/docker_image_cleanup.py)
- 文档：[README](Docker/docker_image_cleanup/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Docker/docker_image_cleanup"
python3 docker_image_cleanup.py --help
```

### Docker 镜像打包

- 目录：`Docker/docker_image_pack/`
- 入口：[docker_image_pack.py](Docker/docker_image_pack/docker_image_pack.py)
- 文档：[README](Docker/docker_image_pack/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Docker/docker_image_pack"
python3 docker_image_pack.py --help
```

<a id="download"></a>

## 下载工具 · Download

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 喔图相册下载 | 从喔图相册批量下载图片，支持滚动加载、并发和断点续传。 | 下载 / 相册 / 图片 | [README](Download/Alltuu/README.md) |

### 喔图相册下载

- 目录：`Download/Alltuu/`
- 入口：[alltuu_downloader.py](Download/Alltuu/alltuu_downloader.py)
- 文档：[README](Download/Alltuu/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Download/Alltuu"
python3 alltuu_downloader.py --help
```

<a id="feishu"></a>

## 飞书工具 · Feishu

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 飞书文档批量下载 | 读取 .url 快捷方式，批量导出飞书文档及附件并保留目录结构。 | 飞书 / 下载 / 文档导出 | [README](Feishu/feishu_download/README.md) |
| 飞书文档内容读取 | 演示获取应用访问令牌并读取指定飞书文档内容。 | 飞书 / API / Markdown | [README](Feishu/get_feishu_doc_content/README.md) |

### 飞书文档批量下载

- 目录：`Feishu/feishu_download/`
- 入口：[feishu_download.py](Feishu/feishu_download/feishu_download.py)
- 文档：[README](Feishu/feishu_download/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Feishu/feishu_download"
python3 feishu_download.py --help
```

### 飞书文档内容读取

- 目录：`Feishu/get_feishu_doc_content/`
- 入口：[get_feishu_doc_content.py](Feishu/get_feishu_doc_content/get_feishu_doc_content.py)
- 文档：[README](Feishu/get_feishu_doc_content/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Feishu/get_feishu_doc_content"
python3 get_feishu_doc_content.py
```

<a id="firecrawl"></a>

## 网页采集 · firecrawl

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 站点整站抓取 | 提交站点抓取任务并等待返回结果。 | Firecrawl / 抓取 / 整站 | [README](firecrawl/crawl/README.md) |
| 抓取任务状态查询 | 查询指定 Firecrawl 抓取任务的状态和结果。 | Firecrawl / 任务状态 | [README](firecrawl/get_crawl_status/README.md) |
| 网页 Markdown / HTML 抓取 | 抓取单页并返回 Markdown 与 HTML。 | Firecrawl / 抓取 / Markdown / HTML | [README](firecrawl/scrape/README.md) |
| 网页结构化提取 | 使用 Pydantic Schema 从网页提取结构化 JSON。 | Firecrawl / JSON / Schema | [README](firecrawl/scrape_json_mode/README.md) |
| 网页提示词提取 | 使用自然语言提示词提取网页内容，无需预定义 Schema。 | Firecrawl / JSON / LLM | [README](firecrawl/scrape_without_schema/README.md) |
| 网页搜索 | 通过 Firecrawl 搜索关键词并返回搜索结果。 | Firecrawl / 搜索 | [README](firecrawl/search/README.md) |

### 站点整站抓取

- 目录：`firecrawl/crawl/`
- 入口：[crawl.py](firecrawl/crawl/crawl.py)
- 文档：[README](firecrawl/crawl/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/crawl"
python3 crawl.py
```

### 抓取任务状态查询

- 目录：`firecrawl/get_crawl_status/`
- 入口：[get_crawl_status.py](firecrawl/get_crawl_status/get_crawl_status.py)
- 文档：[README](firecrawl/get_crawl_status/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/get_crawl_status"
python3 get_crawl_status.py
```

### 网页 Markdown / HTML 抓取

- 目录：`firecrawl/scrape/`
- 入口：[scrape.py](firecrawl/scrape/scrape.py)
- 文档：[README](firecrawl/scrape/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/scrape"
python3 scrape.py
```

### 网页结构化提取

- 目录：`firecrawl/scrape_json_mode/`
- 入口：[scrape_json_mode.py](firecrawl/scrape_json_mode/scrape_json_mode.py)
- 文档：[README](firecrawl/scrape_json_mode/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/scrape_json_mode"
python3 scrape_json_mode.py
```

### 网页提示词提取

- 目录：`firecrawl/scrape_without_schema/`
- 入口：[scrape_without_schema.py](firecrawl/scrape_without_schema/scrape_without_schema.py)
- 文档：[README](firecrawl/scrape_without_schema/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/scrape_without_schema"
python3 scrape_without_schema.py
```

### 网页搜索

- 目录：`firecrawl/search/`
- 入口：[search.py](firecrawl/search/search.py)
- 文档：[README](firecrawl/search/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "firecrawl/search"
python3 search.py
```

<a id="formatconvert"></a>

## 格式转换 · FormatConvert

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| Base64 转图片 | 将 Base64 字符串或 Data URL 解码写入图片文件。 | Base64 / 图片 / 格式转换 | [README](FormatConvert/Images/bs64toimg/README.md) |

### Base64 转图片

- 目录：`FormatConvert/Images/bs64toimg/`
- 入口：[bs64toimg.py](FormatConvert/Images/bs64toimg/bs64toimg.py)
- 文档：[README](FormatConvert/Images/bs64toimg/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "FormatConvert/Images/bs64toimg"
python3 -c "from bs64toimg import base64_to_image; help(base64_to_image)"
```

<a id="json"></a>

## JSON 数据 · json

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| JSON 图片链接提取 | 读取本地 JSON 中的嵌套列表，逐条输出 photoPathUrl。 | JSON / 图片 / 数据提取 | [README](json/get_json/README.md) |

### JSON 图片链接提取

- 目录：`json/get_json/`
- 入口：[get_json.py](json/get_json/get_json.py)
- 文档：[README](json/get_json/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "json/get_json"
python3 get_json.py
```

<a id="macbook"></a>

## 文件与系统 · Macbook

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 项目大文件清理 | 按规则查找并清理 issues 下的截图、日志和原型图片，默认预览。 | 文件清理 / 项目维护 / 预览 | [README](Macbook/clean_large_files/README.md) |
| 应用图标提取 | 批量提取 macOS 应用图标，输出 ICNS 和 PNG 文件。 | macOS / 图标 / PNG / ICNS | [README](Macbook/extract_app_icons/README.md) |
| 按日期整理文件 | 按创建日期归档文件，支持预览、复制和同名冲突处理。 | 文件整理 / 日期归档 / 预览 | [README](Macbook/organize_by_date/README.md) |

### 项目大文件清理

- 目录：`Macbook/clean_large_files/`
- 入口：[clean_large_files.py](Macbook/clean_large_files/clean_large_files.py)
- 文档：[README](Macbook/clean_large_files/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Macbook/clean_large_files"
python3 clean_large_files.py /path/to/project
```

### 应用图标提取

- 目录：`Macbook/extract_app_icons/`
- 入口：[extract_app_icons.py](Macbook/extract_app_icons/extract_app_icons.py)
- 文档：[README](Macbook/extract_app_icons/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Macbook/extract_app_icons"
python3 extract_app_icons.py --apps Safari --output ~/Desktop/icons
```

### 按日期整理文件

- 目录：`Macbook/organize_by_date/`
- 入口：[organize_by_date.py](Macbook/organize_by_date/organize_by_date.py)
- 文档：[README](Macbook/organize_by_date/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Macbook/organize_by_date"
python3 organize_by_date.py ~/Downloads --dry-run
```

<a id="model"></a>

## 模型信息 · Model

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| OpenAI 模型信息抓取 | 抓取模型信息，生成汇总 CSV 和各模型的 Markdown、JSON、图标。 | OpenAI / 模型目录 / CSV / 抓取 | [README](Model/OpenAI/README.md) |

### OpenAI 模型信息抓取

- 目录：`Model/OpenAI/`
- 入口：[fetch_openai_models.py](Model/OpenAI/fetch_openai_models.py)
- 文档：[README](Model/OpenAI/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Model/OpenAI"
python3 fetch_openai_models.py --out ./openai_models
```

<a id="monitor"></a>

## 状态监控 · monitor

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 页面库存监控 | 轮询示例商品页面的库存状态，变化时触发桌面、声音或可选邮件通知。 | 监控 / 库存 / 通知 | [README](monitor/monitor_chatgpt_plus/README.md) |

### 页面库存监控

- 目录：`monitor/monitor_chatgpt_plus/`
- 入口：[monitor_chatgpt_plus.py](monitor/monitor_chatgpt_plus/monitor_chatgpt_plus.py)
- 文档：[README](monitor/monitor_chatgpt_plus/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "monitor/monitor_chatgpt_plus"
python3 monitor_chatgpt_plus.py
```

<a id="notion"></a>

## Notion 工具 · Notion

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| Notion 数据库结构查询 | 读取数据库属性名、类型和单选、多选字段的选项。 | Notion / Schema / API | [README](Notion/get_notion_schema/README.md) |
| Markdown / HTML 导入 Notion | 将本地文档转换为 Notion 页面，按数据库结构映射属性。 | Notion / 文档导入 / Markdown / HTML | [README](Notion/md_html2notion/README.md) |

### Notion 数据库结构查询

- 目录：`Notion/get_notion_schema/`
- 入口：[get_notion_schema.py](Notion/get_notion_schema/get_notion_schema.py)
- 文档：[README](Notion/get_notion_schema/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Notion/get_notion_schema"
python3 get_notion_schema.py
```

### Markdown / HTML 导入 Notion

- 目录：`Notion/md_html2notion/`
- 入口：[md_html2notion.py](Notion/md_html2notion/md_html2notion.py)
- 文档：[README](Notion/md_html2notion/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Notion/md_html2notion"
python3 md_html2notion.py article.md
```

<a id="voices"></a>

## 语音制作 · Voices

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 中泰对话生成 | 生成中文女声与泰语男声的双人对话音频及双语文稿。 | TTS / 中文 / 泰语 / 音频 | [README](Voices/%E4%B8%AD%E6%B3%B0%E5%AF%B9%E8%AF%9D%E7%94%9F%E6%88%90/README.md) |

### 中泰对话生成

- 目录：`Voices/中泰对话生成/`
- 入口：[make_dialogue.py](Voices/%E4%B8%AD%E6%B3%B0%E5%AF%B9%E8%AF%9D%E7%94%9F%E6%88%90/make_dialogue.py)
- 文档：[README](Voices/%E4%B8%AD%E6%B3%B0%E5%AF%B9%E8%AF%9D%E7%94%9F%E6%88%90/README.md)
- 相关文档：[中泰对话_文稿.txt](Voices/%E4%B8%AD%E6%B3%B0%E5%AF%B9%E8%AF%9D%E7%94%9F%E6%88%90/%E4%B8%AD%E6%B3%B0%E5%AF%B9%E8%AF%9D_%E6%96%87%E7%A8%BF.txt)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "Voices/中泰对话生成"
python3 make_dialogue.py
```

<a id="wechatarticle"></a>

## 微信文章 · WechatArticle

| 工具 | 用途 | 标签 | 文档 |
|---|---|---|---|
| 微信文章转 HTML | 生成图片内嵌的单文件 HTML，便于离线阅读和分享。 | 微信 / HTML / 离线阅读 | [README](WechatArticle/wechat2html/README.md) |
| 微信文章转 Markdown | 将微信公众号文章转换为 Markdown，支持下载正文图片。 | 微信 / 抓取 / Markdown | [README](WechatArticle/wechat2md/README.md) |
| 微信文章归档 | 按文章标题建目录，同时保存元数据、Markdown 与 HTML。 | 微信 / 归档 / 元数据 / Markdown / HTML | [README](WechatArticle/wechat_archiver/README.md) |

### 微信文章转 HTML

- 目录：`WechatArticle/wechat2html/`
- 入口：[wechat2html.py](WechatArticle/wechat2html/wechat2html.py)
- 文档：[README](WechatArticle/wechat2html/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "WechatArticle/wechat2html"
python3 wechat2html.py "https://mp.weixin.qq.com/s/文章ID" -o article.html
```

### 微信文章转 Markdown

- 目录：`WechatArticle/wechat2md/`
- 入口：[wechat2md.py](WechatArticle/wechat2md/wechat2md.py)
- 文档：[README](WechatArticle/wechat2md/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "WechatArticle/wechat2md"
python3 wechat2md.py "https://mp.weixin.qq.com/s/文章ID" --download-images
```

### 微信文章归档

- 目录：`WechatArticle/wechat_archiver/`
- 入口：[wechat_archiver.py](WechatArticle/wechat_archiver/wechat_archiver.py)
- 文档：[README](WechatArticle/wechat_archiver/README.md)

在项目根目录执行（实际运行前请阅读 README 的依赖、配置和副作用说明）：

```bash
cd "WechatArticle/wechat_archiver"
python3 wechat_archiver.py "https://mp.weixin.qq.com/s/文章ID" --output-dir ./archive
```

## 维护索引

为每个工具创建独立子目录，并在 README.md 顶部维护元数据；支持多层分组。一级业务目录自动成为分类，无需修改生成器白名单。发现带元数据的 README 后，内部源码、模型数据、音频分段和内附项目均归属该工具，不重复收录。隐藏目录、虚拟环境、测试和构建目录不计为业务分类；空目录不会生成工具记录。

元数据采用 YAML 的简单子集：字符串使用 JSON 双引号，标签和相关文档使用 JSON 数组；不支持多行 YAML、注释或未加引号的值。分类从目录自动取得。

```yaml
---
id: "my-tool"
name: "工具名称"
description: "一句话用途"
tags: ["标签一", "标签二"]
entry: "main.py"
command: "python3 main.py --help"
docs: ["docs/usage.md"]
---
```

`id`、`name`、`description`、`tags`、`entry`、`command` 为必填项；`docs` 可省略。入口和相关文档必须是工具目录内真实存在的文件。

```bash
python3 build_tools_index.py          # 同时更新 HTML 和 Markdown
python3 build_tools_index.py --check  # 校验元数据、链接目标及索引是否过期
```

HTML 内嵌数据、样式和脚本，支持离线打开。搜索多个词时须全部匹配；分类与搜索、标签组合生效；多选标签采用“同时包含”。Markdown 提供文本搜索和相对文档链接。

目录整理后，旧的散落脚本路径已迁入同名工具子目录；外部定时任务或快捷命令如引用旧路径，需要同步更新。
