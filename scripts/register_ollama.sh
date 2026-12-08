#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"

if [[ ! -f merged_model/config.json ]]; then
  echo "merged_model/config.json이 없습니다. 먼저 scripts/fuse.sh을 실행하세요." >&2
  exit 1
fi

ollama create sequora-intent-practice:latest \
  --file Modelfile \
  --quantize int4

ollama show sequora-intent-practice:latest

