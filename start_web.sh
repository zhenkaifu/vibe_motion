#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PORT="${1:-8765}"
PYTHON="$ROOT/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "没有找到 $PYTHON，请先按 README.md 创建 .venv 并安装依赖。"
  exit 1
fi

echo "正在启动 Anything2Explainer 音乐模版工作室..."
echo "访问地址：http://127.0.0.1:${PORT}"
exec "$PYTHON" web/server.py --host 127.0.0.1 --port "$PORT"
