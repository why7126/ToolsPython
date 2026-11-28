---
id: "clean-large-files"
name: "项目大文件清理"
description: "按规则查找并清理 issues 下的截图、日志和原型图片，默认预览。"
tags: ["文件清理", "项目维护", "预览"]
entry: "clean_large_files.py"
command: "python3 clean_large_files.py /path/to/project"
---

# clean_large_files

> 分类：`Macbook` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](clean_large_files.py)

从项目根目录进入本工具：

```bash
cd "Macbook/clean_large_files"
```


清理 `issues` 目录下的大文件（BUG 截图、BUG 日志、需求原型图），释放磁盘空间。

脚本文件：`clean_large_files.py`（仅依赖 Python 3 标准库，无需安装第三方包）

## 功能说明

在指定目录及其所有子目录中，递归查找名为 `issues` 的目录，并按以下规则清理：

| # | 匹配路径 | 处理方式 |
|---|----------|----------|
| 1 | `issues/bugs/{archive,plan,review}/BUG-*/screenshots` | 删除整个目录 |
| 2 | `issues/bugs/{archive,plan,review}/BUG-*/logs` | 删除整个目录 |
| 3 | `issues/requirements/{archive,plan,review}/REQ-*/prototype/*/*.<图片格式>` | 仅删除匹配的图片文件 |

说明：

- `BUG-*`、`REQ-*` 对应形如 `BUG-xxxx-xxxx`、`REQ-xxx-xxxx` 的目录。
- 规则 3 只处理 `prototype/<子目录>/` 下的图片文件，不会删除子目录本身，也不会删除其他类型文件。
- 默认图片格式：`png`、`jpg`、`jpeg`、`gif`、`bmp`、`webp`、`svg`、`tif`、`tiff`、`ico`、`heic`、`avif`，后缀不区分大小写（`.PNG`、`.JPG` 同样匹配）。

## 用法

```bash
python clean_large_files.py <目录> [--execute] [-y] [--ext 后缀列表]
```

### 参数

| 参数 | 说明 |
|------|------|
| `<目录>` | 必填。要扫描的目录，可以是项目根目录，也可以是包含多个项目的上级目录 |
| `--execute` | 真正执行删除。不加此参数时仅预览，不删除任何内容 |
| `-y`, `--yes` | 执行删除时跳过确认提示（需配合 `--execute`） |
| `--ext` | 自定义原型目录下要删除的文件后缀，逗号分隔，带不带点均可。指定后会替换默认列表 |

### 示例

```bash
# 1. 预览（默认行为，不会删除任何内容）
python clean_large_files.py /path/to/project

# 2. 确认无误后正式删除（会再次询问确认）
python clean_large_files.py /path/to/project --execute

# 3. 不询问，直接删除（适合脚本或定时任务）
python clean_large_files.py /path/to/project --execute -y

# 4. 自定义图片/文件后缀
python clean_large_files.py /path/to/project --ext png,jpg,psd,sketch
```

## 输出示例

预览模式：

```
[预览] 可删除 目录: /path/to/project/issues/bugs/archive/BUG-0001-0001/screenshots  (12.40 MB)
[预览] 可删除 目录: /path/to/project/issues/bugs/plan/BUG-0002-0003/logs  (3.20 MB)
[预览] 可删除 文件: /path/to/project/issues/requirements/review/REQ-001-0002/prototype/home/index.png  (850.12 KB)

共 3 项，合计 16.43 MB

当前为预览模式，未删除任何内容。确认无误后加 --execute 执行。
```

执行模式结束后会汇总：

```
完成：成功 3 项，失败 0 项，释放约 16.43 MB
```

## 安全机制

- **默认预览**：不加 `--execute` 时只列出将被删除的内容及大小，不做任何修改。
- **二次确认**：执行删除前会提示确认，输入 `y` / `yes` 才会继续（可用 `-y` 跳过）。
- **不跟随软链接**：遇到软链接的目录或文件会直接跳过，不会误删链接指向的内容。
- **跳过无关目录**：扫描时忽略 `.git`、`node_modules`、`.venv`、`venv`、`__pycache__`。
- **容错**：单项删除失败（如权限不足）只会报错并继续处理其余项。

## 退出码

| 退出码 | 含义 |
|--------|------|
| `0` | 正常完成（含预览、无可清理内容、用户取消） |
| `1` | 参数错误（目录不存在、`--ext` 为空） |
| `2` | 删除过程中有部分项失败 |

## 注意事项

- **删除不可恢复**，不会进入回收站。请务必先预览，核对清单后再加 `--execute`。
- 规则 3 默认包含 `svg`、`psd` 之外的常见图片格式；如果原型目录下的 `.svg` 是需要保留的源文件，请用 `--ext` 显式指定要删除的后缀，把它排除。
- 如需调整清理的阶段目录（`archive` / `plan` / `review`）或 BUG 子目录（`screenshots` / `logs`），修改脚本顶部的 `STAGES`、`BUG_SUBDIRS` 常量即可。
