#!/usr/bin/env bash
# Train the 0.6B bf16 LoRA with the same data and hyperparameters as the 4B run.
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

export HF_HUB_OFFLINE=1

uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact

# Pass the cached snapshot directory: offline repo-id lookup rejects caches
# that lack optional files such as README.md.
model_dir="$(uv run python scripts/compare_quantization.py \
  --print-model-dir Qwen/Qwen3-0.6B)"

uv run mlx_lm.lora \
  --config configs/mlx_lora_0.6b.yaml \
  --model "$model_dir"
