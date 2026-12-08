"""Versioned prompt loading shared by training and provider evaluations."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACTIVE_PROMPT_VERSION = "intent-sequora-v5"


def load_active_prompt() -> str:
    path = ROOT / "prompts" / f"{ACTIVE_PROMPT_VERSION}.txt"
    return path.read_text(encoding="utf-8")
