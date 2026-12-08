#!/usr/bin/env python3
"""Compare MLX models of similar memory size on the same IntentSpec test set.

Each model is loaded, evaluated, and released in turn. Besides the accuracy
metrics produced by ``evaluate_mlx``, every run records on-disk weight size,
in-memory weight size, load time, and Metal peak memory so that "large model
quantized" and "small model unquantized" can be compared at equal footprint.
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

try:
    from .evaluate_mlx import (
        FIELDS,
        load_jsonl,
        parse_json_object,
        score_prediction,
        summarize,
    )
except ImportError:  # Support direct execution: python scripts/compare_quantization.py
    from evaluate_mlx import (
        FIELDS,
        load_jsonl,
        parse_json_object,
        score_prediction,
        summarize,
    )

ROOT = Path(__file__).resolve().parents[1]
GB = 1e9


def parse_model_spec(spec: str) -> tuple[str, str]:
    """Parse ``label=model`` where model is a HF repo id or a local path."""

    label, separator, model = spec.partition("=")
    label, model = label.strip(), model.strip()
    if not separator or not label or not model:
        raise ValueError(f"expected LABEL=MODEL, got {spec!r}")
    if any(character in label for character in "/\\ "):
        raise ValueError(f"label must be a plain directory name: {label!r}")
    return label, model


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model",
        dest="models",
        action="append",
        required=True,
        help="LABEL=MODEL (HF repo id or local MLX directory); repeatable",
    )
    parser.add_argument(
        "--adapter",
        dest="adapters",
        action="append",
        default=[],
        help="LABEL=ADAPTER_DIR applies an MLX LoRA adapter to that model label",
    )
    parser.add_argument("--test-data", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument(
        "--limit", type=int, help="Evaluate only the first N cases (smoke test)"
    )
    args = parser.parse_args()
    if args.max_tokens <= 0:
        parser.error("--max-tokens must be positive")
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")
    try:
        args.models = [parse_model_spec(spec) for spec in args.models]
        adapter_specs = [parse_model_spec(spec) for spec in args.adapters]
    except ValueError as error:
        parser.error(str(error))
    labels = [label for label, _ in args.models]
    if len(labels) != len(set(labels)):
        parser.error("model labels must be unique")
    args.adapters = dict(adapter_specs)
    if len(args.adapters) != len(adapter_specs):
        parser.error("each model label may have at most one adapter")
    unknown = set(args.adapters) - set(labels)
    if unknown:
        parser.error(f"adapter labels without a model: {sorted(unknown)}")
    return args


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def resolve_model_dir(model: str) -> Path:
    """Return the local directory holding the weights, without downloading."""

    local = resolve(Path(model))
    if local.is_dir():
        return local
    # snapshot_download(local_files_only=True) rejects caches that lack optional
    # files such as README.md, so locate the cached snapshot directly.
    from huggingface_hub import try_to_load_from_cache

    cached = try_to_load_from_cache(model, "config.json")
    if not isinstance(cached, str):
        raise FileNotFoundError(f"model not found locally or in HF cache: {model}")
    snapshot_dir = Path(cached).parent
    if not any(snapshot_dir.glob("*.safetensors")):
        raise FileNotFoundError(f"no safetensors weights in cache: {snapshot_dir}")
    return snapshot_dir


def weights_disk_bytes(model_dir: Path) -> int:
    # Path.stat follows HF cache symlinks to the real blob size.
    return sum(path.stat().st_size for path in model_dir.glob("*.safetensors"))


def quantization_label(model_dir: Path) -> str:
    config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
    quantization = config.get("quantization") or config.get("quantization_config")
    if not quantization:
        return str(config.get("torch_dtype") or config.get("dtype") or "unknown")
    bits = quantization.get("bits", "?")
    group_size = quantization.get("group_size", "?")
    mixed = any(isinstance(value, dict) for value in quantization.values())
    return f"{bits}bit/g{group_size}" + ("+mixed" if mixed else "")


def resolve_adapter_dir(adapter: str) -> Path:
    adapter_dir = resolve(Path(adapter))
    if not (adapter_dir / "adapters.safetensors").is_file():
        raise FileNotFoundError(f"missing MLX adapter: {adapter_dir}")
    return adapter_dir


def evaluate_model(
    label: str,
    model_name: str,
    test_records: list[dict[str, Any]],
    output_dir: Path,
    max_tokens: int,
    adapter: str | None = None,
) -> dict[str, Any]:
    import mlx.core as mx
    from mlx.utils import tree_flatten
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model_dir = resolve_model_dir(model_name)
    adapter_dir = resolve_adapter_dir(adapter) if adapter else None
    run_dir = output_dir / label
    run_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = run_dir / "test_predictions.jsonl"
    predictions_path.write_text("", encoding="utf-8")

    mx.clear_cache()
    mx.reset_peak_memory()
    started = time.perf_counter()
    # An adapter trained on bf16 weights can be applied to a quantized base:
    # mlx-lm wraps QuantizedLinear layers with the same LoRA deltas.
    model, tokenizer = load(
        str(model_dir), adapter_path=str(adapter_dir) if adapter_dir else None
    )
    load_seconds = time.perf_counter() - started
    weights_memory_bytes = sum(
        value.nbytes for _, value in tree_flatten(model.parameters())
    )
    load_peak_bytes = mx.get_peak_memory()

    sampler = make_sampler(temp=0.0)
    records: list[dict[str, Any]] = []
    generated_tokens = 0
    for index, record in enumerate(test_records, start=1):
        messages = record["messages"]
        expected = json.loads(messages[-1]["content"])
        prompt_messages = messages[:-1]
        prompt = tokenizer.apply_chat_template(
            prompt_messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        started = time.perf_counter()
        raw_output = generate(
            model,
            tokenizer,
            prompt=prompt,
            max_tokens=max_tokens,
            sampler=sampler,
            verbose=False,
        ).strip()
        latency = time.perf_counter() - started
        output_tokens = len(tokenizer.encode(raw_output))
        generated_tokens += output_tokens
        parsed = parse_json_object(raw_output)
        result = {
            "index": index,
            "user": json.loads(prompt_messages[-1]["content"]),
            "expected": expected,
            "raw_output": raw_output,
            "parsed": parsed,
            "score": score_prediction(parsed, expected),
            "latency_seconds": latency,
            "output_tokens": output_tokens,
        }
        records.append(result)
        with predictions_path.open("a", encoding="utf-8") as output_file:
            output_file.write(
                json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n"
            )
        print(
            f"[{label}] [{index:02d}/{len(test_records)}] "
            f"exact={result['score']['exact_match']} latency={latency:.2f}s"
        )

    total_latency = sum(r["latency_seconds"] for r in records)
    summary = summarize(records)
    summary.update(
        {
            "label": label,
            "model": model_name,
            "model_dir": str(model_dir),
            "adapter": str(adapter_dir) if adapter_dir else None,
            "quantization": quantization_label(model_dir),
            "weights_disk_gb": weights_disk_bytes(model_dir) / GB,
            "weights_memory_gb": weights_memory_bytes / GB,
            "load_peak_memory_gb": load_peak_bytes / GB,
            "peak_memory_gb": mx.get_peak_memory() / GB,
            "load_seconds": load_seconds,
            "generation_tokens_per_second": (
                generated_tokens / total_latency if total_latency else 0.0
            ),
            "max_tokens": max_tokens,
        }
    )
    (run_dir / "test_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    # Release this model before loading the next one.
    del model, tokenizer
    gc.collect()
    mx.clear_cache()
    return summary


def render_markdown(summaries: list[dict[str, Any]], test_data: str) -> str:
    total = summaries[0]["total"] if summaries else 0
    lines = [
        "# 양자화 vs 원본 크기 비교",
        "",
        f"- test data: `{test_data}` ({total}건)",
        "- 같은 시스템 프롬프트, temperature 0, thinking off",
        "",
        "| label | 양자화 | LoRA | 디스크 GB | 가중치 메모리 GB | peak GB | exact | "
        "schema valid | tok/s | 평균 지연(s) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        adapter = Path(s["adapter"]).name if s.get("adapter") else "-"
        lines.append(
            f"| {s['label']} | {s['quantization']} | {adapter} | "
            f"{s['weights_disk_gb']:.2f} | "
            f"{s['weights_memory_gb']:.2f} | {s['peak_memory_gb']:.2f} | "
            f"{round(s['exact_match_rate'] * s['total'])}/{s['total']} | "
            f"{s['schema_valid_rate']:.0%} | "
            f"{s['generation_tokens_per_second']:.1f} | "
            f"{s['average_latency_seconds']:.2f} |"
        )
    lines += [
        "",
        "## 필드별 정확도",
        "",
        "| label | " + " | ".join(FIELDS) + " |",
        "|---|" + "---:|" * len(FIELDS),
    ]
    for s in summaries:
        cells = " | ".join(f"{s['field_accuracy'][f]:.0%}" for f in FIELDS)
        lines.append(f"| {s['label']} | {cells} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--print-model-dir":
        # Shell helper used by quantize_mlx.sh to convert from the local cache.
        print(resolve_model_dir(sys.argv[2]))
        return
    args = parse_args()
    test_data = resolve(args.test_data)
    output_dir = resolve(args.output_dir)
    if not test_data.is_file():
        raise FileNotFoundError(f"missing test data: {test_data}")
    test_records = load_jsonl(test_data)
    if args.limit is not None:
        test_records = test_records[: args.limit]
    # Fail on missing weights before spending time on any evaluation.
    for _, model_name in args.models:
        resolve_model_dir(model_name)
    for adapter in args.adapters.values():
        resolve_adapter_dir(adapter)
    output_dir.mkdir(parents=True, exist_ok=True)

    summaries: list[dict[str, Any]] = []
    for label, model_name in args.models:
        summaries.append(
            evaluate_model(
                label,
                model_name,
                test_records,
                output_dir,
                args.max_tokens,
                adapter=args.adapters.get(label),
            )
        )
        # Rewrite after every model so partial comparisons survive interruption.
        (output_dir / "comparison.json").write_text(
            json.dumps(summaries, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        (output_dir / "comparison.md").write_text(
            render_markdown(summaries, str(args.test_data)), encoding="utf-8"
        )

    print((output_dir / "comparison.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
