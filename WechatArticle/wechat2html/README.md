---
id: "wechat2html"
name: "微信文章转 HTML"
description: "生成图片内嵌的单文件 HTML，便于离线阅读和分享。"
tags: ["微信", "HTML", "离线阅读"]
entry: "wechat2html.py"
command: "python3 wechat2html.py \"https://mp.weixin.qq.com/s/文章ID\" -o article.html"
---

# 微信文章转 HTML

> 分类：`WechatArticle` · [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](wechat2html.py)

从项目根目录进入本工具：

```bash
cd "WechatArticle/wechat2html"
```

生成图片内嵌的单文件 HTML，便于离线阅读和分享。

## 环境与安装

Python 3。建议在虚拟环境中安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install requests beautifulsoup4
```

## 配置

无需密钥；需要联网获取可访问的微信文章。文章失效、登录限制或反爬可能导致获取失败。

## 运行示例

```bash
python3 wechat2html.py "https://mp.weixin.qq.com/s/文章ID" -o article.html
```

## 参数

| 参数 | 说明 |
|---|---|
| `url` | 微信文章 URL，必填 |
| `-o, --output` | 输出文件，默认按标题命名 |
| `--no-inline-images` | 保留远程图片链接；默认内嵌图片 |

## 输入与输出

单个 HTML 文件。关闭图片内嵌后，阅读图片仍需联网。相对输出路径以当前工作目录为基准。

## 注意事项

运行前核对输入路径和目标位置；相对输入路径以当前工作目录为基准。
