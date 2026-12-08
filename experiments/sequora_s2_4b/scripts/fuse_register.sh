#!/bin/bash
# Fuse base / LoRA / QLoRA through the same mlx_lm.fuse path and register all three in Ollama
# with the same Modelfile and the same quantization. Fused bf16 folders are temporary.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."   # project root
E=experiments/sequora_s2_4b
T=${TMPDIR:-/tmp}/sequora_s2_4b_fused
QUANT=${QUANT:-int8}
export HF_HUB_OFFLINE=1
# Same model as configs/lora.yaml, resolved from the local HF cache (offline).
BASE_MODEL=${BASE_MODEL:-mlx-community/Qwen3-4B-bf16}
mkdir -p $T $E/adapters/zero
# Base: the LoRA adapter with every lora_b = 0 (adds exactly nothing), fused like the LoRA.
cp $E/adapters/lora/adapter_config.json $E/adapters/zero/
uv run --frozen python $E/scripts/zero_adapter.py $E/adapters/lora/adapters.safetensors $E/adapters/zero/adapters.safetensors
fuse_register() {  # name, base model, adapter dir, extra fuse flags
  local name=$1 model=$2 adapter=$3; shift 3
  echo "=== $(date +%H:%M:%S) fuse $name"
  rm -rf $T/$name
  uv run --frozen mlx_lm.fuse --model "$model" --adapter-path "$adapter" --save-path $T/$name "$@" 2>&1 | tail -1
  printf 'FROM ./%s\n\nPARAMETER temperature 0\nPARAMETER num_ctx 8192\n' "$name" > $T/Modelfile.$name
  (cd $T && ollama create sequora-q4b-$name:latest --file Modelfile.$name --quantize $QUANT 2>&1 | tail -1)
  shasum -a 256 $T/$name/model*.safetensors | head -3
  rm -rf $T/$name
}
fuse_register base "$BASE_MODEL" $E/adapters/zero
fuse_register lora "$BASE_MODEL" $E/adapters/lora
fuse_register qlora artifacts/mlx_quant/qwen3_4b_4bit $E/adapters/qlora --dequantize
for n in base lora qlora; do
  curl -s localhost:11434/api/show -d "{\"model\":\"sequora-q4b-$n:latest\"}" | python3 -c "
import json,sys,hashlib; d=json.load(sys.stdin); t=d['details']
print('sequora-q4b-$n', t.get('parameter_size'), t.get('quantization_level'), t.get('format'),
      'template', hashlib.sha1(d.get('template','').encode()).hexdigest()[:10], d.get('parameters','').split())"
done
