#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$script_dir/.."

model="${1:-qwen3.5:9b}"
if (( $# > 0 )); then
  shift
fi
output_name="${model//\//_}"
output_name="${output_name//:/_}"

exec uv run --extra eval python scripts/evaluate_ollama_unified.py \
  --cases data/eval/cases_dev.jsonl \
  --model "$model" \
  --output "outputs/ollama/${output_name}_dev.jsonl" \
  "$@"

