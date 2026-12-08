#!/usr/bin/env python3
"""Generate and score IntentSpec predictions from an MLX-LM LoRA adapter."""

from __future__ import annotations

import argparse
import json
import time
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    "analysis_type",
    "dataset_ids",
    "organism",
    "design",
    "unresolved",
    "confidence",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--adapter-path", type=Path, help="Omit for base-model evaluation"
    )
    parser.add_argument("--test-data", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=256)
    args = parser.parse_args()
    if args.max_tokens <= 0:
        parser.error("--max-tokens must be positive")
    return args


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not records:
        raise ValueError(f"{path}: no evaluation records")
    for index, record in enumerate(records, start=1):
        messages = record.get("messages") if isinstance(record, dict) else None
        if (
            not isinstance(messages, list)
            or len(messages) < 2
            or not all(
                isinstance(message, dict) and isinstance(message.get("content"), str)
                for message in messages
            )
            or messages[-1].get("role") != "assistant"
            or messages[-2].get("role") != "user"
        ):
            raise ValueError(f"{path}: record {index}: expected user/assistant chat")
        expected = json.loads(messages[-1]["content"])
        if not is_valid_intent_spec(expected):
            raise ValueError(f"{path}: record {index}: invalid reference IntentSpec")
        if not isinstance(json.loads(messages[-2]["content"]), dict):
            raise ValueError(f"{path}: record {index}: user payload must be an object")
    return records


def parse_json_object(text: str) -> dict[str, Any] | None:
    def reject_constant(value: str) -> None:
        raise ValueError(f"invalid JSON constant: {value}")

    decoder = json.JSONDecoder(parse_constant=reject_constant)
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def is_valid_intent_spec(value: dict[str, Any] | None) -> bool:
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        return False
    return (
        isinstance(value["analysis_type"], str)
        and isinstance(value["dataset_ids"], list)
        and all(isinstance(item, str) for item in value["dataset_ids"])
        and isinstance(value["organism"], str)
        and isinstance(value["design"], dict)
        and isinstance(value["unresolved"], list)
        and all(isinstance(item, str) for item in value["unresolved"])
        and isinstance(value["confidence"], dict)
        and all(
            not isinstance(score, bool)
            and isinstance(score, (int, float))
            and math.isfinite(score)
            and 0 <= score <= 1
            for score in value["confidence"].values()
        )
    )


def score_prediction(
    parsed: dict[str, Any] | None, expected: dict[str, Any]
) -> dict[str, Any]:
    return {
        "json_object": parsed is not None,
        "schema_valid": is_valid_intent_spec(parsed),
        "exact_match": parsed == expected,
        "fields": {
            field: parsed is not None and parsed.get(field) == expected[field]
            for field in FIELDS
        },
    }


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(records)
    if total == 0:
        raise ValueError("cannot summarize an empty evaluation")
    return {
        "total": total,
        "json_object_rate": sum(r["score"]["json_object"] for r in records) / total,
        "schema_valid_rate": sum(r["score"]["schema_valid"] for r in records) / total,
        "exact_match_rate": sum(r["score"]["exact_match"] for r in records) / total,
        "field_accuracy": {
            field: sum(r["score"]["fields"][field] for r in records) / total
            for field in FIELDS
        },
        "average_latency_seconds": sum(r["latency_seconds"] for r in records) / total,
        "failed_case_indices": [
            r["index"] for r in records if not r["score"]["exact_match"]
        ],
    }


def main() -> None:
    args = parse_args()
    test_data = (
        args.test_data if args.test_data.is_absolute() else ROOT / args.test_data
    )
    adapter_path = (
        args.adapter_path
        if args.adapter_path is None or args.adapter_path.is_absolute()
        else ROOT / args.adapter_path
    )
    output_dir = (
        args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir
    )
    if not test_data.is_file():
        raise FileNotFoundError(f"missing test data: {test_data}")
    if (
        adapter_path is not None
        and not (adapter_path / "adapters.safetensors").is_file()
    ):
        raise FileNotFoundError(f"missing MLX adapter: {adapter_path}")
    test_records = load_jsonl(test_data)
    output_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = output_dir / "test_predictions.jsonl"
    (output_dir / "test_summary.json").write_text(
        json.dumps({"status": "running", "model": args.model}) + "\n",
        encoding="utf-8",
    )
    # A partial journal remains readable if generation is interrupted.
    predictions_path.write_text("", encoding="utf-8")

    # Import inside main so parser and scoring helpers remain testable without a Metal device.
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(
        args.model, adapter_path=str(adapter_path) if adapter_path else None
    )
    sampler = make_sampler(temp=0.0)
    records: list[dict[str, Any]] = []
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
            max_tokens=args.max_tokens,
            sampler=sampler,
            verbose=False,
        ).strip()
        latency = time.perf_counter() - started
        parsed = parse_json_object(raw_output)
        result = {
            "index": index,
            "user": json.loads(prompt_messages[-1]["content"]),
            "expected": expected,
            "raw_output": raw_output,
            "parsed": parsed,
            "score": score_prediction(parsed, expected),
            "latency_seconds": latency,
        }
        records.append(result)
        with predictions_path.open("a", encoding="utf-8") as output_file:
            output_file.write(
                json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n"
            )
        print(
            f"[{index:02d}/{len(test_records)}] "
            f"exact={result['score']['exact_match']} latency={latency:.2f}s"
        )

    summary = summarize(records)
    summary.update(
        {
            "status": "completed",
            "model": args.model,
            "adapter": str(adapter_path) if adapter_path else None,
            "test_data": str(test_data),
            "max_tokens": args.max_tokens,
        }
    )
    summary_path = output_dir / "test_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved predictions to {predictions_path}")


if __name__ == "__main__":
    main()
