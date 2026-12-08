#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$script_dir/.."

# This is a rough pre-training reference. The exact quantizer can differ from the
# MLX training checkpoint, so use it to observe behavior, not as a scientific ablation.
ollama pull qwen3:0.6b
exec bash "$script_dir/evaluate_ollama.sh" qwen3:0.6b "$@"

