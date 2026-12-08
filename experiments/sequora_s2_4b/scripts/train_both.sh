#!/bin/bash
# LoRA (bf16 base) then QLoRA (4bit base): same data and hyperparameters (configs/*.yaml).
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."   # project root
E=experiments/sequora_s2_4b
export HF_HUB_OFFLINE=1
for kind in lora qlora; do
  echo "=== $(date +%H:%M:%S) train $kind"
  /usr/bin/time -l uv run --frozen mlx_lm.lora --config $E/configs/$kind.yaml > $E/train_$kind.log 2>&1
  echo "exit $? at $(date +%H:%M:%S)"
  grep -E "Val loss|Iter 500" $E/train_$kind.log | tail -3
  grep "maximum resident" $E/train_$kind.log
done
