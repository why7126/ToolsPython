---
id: "openai-models"
name: "OpenAI 模型信息抓取"
description: "抓取模型信息，生成汇总 CSV 和各模型的 Markdown、JSON、图标。"
tags: ["OpenAI", "模型目录", "CSV", "抓取"]
entry: "fetch_openai_models.py"
command: "python3 fetch_openai_models.py --out ./openai_models"
---

# OpenAI 模型信息抓取脚本

> 分类：`Model` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](fetch_openai_models.py)

从项目根目录进入本工具：

```bash
cd "Model/OpenAI"
```


`fetch_openai_models.py` 从 OpenAI 开发者官网抓取全部模型的信息，输出为一份汇总 CSV，加上每个模型各自一个子目录（图标、Markdown 原文、JSON）。

## 数据来源

| 来源    | 地址                                                    | 用途                              |
| ----- | ----------------------------------------------------- | ------------------------------- |
| 模型列表页 | `https://developers.openai.com/api/docs/models/all`   | 发现全部模型、是否已弃用                    |
| 模型信息页 | `https://developers.openai.com/api/docs/models/<模型名>` | 参数、价格、接口、特性、工具（脚本读取它的 `.md` 版本） |
| 价格页   | `https://developers.openai.com/api/docs/pricing`      | 补全模型信息页里没有的价格（只取 Standard 档）    |
| 更新日志  | `https://developers.openai.com/api/docs/changelog`    | 发布日期的兜底来源                       |

## 安装与运行

```bash
pip install requests beautifulsoup4

python fetch_openai_models.py                        # 抓取全部模型，输出到 ./openai_models/
python fetch_openai_models.py --only gpt-6.1-sol,gpt-image-2
python fetch_openai_models.py --exclude-deprecated   # 跳过已弃用模型
python fetch_openai_models.py --icon og              # 图标改用每个页面的 og:image
python fetch_openai_models.py --out ./data --workers 6 --delay 0.5
```

| 参数                     | 默认值             | 说明                                                             |
| ---------------------- | --------------- | -------------------------------------------------------------- |
| `--out`                | `openai_models` | 输出目录                                                           |
| `--only`               | 空               | 只抓取指定模型，逗号分隔                                                   |
| `--exclude-deprecated` | 关               | 跳过已弃用模型（默认会抓取，`deprecated` 字段为 true）                           |
| `--icon`               | `logo`          | `logo`：所有模型用同一个 OpenAI logo；`og`：每个模型页面的 og:image；`none`：不下载图标 |
| `--workers`            | 4               | 并发数                                                            |
| `--delay`              | 0.2             | 每个请求前等待的秒数                                                     |

需要能访问 `developers.openai.com`。个别模型抓取失败不会中断整个脚本，运行结束时会列出失败的模型。

## 输出结构

```
openai_models/
├── models.csv                 # 汇总所有模型
├── gpt-6.1-sol/
│   ├── icon.svg               # 模型图标
│   ├── gpt-6.1-sol.md         # 模型信息页 Markdown 原文
│   └── gpt-6.1-sol.json       # 该模型的完整结构化数据
├── gpt-image-2/
│   └── ...
```

`models.csv` 为 UTF-8（带 BOM，Excel 可直接打开）。列表类字段用 `; ` 连接，价格相关列见下文。

## 字段对应

| #     | 内容                  | JSON 字段                 | 来源 / 说明                                                                                           |
| ----- | ------------------- | ----------------------- | ------------------------------------------------------------------------------------------------- |
| 1     | 模型名称                | `model_name`            | 页面上的 Model ID；展示名在 `display_name`                                                                 |
| 2     | 模型图标                | `icon_file`、`icon_url`  | 见 `--icon`                                                                                        |
| 3     | 模型厂商                | `vendor`                | 固定为 `OpenAI`                                                                                      |
| 4     | 模型类型（多选）            | `model_types`           | **推断**：根据支持的接口、输出模态、是否支持推理，如 Reasoning Models、Chat Models、Realtime Models、Image Generation Models |
| 5     | 模型主页                | `homepage`              |                                                                                                   |
| 6     | 模型系列                | `series`                | **推断**：由模型 ID 得出，如 `gpt-6.1-sol` → `GPT-6.1`                                                      |
| 7     | 模型描述                | `description`           | 页面正文；一句话简介在 `tagline`                                                                             |
| 8     | 输入模态（多选）            | `input_modalities`      | Text（文本）、Image（图片）、Audio（音频）、Video（视频）、File（文件）                                                   |
| 9     | 输出模态（多选）            | `output_modalities`     | 同上                                                                                                |
| 10    | 模型上下文长度             | `context_length`        | token 数                                                                                           |
| 11    | 最大输入长度              | `max_input_tokens`      | 页面有才填                                                                                             |
| 12    | 最大输出长度              | `max_output_tokens`     |                                                                                                   |
| 13    | 最大思维链长度             | `max_reasoning_tokens`  | 页面没有该数据，一般为空；可用的推理强度另存在 `reasoning_efforts`                                                       |
| 14    | 知识截止时间              | `knowledge_cutoff`      | `YYYY-MM-DD`，只有年月时日取 01                                                                           |
| 15    | 支持接口                | `endpoints`             | 如 Chat Completions、Responses、Batch、Realtime                                                       |
| 16    | 模型特性                | `features`              | 如 streaming、function_calling；不支持的在 `unsupported_features`                                         |
| 17    | 支持工具                | `tools`                 | 如 web_search、file_search、computer_use                                                             |
| 18    | 发布日期                | `release_date`          | `YYYY-MM-DD`，来源见 `release_date_source`                                                            |
| 19–22 | 文本 / 图片 / 音频 / 视频价格 | `pricing`、`pricing_all` | 见下文                                                                                               |

另有 `snapshots`、`default_snapshot`、`deprecated`、`pricing_notes`（价格备注）、`pricing_source`、`pricing_unparsed`、`md_file`、`json_file` 等辅助字段。

页面上没有的信息一律留空，不会猜测；价格缺失填 `-`。

## 价格

### 计价单位

价格不只有 `$/M tokens` 一种，脚本会把页面上的各种计价方式统一成下面的写法：

| 页面写法                                   | 单位字段                             |
| -------------------------------------- | -------------------------------- |
| 1M tokens / MTok                       | `$/M tokens`                     |
| 1K tokens                              | `$/K tokens`                     |
| image                                  | `$/张`                            |
| minute                                 | `$/分钟`                           |
| second                                 | `$/秒`                            |
| hour                                   | `$/小时`                           |
| video                                  | `$/个视频`                          |
| 1M characters                          | `$/1M字符`                         |
| 1K calls                               | `$/1K次调用`                        |
| request / session / container / GB-day | `$/次请求`、`$/个会话`、`$/个容器`、`$/GB·天` |

无法识别的单位保留原文，写成 `$/<原文>`。

### 两层结构

- **`pricing_all`**：全部价格条目的列表。一个条目对应一个「模态 + 计价单位 + 规格」组合，字段为 `modality`、`unit`、`label`、`input`、`output`、`cache_read`、`cache_write`、`cache_storage`。图片按「质量 × 尺寸」报价时，每种规格一条，规格写在 `label`，例如 `High · 1024x1536`。
- **`pricing`**：每个模态（`text`、`image`、`audio`、`video`）挑出的一个主价格，对应需求里的 19–22 项，字段为 `unit`、`input`、`output`、`cache_read`、`cache_write`、`cache_storage`。优先取无规格标签的 `$/M tokens`，没有则取该模态的第一个条目。

CSV 里主价格展开为 `price_<模态>_<字段>` 共 24 列（如 `price_audio_unit`、`price_text_input`），全部条目放在 `pricing_all` 列（JSON 字符串）。需要 `$/分钟`、`$/张` 的明细时，读 `pricing_all`。

价格没有的字段填 `-`。例如 `cache_write`、`cache_storage` 大多数模型没有。

### 判定规则

- **价格页只取 Standard 档**，Batch、Flex、Priority 等其他档位不收录；表格里的 long context 列也不取，只取默认（short context）档。
- **以模型信息页为主**：价格页只补全模型信息页里完全没有价格的模态，不会覆盖已有数据。`pricing_source` 标明来源：`model_page`、`pricing_page`、`model_page+pricing_page`，没有价格则为空。
- **单位判定顺序**：单元格里的写法（如 `$0.04 / image`）→ 表头里的写法（如 `Price (per minute)`）→ 所在小节标题 → 默认 `1M tokens`。
- **输入 / 输出判定**：表头写明 Input、Output、Cached input、Cache writes 的按表头；只有一个价格列且没标注时，按张、按视频计价的记为输出价格，其余记为输入价格。
- **模态判定**：优先看表里的 Modality 或 Category 列，其次看所在小节标题（含 image、audio、speech、transcription、video 等词），都没有则按文本。
- **规格标签**：价格表里除模型名、模态、价格之外的列（质量、尺寸、类别等）拼成 `label`；「质量 × 尺寸」这类矩阵表里，列名（如 `1024x1024`）也进 `label`。图片模态下没有标注单位的矩阵价格表，默认按张计价。
- 无法归入以上规则的价格行保存在 `pricing_unparsed`，不会丢弃。

## 推断与近似的字段

- **模型类型、模型系列**是脚本根据接口、模态和模型 ID 推断的，页面本身没有对应分类。推断规则在 `infer_types`、`infer_series` 两个函数里，可按需调整。
- **发布日期**页面没有直接提供，按以下顺序取：快照名里的日期（如 `gpt-image-2-2026-04-21`，取最早）→ 更新日志里最早提到该模型的日期（近似值）→ 空。
- **图标**官网没有每个模型单独的图标，默认所有模型使用同一个 OpenAI logo。

## 已知限制

- 价格页和个别特殊模型页（图片、转写、语音等）的表格结构可能与脚本假设不一致，首次运行后建议抽查几个模型的价格。解析不对时，改 `rows_to_entries`（通用表格解析）、`metric_table_entries`（`Metric | Price | Unit` 表格）或 `parse_pricing_page`（价格页）。
- `gpt-rosalind-research` 等在列表页只链接到价格页、没有独立信息页的模型不会被抓取。
- 页面结构变化可能导致字段为空，脚本不会因此报错，请留意结果里的空值。
