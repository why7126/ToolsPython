#!/bin/sh
# tool2notion 技能入口
# 用法：sh run.sh "<工具名 | GitHub地址 | 网文链接 | 本地文件路径>" [更多参数...]
#
# 项目位置与解释器都可用环境变量覆盖，方便移动项目后不改脚本：
#   TOOL2NOTION_HOME   项目根目录
#   TOOL2NOTION_PYTHON python 解释器
set -e

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR="${TOOL2NOTION_HOME:-$(CDPATH= cd -- "$SCRIPT_DIR/../../.." && pwd)}"
if [ -n "${TOOL2NOTION_PYTHON:-}" ]; then
  PYTHON_BIN="$TOOL2NOTION_PYTHON"
elif [ -x "$PROJECT_DIR/.venv/bin/python" ]; then
  PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
else
  PYTHON_BIN="$(command -v python3 || true)"
fi

if [ ! -f "$PROJECT_DIR/main.py" ]; then
  echo "❌ 找不到项目：$PROJECT_DIR/main.py" >&2
  echo "   请设置 TOOL2NOTION_HOME 指向 tool2notion 项目根目录。" >&2
  exit 2
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "❌ 找不到 python 解释器：$PYTHON_BIN" >&2
  echo "   请设置 TOOL2NOTION_PYTHON 指向可用的 python3。" >&2
  exit 2
fi

cd "$PROJECT_DIR"
exec "$PYTHON_BIN" main.py "$@"
