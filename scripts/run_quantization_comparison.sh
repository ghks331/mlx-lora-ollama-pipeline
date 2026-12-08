#!/usr/bin/env bash
# Same-footprint comparison using only locally cached models:
#   Qwen3-0.6B bf16 (~1.2GB)  vs  Qwen3-4B 2bit (~1.3GB) / 3bit (~1.8GB) / 4bit
#   plus Qwen3-4B bf16 (~8GB) as the unquantized reference for the 4B family.
#
# Environment overrides:
#   LIMIT=3            evaluate only the first N cases (smoke test)
#   SKIP_REFERENCE=1   skip the 8GB Qwen3-4B bf16 reference run
#   OUTPUT_DIR=...     result directory (default: outputs/mlx/quant_compare)
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

export HF_HUB_OFFLINE=1

quant_root="artifacts/mlx_quant"
output_dir="${OUTPUT_DIR:-outputs/mlx/quant_compare}"

VARIANTS="2 3 4" OUTPUT_ROOT="$quant_root" bash scripts/quantize_mlx.sh

# Ordered smallest footprint first.
model_args=(
  --model "qwen3_0.6b_bf16=Qwen/Qwen3-0.6B"
  --model "qwen3_4b_2bit=${quant_root}/qwen3_4b_2bit"
  --model "qwen3_4b_3bit=${quant_root}/qwen3_4b_3bit"
  --model "qwen3_4b_4bit=${quant_root}/qwen3_4b_4bit"
)
if [[ "${SKIP_REFERENCE:-0}" != "1" ]]; then
  model_args+=(--model "qwen3_4b_bf16=mlx-community/Qwen3-4B-bf16")
fi

limit_args=()
if [[ -n "${LIMIT:-}" ]]; then
  limit_args=(--limit "$LIMIT")
fi

uv run python scripts/compare_quantization.py \
  "${model_args[@]}" \
  --test-data data/mlx_v3_compact/test.jsonl \
  --output-dir "$output_dir" \
  --max-tokens 256 \
  ${limit_args[@]+"${limit_args[@]}"}
