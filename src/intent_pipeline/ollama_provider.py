"""Minimal Ollama provider using the shared IntentSpec JSON Schema."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import httpx

from . import prompt_registry
from .contracts import IntentSpec

DEFAULT_TEMPERATURE = 0.0
DEFAULT_SEED = 0


async def interpret(
    *,
    base_url: str,
    model: str,
    system_prompt: str,
    request_text: str,
    confirmed_answers: dict,
    timeout: float = 120.0,
    client: httpx.AsyncClient | None = None,
    options: Mapping[str, Any] | None = None,
) -> IntentSpec:
    """Interpret one request; an injected client remains owned by the caller.

    Generation defaults to greedy decoding with a fixed seed. ``options`` can
    override those defaults or add Ollama settings such as ``num_predict``.
    """
    generation_options = {"temperature": DEFAULT_TEMPERATURE, "seed": DEFAULT_SEED}
    if options is not None:
        generation_options.update(options)
    payload = {
        "model": model,
        "stream": False,
        "options": generation_options,
        "format": IntentSpec.model_json_schema(),
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "prompt_version": prompt_registry.ACTIVE_PROMPT_VERSION,
                        "request_text": request_text,
                        "confirmed_answers": confirmed_answers,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    url = f"{base_url.rstrip('/')}/api/chat"
    if client is None:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as owned_client:
            response = await owned_client.post(url, json=payload, timeout=timeout)
    else:
        response = await client.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    body = response.json()
    content = body["message"]["content"]
    return IntentSpec.model_validate_json(content)
