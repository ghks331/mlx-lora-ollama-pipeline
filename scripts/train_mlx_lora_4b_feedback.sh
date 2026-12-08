#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

./.venv/bin/python scripts/prepare_data.py \
  --source-dir data/source_feedback \
  --output-dir data/mlx_feedback

./.venv/bin/mlx_lm.lora \
  --config configs/mlx_lora_4b_feedback.yaml
