---
id: "alltuu-downloader"
name: "喔图相册下载"
description: "从喔图相册批量下载图片，支持滚动加载、并发和断点续传。"
tags: ["下载", "相册", "图片"]
entry: "alltuu_downloader.py"
command: "python3 alltuu_downloader.py --help"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](alltuu_downloader.py)

# 喔图相册原图下载器

批量下载喔图（alltuu.com）相册中的全部照片，优先获取原图。

## 功能特点

- 自动下滑加载相册，收集全部图片
- 自动去掉缩略图 / 水印 / 样式参数，还原原图地址；原图不可访问时回退到页面地址
- 多线程下载，支持断点续传（已下载的文件自动跳过）
- 自动过滤头像、图标、缩略图等非照片内容
- 默认按相册 ID 自动创建下载目录

## 环境要求

- Python 3.8+
- 依赖：`requests`、`playwright`

```bash
pip install requests playwright
playwright install chromium
python -m playwright install chromium
```

## 使用方法

```bash
python alltuu_downloader.py <URL> [下载目录] [选项]
```

### 参数

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `URL` | 是 | 相册链接 |
| `下载目录` | 否 | 默认在当前目录创建 `album-<相册ID>`；链接中取不到 ID 时使用当前时间 `YYYYMMDDHH` |

### 可选项

| 选项 | 默认值 | 说明 |
| --- | --- | --- |
| `--show` | 关闭 | 显示浏览器窗口（调试用） |
| `--pause` | 1.5 | 每次滚动后的等待秒数，网络慢时可调大 |
| `--idle` | 6 | 连续多少轮无新增图片即认为加载完毕 |
| `--workers` | 6 | 并发下载线程数 |
| `--min-size` | 30720 | 小于该字节数的图片视为缩略图/图标并丢弃 |
| `--dump` | 关闭 | 保存接口响应 JSON 到下载目录（`_api_dump.json`），用于排查 |

### 示例

```bash
# 使用默认目录 album-<ALBUM_ID>
python alltuu_downloader.py "https://m.alltuu.com/album/<ALBUM_ID>?%2Fsource=app&menu=live"

# 指定下载目录
python alltuu_downloader.py "https://m.alltuu.com/album/<ALBUM_ID>" ./my_photos

# 网络较慢、照片很多时
python alltuu_downloader.py "<URL>" --pause 3 --idle 10

# 调试：显示浏览器并保存接口数据
python alltuu_downloader.py "<URL>" --show --dump
```

## 输出

```
album-<ALBUM_ID>/
├── 0001_xxxx.jpg
├── 0002_xxxx.jpg
├── ...
└── _failed_urls.txt      # 仅在有下载失败时生成，重新运行即可续传
```

文件名格式为 `序号_原文件名`，序号按图片在相册中出现的顺序编排。

## 工作原理

1. 使用 Playwright 以手机模式打开相册页，自动下滑触发懒加载。
2. 同时监听接口返回的 JSON 并扫描页面 DOM，收集所有图片地址。
3. 去掉地址上的 `?x-oss-process=...`、`!style` 等参数得到原图地址并下载，失败则回退到原始地址。

## 常见问题

**没有发现任何图片**
相册可能需要密码或登录，或链接已失效。可加 `--show` 观察浏览器中页面是否正常打开。

**图片数量不全**
页面加载较慢导致提前结束。增大 `--pause` 和 `--idle` 后重试，已下载的图片会自动跳过。

**下载的图片偏小，不是原图**
可能是摄影师未开放原图下载，服务器只提供高清图。也可能是原图地址规则变化，使用 `--show --dump` 重跑，根据 `_api_dump.json` 中的图片地址样例调整 `to_original()` 函数。

**有正常照片被丢弃**
照片小于 `--min-size` 时会被当作缩略图丢弃，可调小该值，例如 `--min-size 10240`。

**部分图片下载失败**
直接重新运行同一条命令即可，已完成的文件会自动跳过。

## 注意事项

- 本工具仅用于下载你本来就有权访问的相册，不会绕过喔图的密码、登录或付费限制。
- 相册中的照片受版权保护，仅限个人保存，未经授权不得商用。
- 请合理设置并发数，避免对服务器造成压力。
- 喔图页面或接口变化可能导致脚本失效，届时需要相应调整。
## 从项目根目录运行

```bash
cd "Download/Alltuu"
python3 alltuu_downloader.py --help
```

