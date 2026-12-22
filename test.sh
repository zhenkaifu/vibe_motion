#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PROMPT="${1:-}"
DURATION="${2:-60}"
SCENES="${3:-6}"
PYTHON="$ROOT/.venv/bin/python"

if [[ -z "$PROMPT" ]]; then
  echo '用法：./test.sh "你的科普主题" [目标秒数] [场景数]'
  echo '示例：./test.sh "用通俗语言解释 Transformer 是如何理解一句话的" 60 6'
  exit 1
fi

if [[ ! -x "$PYTHON" ]]; then
  echo "没有找到 $PYTHON"
  echo '请先按照 README.md 创建 .venv 并安装依赖。'
  exit 1
fi

OUTPUT="$ROOT/remotion/out/ai-video-$(date +%Y%m%d-%H%M%S).mp4"

echo "主题：$PROMPT"
echo "目标时长：约 ${DURATION} 秒（实际由配音决定）"
echo "场景数：${SCENES}"
echo "输出位置：$OUTPUT"
echo

"$PYTHON" pipeline/generate.py \
  "$PROMPT" \
  --director \
  --duration "$DURATION" \
  --scenes "$SCENES" \
  --output "$OUTPUT" \
  --concurrency 4

echo
echo '生成完成！'
echo "成片保存在：$OUTPUT"
echo "打开成片：open \"$OUTPUT\""
