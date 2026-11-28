---
id: "feishu-download"
name: "飞书文档批量下载"
description: "读取 .url 快捷方式，批量导出飞书文档及附件并保留目录结构。"
tags: ["飞书", "下载", "文档导出"]
entry: "feishu_download.py"
command: "python3 feishu_download.py --help"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](feishu_download.py)

# 飞书文档批量下载工具

从飞书导出的 `.url` 快捷方式文件，批量下载为本地文档格式，支持断点续传、目录结构复刻。

---

## 支持的文档类型

| 飞书类型 | URL 特征 | 导出格式 |
|---|---|---|
| 新版文档 | `/docx/` | `.docx` + `.md` |
| 旧版文档 | `/docs/` | `.docx` + `.md` |
| 知识库页面 | `/wiki/` | `.docx` + `.md` |
| 电子表格 | `/sheets/` | `.xlsx` |
| 多维表格 | `/base/` | `.xlsx` |
| 幻灯片 | `/slides/` | `.pptx` |
| 普通附件 | `/file/` | 原格式直接下载 |
| 思维导图 | `/mindnotes/` | ❌ 不支持（前端渲染，需手动导出） |

---

## 安装依赖

```bash
pip3 install requests
```

---

## 获取 Cookie

每次使用前需要从浏览器获取最新的 Cookie（有效期约数小时）。

1. 浏览器打开任意飞书文档，确保已登录
2. 按 `F12` 打开开发者工具 → 切换到 **Network** 标签
3. 在文档页面点右上角 **`···`** → **导出为** → **Word**
4. Network 里找到 `export/create` 请求 → 右键 → **Copy → Copy as cURL**
5. 从复制内容里找到 `-b '...'` 部分，将引号内的完整内容设置到环境变量：

```bash
export FEISHU_COOKIE='passport_web_did=xxx; session=xxx; _csrf_token=xxx; ...'
```

> **注意**：
> - Cookie 有效期较短，失效后重新按上述步骤获取
> - 必须从**飞书文档页面**（`xxx.feishu.cn`）触发导出后抓取，不能从飞书主页抓取
> - 复制的是 `-b '...'` 里的内容，不含 `-b` 和引号本身

---

## 使用方法

### 下载单个文件

```bash
python3 feishu_download.py 文档名称.url
```

### 批量下载整个目录

```bash
python3 feishu_download.py ~/Downloads/飞书文档/
```

### 指定输出目录

```bash
python3 feishu_download.py ~/Downloads/飞书文档/ ~/Documents/output/
```

输出目录默认为当前目录下的 `./feishu_output/`。

---

## 目录结构

输出目录会完整复刻输入目录的层级结构。例如：

```
输入：
  飞书文档/
    项目A/
      需求文档.url
      数据统计.url
    项目B/
      会议记录.url

输出：
  feishu_output/
    项目A/
      需求文档.docx
      需求文档.md
      数据统计.xlsx
    项目B/
      会议记录.docx
      会议记录.md
```

---

## 断点续传

脚本在下载每个文件前会检查输出目录中是否已存在对应文件（大小 > 100 bytes）：

- **已存在**：跳过，不重复下载
- **部分存在**：只下载缺少的格式（如 `.docx` 已有，只补下载 `.md`）

中途中断后直接重新运行即可。

---

## 运行结果说明

脚本运行完成后会输出三项统计：

```
完成：成功 10  失败 2  跳过 3
```

| 状态 | 说明 |
|---|---|
| **成功** | 文件正常下载完成 |
| **失败** | 导出或下载请求出错（Cookie 失效、无权限等） |
| **跳过** | 已下载过 / 思维导图不支持 / 未知文档类型 / 文件解析失败 |

---

## 常见问题

**Q: 报错 `csrf token error` 或 `403`**
Cookie 已过期，重新按上述步骤获取。

**Q: 创建失败 `code=2 msg=Parameter Error`**
文档类型识别有误，或该文档不支持导出。

**Q: 创建失败 `code=1004 msg=invalid param`**
导出格式参数不正确，请提 Issue 并附上文档 URL 类型。

**Q: 下载文件大小异常（< 100 bytes）**
Cookie 无效或无文档访问权限。

**Q: 轮询超时未获取到 file_token**
飞书服务端导出较慢，重新运行即可（已下载的会跳过，只重试失败的）。

**Q: 思维导图无法下载**
飞书思维导图的导出在浏览器本地完成（前端渲染），不经过服务端，脚本无法介入，需在浏览器中手动导出。

## 从项目根目录运行

```bash
cd "Feishu/feishu_download"
python3 feishu_download.py --help
```

