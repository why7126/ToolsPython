---
id: "wechat2md"
name: "微信文章转 Markdown"
description: "将微信公众号文章转换为 Markdown，支持下载正文图片。"
tags: ["微信", "抓取", "Markdown"]
entry: "wechat2md.py"
command: "python3 wechat2md.py \"https://mp.weixin.qq.com/s/文章ID\" --download-images"
---

# 微信文章转 Markdown

> 分类：`WechatArticle` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](wechat2md.py)

从项目根目录进入本工具：

```bash
cd "WechatArticle/wechat2md"
```

将微信公众号文章转换为 Markdown，支持下载正文图片。

## 环境与安装

Python 3。建议在虚拟环境中安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install requests beautifulsoup4 html2text
```

## 配置

无需密钥；需要联网获取可访问的微信文章。文章失效、登录限制或反爬可能导致获取失败。

## 运行示例

```bash
python3 wechat2md.py "https://mp.weixin.qq.com/s/文章ID" --download-images
```

## 参数

| 参数 | 说明 |
|---|---|
| `url` | 微信文章 URL，必填 |
| `-o, --output` | 输出文件，默认按标题命名 |
| `--download-images` | 下载图片，默认保留远程链接 |
| `--image-dir` | 图片目录，默认输出文件同名的 `_images` 文件夹 |

## 输入与输出

Markdown 文件；启用图片下载后另有图片目录。相对输出路径以运行命令时的工作目录为基准。

## 注意事项

运行前核对输入路径和目标位置；相对输入路径以当前工作目录为基准。
