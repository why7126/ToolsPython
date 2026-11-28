---
id: "wechat-archiver"
name: "微信文章归档"
description: "按文章标题建目录，同时保存元数据、Markdown 与 HTML。"
tags: ["微信", "归档", "元数据", "Markdown", "HTML"]
entry: "wechat_archiver.py"
command: "python3 wechat_archiver.py \"https://mp.weixin.qq.com/s/文章ID\" --output-dir ./archive"
---

# 微信文章归档

> 分类：`WechatArticle` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](wechat_archiver.py)

从项目根目录进入本工具：

```bash
cd "WechatArticle/wechat_archiver"
```

按文章标题建目录，同时保存元数据、Markdown 与 HTML。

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
python3 wechat_archiver.py "https://mp.weixin.qq.com/s/文章ID" --output-dir ./archive
```

## 参数

| 参数 | 说明 |
|---|---|
| `url` | 微信文章 URL，必填 |
| `--output-dir` | 归档根目录，默认当前目录 |
| `--download-images-for-md` | 下载 Markdown 引用图片 |
| `--no-inline-images-for-html` | HTML 使用远程图片链接 |

## 输入与输出

文章标题目录中包含 `article_meta.md`、`article.md`、`article.html`，可选 `images/`。目标文章目录已存在时跳过，不覆盖。

## 注意事项

运行前核对输入路径和目标位置；相对输入路径以当前工作目录为基准。
