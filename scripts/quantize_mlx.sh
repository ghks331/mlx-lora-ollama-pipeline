#!/usr/bin/env bash
# Quantize a locally cached MLX bf16 model into several bit widths.
#
# The default source is the same bf16 checkpoint used by the existing 4B LoRA
# experiments, so every quantized variant shares the exact base weights.
#
# Environment overrides:
#   SOURCE_MODEL  HF repo id or local path   (default: mlx-community/Qwen3-4B-bf16)
#   VARIANTS      space-separated bit widths or mlx-lm mixed recipes
#                 e.g. "2 3 4" or "3 mixed_2_6"     (default: "2 3 4")
#   GROUP_SIZE    affine quantization group size  (default: 64, as mlx-community)
#   OUTPUT_ROOT   directory for converted models  (default: artifacts/mlx_quant)
#   NAME_PREFIX   output directory prefix         (default: qwen3_4b)
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

source_model="${SOURCE_MODEL:-mlx-community/Qwen3-4B-bf16}"
variants="${VARIANTS:-2 3 4}"
group_size="${GROUP_SIZE:-64}"
output_root="${OUTPUT_ROOT:-artifacts/mlx_quant}"
name_prefix="${NAME_PREFIX:-qwen3_4b}"

# Use only already-downloaded weights; fail instead of silently downloading.
export HF_HUB_OFFLINE=1

mkdir -p "$output_root"

# Convert from the cached snapshot directory directly; offline repo-id lookup
# rejects caches that lack optional files such as README.md.
source_dir="$(uv run python scripts/compare_quantization.py \
  --print-model-dir "$source_model")"
echo "원본: ${source_model} (${source_dir})"

for variant in $variants; do
  if [[ "$variant" == mixed_* ]]; then
    output_path="${output_root}/${name_prefix}_${variant}"
    quant_args=(--quant-predicate "$variant")
  elif [[ "$variant" =~ ^[0-9]+$ ]]; then
    output_path="${output_root}/${name_prefix}_${variant}bit"
    quant_args=(--q-bits "$variant")
  else
    echo "알 수 없는 VARIANT: ${variant} (숫자 또는 mixed_* 레시피만 가능)" >&2
    exit 1
  fi

  # mlx_lm.convert refuses to overwrite an existing directory.
  if [[ -f "${output_path}/config.json" ]]; then
    echo "건너뜀: ${output_path} 이미 존재"
    continue
  fi

  echo "양자화: ${source_model} -> ${output_path} (${variant}, group ${group_size})"
  uv run mlx_lm.convert \
    --hf-path "$source_dir" \
    --mlx-path "$output_path" \
    -q \
    --q-group-size "$group_size" \
    "${quant_args[@]}"

  du -sh "$output_path"
done
