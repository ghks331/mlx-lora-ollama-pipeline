#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

uv run python scripts/prepare_data.py
uv run mlx_lm.lora --config configs/qlora.yaml

