#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

if [[ ! -f adapters/adapters.safetensors ]]; then
  echo "adapters/adapters.safetensors가 없습니다. 먼저 scripts/train.sh을 실행하세요." >&2
  exit 1
fi

uv run mlx_lm.fuse \
  --model mlx-community/Qwen3-0.6B-4bit \
  --adapter-path adapters \
  --save-path merged_model \
  --dequantize

