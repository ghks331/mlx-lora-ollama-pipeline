#!/bin/bash
# Waits for training, then fuses/registers the three models and measures each on the hold-out
# set without and with RAG (same settings as the other hold-out runs).
# SEQUORA_HOLDOUT_DIR: the hold-out run folder in a SEQUORA checkout (contains run_parallel.sh),
# e.g. <SEQUORA>/apps/sequora_agent/evals/results/holdout-20261120
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOLDOUT="${SEQUORA_HOLDOUT_DIR:?set SEQUORA_HOLDOUT_DIR to the hold-out run folder}"

if [ ! -f "$E/adapters/lora/adapters.safetensors" ] || [ ! -f "$E/adapters/qlora/adapters.safetensors" ]; then
  echo "training did not produce both adapters; stopping"; exit 1
fi
"$E/scripts/fuse_register.sh" > "$E/fuse_register.log" 2>&1 || { echo "fuse/register failed"; tail -20 "$E/fuse_register.log"; exit 1; }
cat "$E/fuse_register.log"
for n in base lora qlora; do
  "$HOLDOUT/run_parallel.sh" ollama-sequora-q4b-$n baseline rag -- LLM_PROVIDER=ollama LLM_MODEL=sequora-q4b-$n:latest \
    LLM_BASE_URL=http://localhost:11434 LLM_TEMPERATURE=0 > "$HOLDOUT/run-q4b-$n.log" 2>&1 &
done
wait
echo "=== $(date +%H:%M:%S) all done"
