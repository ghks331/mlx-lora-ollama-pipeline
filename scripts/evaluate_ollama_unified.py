#!/usr/bin/env python3
"""Run the shared evaluator against an Ollama model."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from intent_pipeline import prompt_registry  # noqa: E402
from intent_pipeline.cases import load_cases  # noqa: E402
from intent_pipeline.ollama_provider import (  # noqa: E402
    DEFAULT_SEED,
    DEFAULT_TEMPERATURE,
    interpret,
)
from intent_pipeline.prompt_registry import load_active_prompt  # noqa: E402
from intent_pipeline.scoring import score_general, score_policy  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--num-predict", type=int, default=None)
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")
    if not math.isfinite(args.temperature) or args.temperature < 0:
        parser.error("--temperature must be finite and nonnegative")
    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    if args.num_predict is not None and args.num_predict <= 0:
        parser.error("--num-predict must be positive")
    return args


async def run(args: argparse.Namespace) -> None:
    cases = load_cases(args.cases if args.cases.is_absolute() else ROOT / args.cases)
    prompt = load_active_prompt()
    options = {
        "temperature": getattr(args, "temperature", DEFAULT_TEMPERATURE),
        "seed": getattr(args, "seed", DEFAULT_SEED),
    }
    if getattr(args, "num_predict", None) is not None:
        options["num_predict"] = args.num_predict
    rows: list[dict[str, Any]] = []
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    summary_path = output.with_suffix(".summary.json")
    summary_path.write_text(
        json.dumps({"status": "running", "model": args.model}) + "\n",
        encoding="utf-8",
    )
    async with httpx.AsyncClient(timeout=args.timeout, trust_env=False) as client:
        with output.open("w", encoding="utf-8") as predictions:
            for case in cases:
                started = time.perf_counter()
                try:
                    actual = await interpret(
                        base_url=args.base_url,
                        model=args.model,
                        system_prompt=prompt,
                        request_text=case.request_text,
                        confirmed_answers=case.confirmed_answers,
                        timeout=args.timeout,
                        client=client,
                        options=options,
                    )
                    general = score_general(case, actual)
                    policy = score_policy(case, actual)
                    row = {
                        "case_id": case.id,
                        "category": case.category,
                        "model": args.model,
                        "actual": actual.model_dump(mode="json"),
                        "general": general,
                        "policy": policy,
                        "latency_seconds": time.perf_counter() - started,
                        "error": None,
                    }
                except Exception as exc:
                    row = {
                        "case_id": case.id,
                        "category": case.category,
                        "model": args.model,
                        "actual": None,
                        "general": {"passed": False, "checks": {}},
                        "policy": {"passed": False, "checks": {}},
                        "latency_seconds": time.perf_counter() - started,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                predictions.write(json.dumps(row, ensure_ascii=False) + "\n")
                predictions.flush()
                rows.append(row)
                print(
                    f"[{len(rows):03d}/{len(cases):03d}] {case.id} "
                    f"general={row['general']['passed']}",
                    flush=True,
                )
    valid = [row for row in rows if row["actual"] is not None]
    summary = {
        "status": "completed",
        "total": len(rows),
        "schema_valid_rate": len(valid) / len(rows),
        "general_pass_rate": sum(row["general"]["passed"] for row in rows) / len(rows),
        "policy_pass_rate": sum(row["policy"]["passed"] for row in rows) / len(rows),
        "model": args.model,
        "cases": str(args.cases),
        "prompt_version": prompt_registry.ACTIVE_PROMPT_VERSION,
        "options": options,
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
