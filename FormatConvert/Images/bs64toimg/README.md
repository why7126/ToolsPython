---
id: "base64-to-image"
name: "Base64 转图片"
description: "将 Base64 字符串或 Data URL 解码写入图片文件。"
tags: ["Base64", "图片", "格式转换"]
entry: "bs64toimg.py"
command: "python3 -c \"from bs64toimg import base64_to_image; help(base64_to_image)\""
---

> [工具总览](../../../TOOLS.md) · [HTML 导航](../../../tools.html) · [脚本入口](bs64toimg.py)

# Base64 转图片

将 Base64 字符串或 Data URL 解码写入图片文件。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。仅使用 Python 标准库。

## 配置、输入与输出

导入 base64_to_image(base64_str, output_path) 调用。输入应为完整有效的 Base64；output_path 必须包含目录，如 ./output/image.png。脚本内置样例不保证有效，请替换后再执行。会创建目录并覆盖目标文件。

## 从项目根目录运行

```bash
cd "FormatConvert/Images/bs64toimg"
python3 -c "from bs64toimg import base64_to_image; help(base64_to_image)"
```

