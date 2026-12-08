"""Training data for SEQUORA S2 (intent-v4) LoRA/QLoRA, in the exact input format S2 sends.

Slots (category, pipeline, organism, dataset ID, KB-1 parameters and values) are drawn by code
with a fixed seed and the labels are computed from them; an LLM only writes the request
sentence. Held out from training, so the evaluation measures generalisation:
- every parameter name the hold-out set uses (per pipeline);
- every (pipeline, parameter, value) any evaluation set expects;
- every dataset ID of the evaluation sets; requests too similar to an evaluation request.

Run from a SEQUORA checkout (uses its Port-E and S2 prompt):
    PYTHONPATH=apps/sequora_agent uv run --frozen python <this file> <out_dir> <kb1_params.tsv>
"""

from __future__ import annotations

import asyncio
import csv
import json
import random
import re
import sys
from pathlib import Path

from app.config.llm import open_llm_provider
from app.config.settings import AgentSettings
from app.reasoning.intent_parser import IntentParser
from app.reasoning.prompts.intent import (
    INTENT_PROMPT_VERSION,
    INTENT_SYSTEM_INSTRUCTION,
)
from pydantic import BaseModel
from sequora_core.schemas.intent import IntentSpec
from sequora_core.schemas.llm import LLMMessage

SEED = 4242
OUT = Path(sys.argv[1])
TSV = sys.argv[2]
EVALS = Path("apps/sequora_agent/evals")
EVAL_FILES = [
    "intent_cases.jsonl",
    "intent_cases_test.jsonl",
    "intent_cases_ambiguous.jsonl",
    "intent_cases_holdout.jsonl",
]
PLAN = {  # category -> (train, valid)
    "core": (25, 4),
    "no_param": (20, 3),
    "missing_organism": (15, 3),
    "param_exact": (45, 7),
    "param_natural": (50, 8),
    "param_tool": (35, 6),
    "param_invalid": (25, 4),
    "multi": (35, 5),
}
WEIGHTS = [("rnaseq", 4), ("atacseq", 2), ("sarek", 2), ("scrnaseq", 2)]
rng = random.Random(SEED)

# ---- evaluation sets: what training must not contain
eval_requests, eval_ids, eval_combos, holdout_names = [], set(), set(), set()
for name in EVAL_FILES:
    for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        exp = case["expected"]
        eval_requests.append(case["request"])
        eval_ids.update(exp["dataset_ids"])
        for k, v in exp["params"].items():
            for value in v if isinstance(v, list) else [v]:
                eval_combos.add((exp["analysis_type"], k, json.dumps(value)))
            if name == "intent_cases_holdout.jsonl":
                holdout_names.add((exp["analysis_type"], k))

# ---- KB-1 parameters
kb: dict[str, list[dict]] = {}
for pipe, rev, pname, ptype, enum, default, desc in csv.reader(
    open(TSV, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE
):
    p = pipe.split("/")[1]
    if (p, pname) in holdout_names:
        continue
    kb.setdefault(p, []).append(
        dict(
            name=pname,
            type=ptype.strip('"'),
            enum=json.loads(enum) if enum else None,
            default=json.loads(default) if default else None,
            desc=desc,
        )
    )


def value_for(x):
    if x["type"] == "boolean":
        return not bool(x["default"])
    if x["enum"]:
        return rng.choice([o for o in x["enum"] if o != x["default"]] or x["enum"])
    if x["type"] in ("integer", "number"):
        d = (
            x["default"]
            if isinstance(x["default"], (int, float))
            and not isinstance(x["default"], bool)
            else 10
        )
        v = d * rng.choice([2, 3]) if d else rng.choice([5, 10, 20])
        return int(v) if x["type"] == "integer" else round(float(v) / 2, 2)
    return None  # free strings are left out


def usable(p, x):
    v = value_for(x)
    return v is not None and (p, x["name"], json.dumps(v)) not in eval_combos


def pick(p, kinds, n):
    pool = [
        x
        for x in kb[p]
        if (
            ("bool" in kinds and x["type"] == "boolean")
            or ("enum" in kinds and x["enum"] and len(x["enum"]) > 1)
            or ("num" in kinds and x["type"] in ("integer", "number") and not x["enum"])
        )
    ]
    pool = [x for x in pool if usable(p, x)]
    if len(pool) < n:
        return (
            None  # this pipeline has too few such parameters left: the caller redraws
        )
    chosen = rng.sample(pool, n)
    out = []
    for x in chosen:
        v = value_for(x)
        while (p, x["name"], json.dumps(v)) in eval_combos:
            v = value_for(x)
        out.append({**x, "value": v})
    return out


PREFIX = {
    "rnaseq": ["rna", "tx", "bulk"],
    "atacseq": ["atac", "chrom", "acc"],
    "sarek": ["wgs", "dna", "germ"],
    "scrnaseq": ["sc", "cell", "drop"],
}


def dataset_id(p):
    while True:
        did = f"{rng.choice(PREFIX[p])}-{rng.choice(['k', 'p', 'q', 'z', 'v'])}{rng.randint(10, 99)}"
        if did not in eval_ids:
            return did


slots = []
for category, (n_train, n_valid) in PLAN.items():
    for split, n in (("train", n_train), ("valid", n_valid)):
        for _ in range(n):
            params = None
            while params is None:
                p = rng.choices([w[0] for w in WEIGHTS], [w[1] for w in WEIGHTS])[0]
                params = []
                if category == "param_exact":
                    params = pick(p, {"bool", "enum", "num"}, 1)
                elif category == "param_natural":
                    params = pick(p, {"bool"}, 1)
                elif category == "param_tool":
                    params = pick(p, {"enum"}, 1)
                elif category == "param_invalid":
                    params = pick(p, {"bool", "enum"}, 1)
                elif category == "multi":
                    params = pick(p, {"bool", "enum"}, rng.choice([2, 3]))
            organism = (
                ""
                if category == "missing_organism"
                else rng.choice(["human", "human", "mouse"])
            )
            slots.append(
                dict(
                    split=split,
                    category=category,
                    pipeline=p,
                    organism=organism,
                    dataset_id=dataset_id(p),
                    language=rng.choice(["ko"] * 7 + ["en"] * 3),
                    params=params,
                )
            )

ANALYSIS_WORDS = {
    "rnaseq": "bulk RNA-seq",
    "atacseq": "ATAC-seq",
    "sarek": "whole-genome (WGS) germline variant calling (do not say exome/WES)",
    "scrnaseq": "single-cell RNA-seq",
}
STYLE = {
    "core": "Ask to run the analysis. Mention no pipeline settings.",
    "no_param": "Ask to run the analysis and say that the default settings are fine.",
    "missing_organism": "Ask to run the analysis. Do NOT mention any species or organism.",
    "param_exact": "Give each setting with its exact parameter name and value (e.g. name=value, --name, or 'set name to value').",
    "param_natural": "Express each setting in plain everyday words. Do NOT write the parameter name or any underscore identifier.",
    "param_tool": "Ask for the option value (a tool or method name) in natural words. Do NOT write the parameter name.",
    "param_invalid": "Write each setting as name=value but with a plausible WRONG parameter name (shortened, renamed or misspelled), never the exact name.",
    "multi": "Ask for all the settings in one natural request. Do NOT write the parameter names.",
}


class Written(BaseModel):
    request: str


def writer_prompt(s):
    settings = [
        {"parameter": x["name"], "value": x["value"], "meaning": x["desc"][:200]}
        for x in s["params"]
    ]
    return (
        "Write one short, realistic request a researcher would type to a bioinformatics assistant.\n"
        f"Language: {'Korean (natural, casual; tool names may stay in English)' if s['language'] == 'ko' else 'English'}.\n"
        f"Analysis: {ANALYSIS_WORDS[s['pipeline']]}.\n"
        + (
            f"Organism: {s['organism']} (any common wording).\n"
            if s["organism"]
            else ""
        )
        + f"Dataset ID, copy exactly: {s['dataset_id']}.\n"
        + f"Style: {STYLE[s['category']]}\n"
        + (
            f"Settings: {json.dumps(settings, ensure_ascii=False)}\n"
            if settings
            else ""
        )
        + 'Return JSON {"request": "..."} only.'
    )


def label(s):
    params = {x["name"]: x["value"] for x in s["params"]}
    intent = IntentSpec(
        analysis_type=s["pipeline"],
        dataset_ids=[s["dataset_id"]],
        organism=s["organism"],
        design={"params": params} if params else {},
        unresolved=[] if s["organism"] else ["organism"],
    )
    return intent.model_dump_json()


def grams(text, n=5):
    t = re.sub(r"\s+", "", text.lower())
    return {t[i : i + n] for i in range(max(1, len(t) - n + 1))}


EVAL_GRAMS = [grams(r) for r in eval_requests]


def check(s, request):
    if s["dataset_id"] not in request:
        return "dataset id missing"
    names = [x["name"] for x in s["params"]]
    if s["category"] == "param_exact" and not all(n in request for n in names):
        return "exact name missing"
    if s["category"] in (
        "param_natural",
        "param_tool",
        "param_invalid",
        "multi",
    ) and any(n in request for n in names):
        return "exact name present"
    g = grams(request)
    if max((len(g & e) / len(g | e) for e in EVAL_GRAMS), default=0) > 0.5:
        return "too close to an eval request"
    return None


async def main():
    agent_settings = AgentSettings()  # type: ignore[call-arg]
    parser = IntentParser(llm=None)  # type: ignore[arg-type]  # build_messages only
    gate = asyncio.Semaphore(5)
    async with open_llm_provider(agent_settings) as llm:

        async def one(s):
            async with gate:
                for attempt in range(3):
                    msgs = [LLMMessage(role="user", content=writer_prompt(s))]
                    try:
                        out = (
                            await llm.generate_structured(msgs, Written)
                        ).output.request.strip()
                    except Exception as exc:
                        s["reject"] = type(exc).__name__
                        continue
                    problem = check(s, out)
                    if problem is None:
                        s["request"] = out
                        return
                    s["reject"] = problem

        await asyncio.gather(*(one(s) for s in slots))
    OUT.mkdir(parents=True, exist_ok=True)
    kept = {"train": [], "valid": []}
    dropped = []
    for s in slots:
        if "request" not in s:
            dropped.append({k: s[k] for k in ("category", "pipeline", "reject")})
            continue
        user = parser.build_messages(s["request"], {})[1].content
        kept[s["split"]].append(
            {
                "messages": [
                    {"role": "system", "content": INTENT_SYSTEM_INSTRUCTION},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": label(s)},
                ]
            }
        )
    for split, rows in kept.items():
        (OUT / f"{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            encoding="utf-8",
        )
    (OUT / "slots.json").write_text(
        json.dumps(slots, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    manifest = {
        "seed": SEED,
        "prompt_version": INTENT_PROMPT_VERSION,
        "plan": PLAN,
        "counts": {k: len(v) for k, v in kept.items()},
        "dropped": dropped,
        "held_out_parameter_names": sorted(f"{p}:{n}" for p, n in holdout_names),
        "excluded_eval_combos": len(eval_combos),
        "excluded_eval_ids": len(eval_ids),
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        json.dumps({k: manifest[k] for k in ("counts", "dropped")}, ensure_ascii=False)
    )


asyncio.run(main())
