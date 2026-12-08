#!/usr/bin/env python3
"""Evaluate MLX LoRA with generate -> validate -> repair -> save feedback."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Callable

try:
    from .evaluate_mlx import load_jsonl, parse_json_object, score_prediction, summarize
    from .structured_loop import (
        make_feedback_record,
        make_repair_instruction,
        validation_errors,
    )
except ImportError:  # Support direct execution: python scripts/evaluate_mlx_graph.py
    from evaluate_mlx import load_jsonl, parse_json_object, score_prediction, summarize
    from structured_loop import (
        make_feedback_record,
        make_repair_instruction,
        validation_errors,
    )

ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--adapter-path", type=Path, help="Omit for base-model evaluation"
    )
    parser.add_argument("--test-data", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument(
        "--validation-mode",
        choices=("domain", "general"),
        default="domain",
        help="general skips domain field allowlists but retains consistency checks",
    )
    args = parser.parse_args()
    if args.max_tokens <= 0 or args.max_retries < 0:
        parser.error("max-tokens must be positive and max-retries nonnegative")
    return args


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def build_prompt(tokenizer: Any, messages: list[dict[str, str]]) -> str:
    return tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )


def run_graph(
    *,
    user_payload: dict[str, Any],
    base_messages: list[dict[str, str]],
    tokenizer: Any,
    generate_once: Callable[[str], str],
    max_retries: int,
    enforce_domain_fields: bool = True,
) -> dict[str, Any]:
    """Run the graph. Each loop iteration is one generate/validate node pair."""

    if max_retries < 0:
        raise ValueError("max_retries must be nonnegative")
    attempts: list[dict[str, Any]] = []
    messages = list(base_messages)
    stop_reason = "retry_limit"
    for attempt_number in range(max_retries + 1):
        raw_output = generate_once(build_prompt(tokenizer, messages)).strip()
        parsed = parse_json_object(raw_output)
        errors = validation_errors(parsed, enforce_domain_fields=enforce_domain_fields)
        attempts.append(
            {
                "attempt": attempt_number,
                "raw_output": raw_output,
                "parsed": parsed,
                "validation_errors": errors,
            }
        )
        if not errors:
            stop_reason = "valid"
            break
        # Greedy decoding with the same repair input cannot fix an identical
        # invalid response by sending that input again.
        if len(attempts) > 1 and raw_output == attempts[-2]["raw_output"]:
            stop_reason = "repeated_invalid_output"
            break
        if attempt_number == max_retries:
            break
        messages = list(base_messages) + [
            {"role": "assistant", "content": raw_output},
            {
                "role": "user",
                "content": make_repair_instruction(user_payload, parsed, errors),
            },
        ]

    final_attempt = attempts[-1]
    return {
        "parsed": final_attempt["parsed"],
        "validation_errors": final_attempt["validation_errors"],
        "attempts": attempts,
        "stop_reason": stop_reason,
    }


def main() -> None:
    args = parse_args()
    test_data = resolve(args.test_data)
    adapter_path = resolve(args.adapter_path) if args.adapter_path else None
    output_dir = resolve(args.output_dir)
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
    predictions_path.write_text("", encoding="utf-8")

    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(
        args.model, adapter_path=str(adapter_path) if adapter_path else None
    )
    sampler = make_sampler(temp=0.0)
    records: list[dict[str, Any]] = []
    feedback: list[dict[str, Any]] = []
    for index, record in enumerate(test_records, start=1):
        messages = record["messages"]
        expected = json.loads(messages[-1]["content"])
        prompt_messages = messages[:-1]
        user_payload = json.loads(prompt_messages[-1]["content"])

        started = time.perf_counter()

        def generate_once(prompt: str) -> str:
            return generate(
                model,
                tokenizer,
                prompt=prompt,
                max_tokens=args.max_tokens,
                sampler=sampler,
                verbose=False,
            )

        graph_result = run_graph(
            user_payload=user_payload,
            base_messages=prompt_messages,
            tokenizer=tokenizer,
            generate_once=generate_once,
            max_retries=args.max_retries,
            enforce_domain_fields=args.validation_mode == "domain",
        )
        latency = time.perf_counter() - started
        result = {
            "index": index,
            "user": user_payload,
            "expected": expected,
            **graph_result,
            "score": score_prediction(graph_result["parsed"], expected),
            "latency_seconds": latency,
        }
        records.append(result)
        with predictions_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
        if not result["score"]["exact_match"]:
            feedback.append(make_feedback_record(result))
        print(
            f"[{index:02d}/{len(test_records)}] "
            f"exact={result['score']['exact_match']} "
            f"attempts={len(result['attempts'])} latency={latency:.2f}s"
        )

    summary = summarize(records)
    summary.update(
        {
            "status": "completed",
            "model": args.model,
            "adapter": str(adapter_path) if adapter_path else None,
            "test_data": str(test_data),
            "max_tokens": args.max_tokens,
            "max_retries": args.max_retries,
            "validation_mode": args.validation_mode,
            "validation_pass_rate": sum(not r["validation_errors"] for r in records)
            / len(records),
            "first_attempt_exact_match_rate": sum(
                r["attempts"][0]["parsed"] == r["expected"] for r in records
            )
            / len(records),
            "retry_case_count": sum(len(r["attempts"]) > 1 for r in records),
            "feedback_case_count": len(feedback),
        }
    )
    (output_dir / "test_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    feedback_dir = output_dir / "feedback"
    feedback_dir.mkdir(exist_ok=True)
    with (feedback_dir / "review_queue.jsonl").open("w", encoding="utf-8") as file:
        for item in feedback:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    (feedback_dir / "README.md").write_text(
        "# Feedback review queue\n\n"
        "이 파일은 자동 생성 후보입니다. `review_status`를 `approved`로 바꾸고 "
        "`corrected_output`에 사람이 확인한 정답을 넣은 레코드만 LoRA 재학습에 "
        "사용하세요. 모델이 스스로 만든 출력은 정답으로 자동 승격하지 않습니다.\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved predictions to {predictions_path}")
    print(f"saved review queue to {feedback_dir / 'review_queue.jsonl'}")


if __name__ == "__main__":
    main()
