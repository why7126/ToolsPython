---
id: "organize-by-date"
name: "按日期整理文件"
description: "按创建日期归档文件，支持预览、复制和同名冲突处理。"
tags: ["文件整理", "日期归档", "预览"]
entry: "organize_by_date.py"
command: "python3 organize_by_date.py ~/Downloads --dry-run"
---

# organize_by_date.py 使用说明

> 分类：`Macbook` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](organize_by_date.py)

从项目根目录进入本工具：

```bash
cd "Macbook/organize_by_date"
```


## 功能简介

`organize_by_date.py` 用于按文件**创建日期**整理指定目录下的文件。脚本会以 `YYMMDD`（两位年、两位月、两位日）为名创建文件夹，并把对应日期的文件放入其中。

例如，2024 年 3 月 15 日创建的文件会被放入 `240315/` 文件夹。

整理前：

```
photos/
├── a.jpg        (创建于 2024-03-15)
├── b.png        (创建于 2024-03-15)
├── c.pdf        (创建于 2024-03-16)
└── archive/     (子目录，不处理)
```

整理后：

```
photos/
├── 240315/
│   ├── a.jpg
│   └── b.png
├── 240316/
│   └── c.pdf
└── archive/     (保持不变)
```

## 主要特性

- **只处理文件**：目录下的子目录及其内容不会被处理。
- **按创建日期分类**：文件夹命名格式为 `YYMMDD`。
- **同名冲突保护**：目标文件夹内已有同名文件时，自动重命名为 `name_1.ext`、`name_2.ext`，不会覆盖。
- **预览模式**：`--dry-run` 只显示将要执行的操作，不改动任何文件。
- **复制模式**：`--copy` 复制文件而不是移动，保留原文件。
- **跳过隐藏文件**：默认忽略以 `.` 开头的文件，可用参数开启。
- **跳过脚本自身**：脚本放在被整理目录中也不会移动自己。
- **错误容忍**：单个文件处理失败不会中断整体流程，最后统一汇总。

## 环境要求

- Python 3.6 及以上
- 仅使用标准库，无需安装第三方依赖

## 使用方法

```bash
python organize_by_date.py [目录] [选项]
```

| 参数 | 说明 |
|------|------|
| `directory` | 要整理的目录，省略时为当前目录 |
| `-n`, `--dry-run` | 仅预览，不实际移动或复制 |
| `-c`, `--copy` | 复制文件而不是移动 |
| `--include-hidden` | 同时处理以 `.` 开头的隐藏文件 |

### 示例

```bash
# 1. 先预览（推荐第一次使用时执行）
python organize_by_date.py ~/Downloads --dry-run

# 2. 确认无误后正式整理
python organize_by_date.py ~/Downloads

# 3. 整理当前目录
python organize_by_date.py

# 4. 复制而不移动，并包含隐藏文件
python organize_by_date.py ~/Downloads --copy --include-hidden
```

### 输出示例

```
[预览] a.jpg -> 240315/a.jpg
[预览] b.png -> 240315/b.png
[预览] c.pdf -> 240316/c.pdf

完成：处理 3 个，跳过 0 个，失败 0 个（预览模式，未实际修改）
```

## 关于"创建日期"

不同系统对创建时间的支持不同，脚本按以下规则获取：

| 系统 | 使用的时间 |
|------|-----------|
| macOS | 文件真实创建时间（`st_birthtime`） |
| Windows | 文件真实创建时间 |
| Linux | 多数文件系统不记录创建时间，回退为**修改时间** |

> 注意：文件被复制或下载到新位置后，其创建时间可能变为复制时刻，整理结果会据此而定。

## 注意事项

1. 首次使用建议先加 `--dry-run` 预览结果。
2. 已存在的 `YYMMDD` 文件夹属于子目录，不会被处理，但新文件会被放入同名文件夹中。
3. 默认是**移动**文件，如需保留原文件请使用 `--copy`。
4. 对重要数据操作前，建议先做好备份。
