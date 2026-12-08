#!/usr/bin/env bash
# Same-footprint comparison with LoRA applied:
#   Qwen3-0.6B bf16 + its own LoRA (~1.2GB)
#   vs Qwen3-4B 3bit / 4bit + the 4B bf16 LoRA (~1.8 / ~2.3GB)
#   plus Qwen3-4B bf16 + LoRA (~8GB) as the unquantized reference.
#
# The 4B adapter (adapters/mlx_qwen3_4b) was trained on bf16 weights and is
# applied unchanged to the quantized bases ("fine-tune, then quantize").
# 2bit is omitted because the base model already produced no JSON at all.
#
# Environment overrides:
#   LIMIT=3            evaluate only the first N cases (smoke test)
#   SKIP_REFERENCE=1   skip the 8GB Qwen3-4B bf16 reference run
#   OUTPUT_DIR=...     result directory (default: outputs/mlx/quant_compare_lora)
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

export HF_HUB_OFFLINE=1

quant_root="artifacts/mlx_quant"
adapter_4b="adapters/mlx_qwen3_4b"
adapter_06b="adapters/mlx_qwen3_0.6b"
output_dir="${OUTPUT_DIR:-outputs/mlx/quant_compare_lora}"

if [[ ! -f "${adapter_4b}/adapters.safetensors" ]]; then
  echo "${adapter_4b}가 없습니다. 먼저 scripts/train_mlx_lora_4b.sh을 실행하세요." >&2
  exit 1
fi
if [[ ! -f "${adapter_06b}/adapters.safetensors" ]]; then
  bash scripts/train_mlx_lora_0.6b.sh
fi

VARIANTS="3 4" OUTPUT_ROOT="$quant_root" bash scripts/quantize_mlx.sh

model_args=(
  --model "qwen3_0.6b_bf16_lora=Qwen/Qwen3-0.6B"
  --adapter "qwen3_0.6b_bf16_lora=${adapter_06b}"
  --model "qwen3_4b_3bit_lora=${quant_root}/qwen3_4b_3bit"
  --adapter "qwen3_4b_3bit_lora=${adapter_4b}"
  --model "qwen3_4b_4bit_lora=${quant_root}/qwen3_4b_4bit"
  --adapter "qwen3_4b_4bit_lora=${adapter_4b}"
)
if [[ "${SKIP_REFERENCE:-0}" != "1" ]]; then
  model_args+=(
    --model "qwen3_4b_bf16_lora=mlx-community/Qwen3-4B-bf16"
    --adapter "qwen3_4b_bf16_lora=${adapter_4b}"
  )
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
