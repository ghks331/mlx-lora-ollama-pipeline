#!/usr/bin/env bash
# Train QLoRA adapters directly on the locally quantized Qwen3-4B bases.
#
# Environment overrides:
#   BITS   space-separated bit widths to train (default: "3 4")
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

export HF_HUB_OFFLINE=1
bits_list="${BITS:-3 4}"

VARIANTS="$bits_list" bash scripts/quantize_mlx.sh

uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact

for bits in $bits_list; do
  config="configs/mlx_qlora_4b_${bits}bit.yaml"
  if [[ ! -f "$config" ]]; then
    echo "${config}가 없습니다." >&2
    exit 1
  fi
  echo "QLoRA 학습: ${config}"
  uv run mlx_lm.lora --config "$config"
done
