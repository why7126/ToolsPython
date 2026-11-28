---
id: "extract-app-icons"
name: "应用图标提取"
description: "批量提取 macOS 应用图标，输出 ICNS 和 PNG 文件。"
tags: ["macOS", "图标", "PNG", "ICNS"]
entry: "extract_app_icons.py"
command: "python3 extract_app_icons.py --apps Safari --output ~/Desktop/icons"
---

# extract_app_icons

> 分类：`Macbook` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](extract_app_icons.py)

从项目根目录进入本工具：

```bash
cd "Macbook/extract_app_icons"
```


批量提取 macOS 应用程序图标的 Python 脚本。为每个应用在统一目录下生成两个文件，并按应用的**英文名称**命名：

| 文件 | 说明 |
|------|------|
| `<英文名>.icns` | 从应用包中复制的原始图标 |
| `<英文名>.png`  | 由上述 icns 导出的 png 图片 |

例如：`Google Chrome.icns`、`Google Chrome.png`。

## 运行环境

- 操作系统：macOS（依赖系统自带的 `sips` 命令做 icns → png 转换）
- Python：3.x，仅使用标准库，无需安装第三方依赖

## 参数

| 参数 | 简写 | 默认值 | 说明 |
|------|------|--------|------|
| `--apps` | `-a` | 空（处理全部应用） | 应用程序列表，可指定一个或多个，**中文名、英文名均可**，支持模糊匹配 |
| `--output` | `-o` | `~/WorkSpaces/icons/soft` | 图标存储目录，不存在时自动创建 |
| `--search-dir` | 无 | `/Applications`、`~/Applications` | 扫描应用程序的目录，可指定多个 |

## 使用示例

```bash
# 1. 处理应用程序目录下的所有应用，输出到默认目录
python3 extract_app_icons.py

# 2. 只处理指定应用（中文名、英文名可混用）
python3 extract_app_icons.py --apps 微信 "Google Chrome" 访达

# 3. 指定输出目录
python3 extract_app_icons.py --output ~/Desktop/icons

# 4. 组合使用
python3 extract_app_icons.py -a Safari 备忘录 -o ~/Desktop/icons
```

> 应用名含空格时请用引号包裹。

## 工作流程

1. **扫描应用**：递归搜索指定目录下所有 `.app` 包（包含 `/Applications` 下的子目录，如 `Utilities`）。
2. **读取应用信息**
   - 英文名：优先取 `.app` 文件夹名，其次是 `CFBundleDisplayName`、`CFBundleName`、`CFBundleExecutable` 中第一个纯 ASCII 的值。
   - 中文名：读取 `Resources/zh_CN.lproj`、`zh-Hans.lproj` 等目录下的 `InfoPlist.strings`，必要时回退到 `Info.plist` 中的非 ASCII 名称。
3. **匹配应用**（仅在指定 `--apps` 时）：先做精确匹配（不区分大小写，可匹配文件夹名、英文名、中文名），无精确命中时再做包含式模糊匹配；未匹配到的名称会给出警告。
4. **定位图标**：读取 `Info.plist` 的 `CFBundleIconFile`；字段缺失或文件不存在时，在 `Contents/Resources` 下搜索 `*.icns`，优先选择名称含 `AppIcon` 的文件。
5. **输出**：复制 icns 到输出目录，再调用 `sips -s format png` 导出同名 png。

## 输出规则

- 文件名使用应用英文名，并把 `/ \ : * ? " < > |` 等非法字符替换为 `-`。
- **覆盖写入**：输出目录中已存在的同名 `.icns` / `.png` 会被直接覆盖。
- 同一个英文名对应多个应用时（例如不同目录下有同名应用），后处理的会覆盖先处理的。

## 运行输出示例

```
正在扫描应用程序目录: ['/Applications', '~/Applications']
共发现 86 个应用。
正在读取应用信息...
待处理应用数量: 86
输出目录: ~/WorkSpaces/icons/soft

[完成] Google Chrome -> Google Chrome.icns, Google Chrome.png
[完成] Safari -> Safari.icns, Safari.png
[跳过] SomeApp: 未找到 icns 图标文件
...

处理完成：成功 85 个，失败/跳过 1 个。
图标已保存至: ~/WorkSpaces/icons/soft
```

## 已知限制

- 仅支持以 `.icns` 形式存放图标的应用；使用 Asset Catalog（`Assets.car`）且 Resources 中没有 icns 的应用会被跳过并提示。
- 若应用没有纯英文名称且文件夹名为中文，则会用文件夹名命名文件。
- 中文名获取依赖应用自带的本地化资源，缺少中文本地化的应用只能用英文名匹配。
- png 尺寸取决于 icns 中 `sips` 默认导出的那一档（通常为 icns 内的最大尺寸之一）。
