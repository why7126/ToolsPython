Cursor 没有内置的"一键批量导出全部聊天记录"按钮，需要手动操作。

Cursor 没有内置的"一键批量导出全部聊天记录"按钮，但有几种可行的方法，按推荐顺序排列：

## 方法一：用现成工具 `cursor-export`（最简单，推荐）

这是一个 npm 包，专门用来批量导出 Cursor 所有工作区的聊天记录，支持 Markdown / HTML / JSON 三种格式：

```bash
npx cursor-export --workspacePath="<你的workspaceStorage路径>"
```

各平台的 `workspaceStorage` 路径：
- **Mac**：`~/Library/Application Support/Cursor/User/workspaceStorage`
- **Windows**：`%APPDATA%\Cursor\User\workspaceStorage`
- **Linux**：`~/.config/Cursor/User/workspaceStorage`

导出结果会放在当前目录的 `cursor-export-output` 文件夹下，HTML 文件自带样式可以直接打开查看。导出的聊天记录历史会在 cursor-export-output 文件夹下面，其中 HTML 文件是带样式的，可以直接查看

## 方法二：Python 工具 `cursor-chat-export`

如果你想要更细粒度的控制（比如按 tab 导出、按文本过滤），可以用这个 GitHub 项目：

```bash
./chat.py discover                          # 列出所有工作区的聊天
./chat.py export --output-dir "/path/to/output"   # 导出最近工作区所有聊天为 Markdown
```

它的原理是直接读取 Cursor 用 SQLite 存储聊天数据的 `state.vscdb` 文件。Cursor 的聊天历史存储在 sqlite3 数据库的 state.vscdb 文件中，一个文件对应一个工作区，所有聊天以"tabs"的形式保存其中

## 方法三：Cursor 自带的单个对话导出

如果只是想导出当前正在看的某一个对话，Cursor 官方支持直接导出为 Markdown 格式（不是批量，是单条）。可以在对话界面找到导出选项。

## 方法四：手动 SQL 查询（适合懂技术、想自己处理数据的人）

进入 `workspaceStorage` 目录后，每个 md5 命名的文件夹里有一个 `state.vscdb`，可以用 SQLite 工具查询：

```sql
SELECT rowid, [key], value FROM ItemTable 
WHERE [key] IN ('aiService.prompts', 'workbench.panel.aichat.view.aichat.chatdata')
```

拿到的是 JSON，需要自己写脚本解析。

---

**建议**：如果你不想折腾命令行细节，直接用方法一（`cursor-export`）最快;如果用 VS Code 插件市场习惯，也可以搜索 "CursorChat Downloader" 或 "SpecStory" 插件,它们提供图形界面操作。

你是 Mac 还是 Windows?我可以帮你写一条更具体可以直接复制运行的命令。