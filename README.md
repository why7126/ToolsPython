# ToolsPython

本地脚本与工具集合。所有业务分类目录及嵌套工具均纳入索引。

- [HTML 工具导航](tools.html)：按关键词、分类和标签查找，支持离线使用。
- [Markdown 工具索引](TOOLS.md)：工具用途、运行入口、README 和相关资料。

每个工具有独立目录及带元数据的 README；分类由一级目录自动识别。共享模块、数据、缓存和内附源码保留在所属工具或分组内。

## 新增工具的最小示例

以 `Text/hello/` 为例。在该目录创建 `hello.py`，写入 `print("Hello")`，再在同一目录创建 `README.md`，复制以下内容。

```markdown
---
id: "hello"
name: "Hello 示例"
description: "在终端打印 Hello。"
tags: ["文本", "示例"]
entry: "hello.py"
command: "python3 hello.py"
---

# Hello 示例

在本目录运行 `python3 hello.py`，终端会输出 `Hello`。
```

六个字段均为必填项。换成自己的工具时，给 `id` 取一个项目内唯一的名称，只用小写英文字母、数字和连字符。字符串使用双引号，`tags` 至少填写一个标签。`entry` 填写相对于工具 README 的脚本路径，`command` 填写在工具目录中执行的命令。生成器会把一级目录 `Text` 自动识别为分类。

## 同步根目录索引

新增工具或修改 README 元数据后，在项目根目录运行以下命令。

```bash
python3 build_tools_index.py          # 同时更新 tools.html 和 TOOLS.md
python3 build_tools_index.py --check  # 校验两份索引是否与当前元数据一致
```

如需运行生成器的测试，可再执行：

```bash
python3 -B -m unittest discover -s tests
```

索引生成器只读取 README 元数据，不执行工具脚本或读取 `.env`。具体配置、依赖、输入输出和副作用请查看各工具 README。
