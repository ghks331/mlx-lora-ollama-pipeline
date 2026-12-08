#!/usr/bin/env bash
# Same-footprint comparison where every adapter is trained on its own base:
#   Qwen3-0.6B bf16 + LoRA            (~1.2GB)
#   Qwen3-4B 3bit + QLoRA             (~1.8GB)
#   Qwen3-4B 4bit + QLoRA             (~2.3GB)
#   Qwen3-4B bf16 + LoRA  (reference, ~8GB)
#
# Environment overrides:
#   LIMIT=3            evaluate only the first N cases (smoke test)
#   SKIP_REFERENCE=1   skip the 8GB Qwen3-4B bf16 reference run
#   OUTPUT_DIR=...     result directory (default: outputs/mlx/quant_compare_qlora)
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

export HF_HUB_OFFLINE=1

quant_root="artifacts/mlx_quant"
adapter_4b="adapters/mlx_qwen3_4b"
adapter_06b="adapters/mlx_qwen3_0.6b"
output_dir="${OUTPUT_DIR:-outputs/mlx/quant_compare_qlora}"

if [[ ! -f "${adapter_06b}/adapters.safetensors" ]]; then
  bash scripts/train_mlx_lora_0.6b.sh
fi
missing_bits=""
for bits in 3 4; do
  if [[ ! -f "adapters/mlx_qwen3_4b_${bits}bit_qlora/adapters.safetensors" ]]; then
    missing_bits="${missing_bits} ${bits}"
  fi
done
if [[ -n "$missing_bits" ]]; then
  BITS="${missing_bits# }" bash scripts/train_mlx_qlora_4b.sh
fi

model_args=(
  --model "qwen3_0.6b_bf16_lora=Qwen/Qwen3-0.6B"
  --adapter "qwen3_0.6b_bf16_lora=${adapter_06b}"
  --model "qwen3_4b_3bit_qlora=${quant_root}/qwen3_4b_3bit"
  --adapter "qwen3_4b_3bit_qlora=adapters/mlx_qwen3_4b_3bit_qlora"
  --model "qwen3_4b_4bit_qlora=${quant_root}/qwen3_4b_4bit"
  --adapter "qwen3_4b_4bit_qlora=adapters/mlx_qwen3_4b_4bit_qlora"
)
if [[ "${SKIP_REFERENCE:-0}" != "1" ]]; then
  if [[ ! -f "${adapter_4b}/adapters.safetensors" ]]; then
    echo "${adapter_4b}가 없습니다. 먼저 scripts/train_mlx_lora_4b.sh을 실행하세요." >&2
    exit 1
  fi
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
