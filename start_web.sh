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

# 自动清理同端口残留的旧版 web/server.py 进程，避免浏览器一直访问到旧代码导致 404
if command -v lsof >/dev/null 2>&1; then
  OLD_PIDS="$(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "$OLD_PIDS" ]]; then
    for pid in $OLD_PIDS; do
      CMD="$(ps -p "$pid" -o command= 2>/dev/null || true)"
      if [[ "$CMD" == *"web/server.py"* ]] || [[ "$CMD" == *"server.py"* ]]; then
        echo "检测到端口 ${PORT} 正在运行旧版服务（PID ${pid}），正在自动重启…"
        kill "$pid" 2>/dev/null || true
        sleep 0.6
      else
        echo "错误：端口 ${PORT} 已被其他程序占用（PID ${pid}：${CMD}）。请换一个端口启动，例如：./start_web.sh 8765"
        exit 1
      fi
    done
  fi
fi

echo "正在启动 VibeMotion Studio..."
echo "访问地址：http://127.0.0.1:${PORT}"
exec "$PYTHON" web/server.py --host 127.0.0.1 --port "$PORT"
