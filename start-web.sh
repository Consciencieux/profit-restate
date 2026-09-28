#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv，请先安装 uv：https://docs.astral.sh/uv/" >&2
  exit 1
fi

echo "正在同步网页依赖……"
uv sync --python 3.12 --extra web --extra dev

echo "正在启动 Gradio 网页……"
uv run profit-restate-web
