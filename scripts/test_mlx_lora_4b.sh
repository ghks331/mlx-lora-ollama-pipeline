#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

adapter_path="adapters/mlx_qwen3_4b"
if [[ ! -f "$adapter_path/adapters.safetensors" ]]; then
  echo "${adapter_path}/adapters.safetensors가 없습니다. 먼저 scripts/train_mlx_lora_4b.sh을 실행하세요." >&2
  exit 1
fi

uv run python scripts/evaluate_mlx_graph.py \
  --model mlx-community/Qwen3-4B-bf16 \
  --adapter-path "$adapter_path" \
  --test-data data/mlx_v3_compact/test.jsonl \
  --output-dir outputs/mlx/qwen3_4b_v3_graph \
  --max-tokens 256 \
  --max-retries 2
