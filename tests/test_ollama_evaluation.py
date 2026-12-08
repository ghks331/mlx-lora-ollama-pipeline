from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

httpx = pytest.importorskip("httpx")
pydantic = pytest.importorskip("pydantic")

from scripts import evaluate_ollama_unified as evaluation  # noqa: E402
from intent_pipeline import ollama_provider, prompt_registry  # noqa: E402
from intent_pipeline.contracts import IntentSpec  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "analysis_type": "rnaseq",
    "dataset_ids": ["DS-1"],
    "organism": "human",
    "design": {},
    "unresolved": [],
    "confidence": {},
}
REQUEST = {
    "base_url": "http://ollama.invalid/",
    "model": "test-model",
    "system_prompt": "test-system",
    "request_text": "사람 RNA 분석",
    "confirmed_answers": {"organism": "human"},
}


def success_response() -> httpx.Response:
    return httpx.Response(200, json={"message": {"content": json.dumps(EXPECTED)}})


@pytest.fixture
def mock_clients(monkeypatch):
    """Install MockTransport even for clients constructed inside production code."""
    original_client = httpx.AsyncClient
    clients = []
    settings = []

    def install(handler):
        def factory(**kwargs):
            settings.append(kwargs)
            client = original_client(transport=httpx.MockTransport(handler), **kwargs)
            clients.append(client)
            return client

        monkeypatch.setattr(httpx, "AsyncClient", factory)
        return clients, settings

    return install


def test_interpret_reuses_borrowed_client_and_preserves_payload(monkeypatch):
    requests = []
    monkeypatch.setattr(prompt_registry, "ACTIVE_PROMPT_VERSION", "test-version")

    def handler(request):
        requests.append(request)
        return success_response()

    async def exercise():
        options = {"temperature": 0.25, "seed": 7, "num_predict": 128}
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for _ in range(2):
                actual = await ollama_provider.interpret(
                    **REQUEST, client=client, timeout=7.5, options=options
                )
                assert actual.model_dump(mode="json") == EXPECTED
                assert not client.is_closed
        assert options == {"temperature": 0.25, "seed": 7, "num_predict": 128}

    asyncio.run(exercise())
    assert len(requests) == 2
    for request in requests:
        assert request.method == "POST"
        assert str(request.url) == "http://ollama.invalid/api/chat"
        assert set(request.extensions["timeout"].values()) == {7.5}
        payload = json.loads(request.content)
        assert payload["model"] == REQUEST["model"]
        assert payload["stream"] is False
        assert payload["format"] == IntentSpec.model_json_schema()
        assert payload["options"] == {
            "temperature": 0.25,
            "seed": 7,
            "num_predict": 128,
        }
        assert payload["messages"][0] == {
            "role": "system",
            "content": REQUEST["system_prompt"],
        }
        assert payload["messages"][1]["role"] == "user"
        assert json.loads(payload["messages"][1]["content"]) == {
            "prompt_version": "test-version",
            "request_text": REQUEST["request_text"],
            "confirmed_answers": REQUEST["confirmed_answers"],
        }


def test_interpret_original_api_owns_client_and_uses_fixed_defaults(mock_clients):
    requests = []

    def handler(request):
        requests.append(request)
        return success_response()

    clients, settings = mock_clients(handler)
    actual = asyncio.run(ollama_provider.interpret(**REQUEST))

    assert actual.model_dump(mode="json") == EXPECTED
    assert len(clients) == 1 and clients[0].is_closed
    assert settings == [{"timeout": 120.0, "trust_env": False}]
    assert json.loads(requests[0].content)["options"] == {"temperature": 0.0, "seed": 0}


@pytest.mark.parametrize(
    ("failure", "error_type"),
    [
        ("http", httpx.HTTPStatusError),
        ("timeout", httpx.ReadTimeout),
        ("envelope", KeyError),
        ("json", json.JSONDecodeError),
        ("schema", pydantic.ValidationError),
    ],
)
def test_interpret_propagates_errors_and_closes_owned_client(
    mock_clients, failure, error_type
):
    def handler(request):
        if failure == "http":
            return httpx.Response(503, text="unavailable")
        if failure == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if failure == "envelope":
            return httpx.Response(200, json={})
        if failure == "json":
            return httpx.Response(200, text="invalid JSON")
        return httpx.Response(200, json={"message": {"content": "{}"}})

    clients, _ = mock_clients(handler)
    with pytest.raises(error_type):
        asyncio.run(ollama_provider.interpret(**REQUEST))
    assert len(clients) == 1 and clients[0].is_closed


def evaluation_args(tmp_path: Path, count: int) -> argparse.Namespace:
    cases = tmp_path / "cases.jsonl"
    cases.write_text(
        "".join(
            json.dumps(
                {
                    "id": f"case-{index}",
                    "category": "synthetic",
                    "request_text": REQUEST["request_text"],
                    "confirmed_answers": REQUEST["confirmed_answers"],
                    "expected": EXPECTED,
                },
                ensure_ascii=False,
            )
            + "\n"
            for index in range(count)
        ),
        encoding="utf-8",
    )
    # Keep the pre-existing Namespace shape to exercise programmatic compatibility.
    return argparse.Namespace(
        cases=cases,
        output=tmp_path / "results" / "predictions.jsonl",
        model=REQUEST["model"],
        base_url=REQUEST["base_url"],
        timeout=3.0,
    )


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_evaluation_reuses_client_flushes_errors_and_reports_summary(
    tmp_path, monkeypatch, mock_clients
):
    args = evaluation_args(tmp_path, 4)
    monkeypatch.setattr(evaluation, "ROOT", tmp_path)
    monkeypatch.setattr(prompt_registry, "ACTIVE_PROMPT_VERSION", "test-version")
    monkeypatch.setattr(evaluation, "load_active_prompt", lambda: "test-system")
    output = args.output
    args.cases = args.cases.relative_to(tmp_path)
    args.output = args.output.relative_to(tmp_path)
    requests = []

    def handler(request):
        # Reading during the next request proves previous rows were flushed.
        assert len(read_rows(output)) == len(requests)
        requests.append(request)
        if len(requests) == 2:
            return httpx.Response(500, text="failed")
        if len(requests) == 3:
            return httpx.Response(200, json={"message": {"content": "{}"}})
        return success_response()

    clients, settings = mock_clients(handler)
    asyncio.run(evaluation.run(args))

    assert len(requests) == 4
    assert len(clients) == 1 and clients[0].is_closed
    assert settings == [{"timeout": 3.0, "trust_env": False}]
    rows = read_rows(output)
    assert [row["case_id"] for row in rows] == [f"case-{i}" for i in range(4)]
    assert [row["general"]["passed"] for row in rows] == [True, False, False, True]
    assert rows[1]["error"].startswith("HTTPStatusError:")
    assert rows[2]["error"].startswith("ValidationError:")
    assert rows[1]["actual"] is None and rows[2]["actual"] is None
    assert rows[0]["error"] is None and rows[3]["error"] is None
    assert all(row["latency_seconds"] >= 0 for row in rows)
    summary = json.loads(output.with_suffix(".summary.json").read_text())
    assert summary == {
        "status": "completed",
        "total": 4,
        "schema_valid_rate": 0.5,
        "general_pass_rate": 0.5,
        "policy_pass_rate": 0.5,
        "model": REQUEST["model"],
        "cases": "cases.jsonl",
        "prompt_version": "test-version",
        "options": {"temperature": 0.0, "seed": 0},
    }
    for request in requests:
        payload = json.loads(request.content)
        assert payload["options"] == summary["options"]
        user = json.loads(payload["messages"][1]["content"])
        assert user["prompt_version"] == summary["prompt_version"]


def test_evaluation_cancellation_keeps_completed_rows_and_running_summary(
    tmp_path, monkeypatch, mock_clients
):
    args = evaluation_args(tmp_path, 3)
    args.output.parent.mkdir()
    summary_path = args.output.with_suffix(".summary.json")
    summary_path.write_text('{"total": 99}')
    monkeypatch.setattr(evaluation, "load_active_prompt", lambda: "test-system")
    requests = []

    def handler(request):
        assert json.loads(summary_path.read_text()) == {
            "status": "running",
            "model": args.model,
        }
        requests.append(request)
        if len(requests) == 2:
            assert len(read_rows(args.output)) == 1
            raise asyncio.CancelledError()
        return success_response()

    clients, _ = mock_clients(handler)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(evaluation.run(args))

    assert len(requests) == 2
    assert len(clients) == 1 and clients[0].is_closed
    assert [row["case_id"] for row in read_rows(args.output)] == ["case-0"]
    assert json.loads(summary_path.read_text())["status"] == "running"


def test_cli_generation_options_reach_request_and_summary(
    tmp_path, monkeypatch, mock_clients
):
    args = evaluation_args(tmp_path, 1)
    monkeypatch.setattr(evaluation, "load_active_prompt", lambda: "test-system")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_ollama_unified.py",
            "--cases",
            str(args.cases),
            "--output",
            str(args.output),
            "--model",
            args.model,
            "--base-url",
            args.base_url,
            "--temperature",
            "0.4",
            "--seed",
            "23",
            "--num-predict",
            "256",
        ],
    )
    requests = []

    def handler(request):
        requests.append(request)
        return success_response()

    mock_clients(handler)
    asyncio.run(evaluation.run(evaluation.parse_args()))
    expected_options = {"temperature": 0.4, "seed": 23, "num_predict": 256}
    assert json.loads(requests[0].content)["options"] == expected_options
    summary = json.loads(args.output.with_suffix(".summary.json").read_text())
    assert summary["options"] == expected_options


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--timeout", "0"),
        ("--timeout", "-1"),
        ("--timeout", "nan"),
        ("--timeout", "inf"),
        ("--timeout", "-inf"),
        ("--temperature", "-0.1"),
        ("--temperature", "nan"),
        ("--temperature", "inf"),
        ("--temperature", "-inf"),
        ("--seed", "-1"),
        ("--seed", "1.5"),
        ("--num-predict", "0"),
        ("--num-predict", "-1"),
        ("--num-predict", "1.5"),
    ],
)
def test_cli_rejects_invalid_generation_parameters(monkeypatch, capsys, flag, value):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_ollama_unified.py",
            "--cases",
            "cases.jsonl",
            "--output",
            "out.jsonl",
            "--model",
            "test-model",
            f"{flag}={value}",
        ],
    )
    with pytest.raises(SystemExit) as exc:
        evaluation.parse_args()
    assert exc.value.code == 2
    assert flag in capsys.readouterr().err


def test_cli_defaults_allow_greedy_decoding(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_ollama_unified.py",
            "--cases",
            "cases.jsonl",
            "--output",
            "out.jsonl",
            "--model",
            "test-model",
        ],
    )
    args = evaluation.parse_args()
    assert args.timeout == 120.0
    assert args.temperature == 0.0
    assert args.seed == 0
    assert args.num_predict is None


@pytest.mark.parametrize(
    ("script", "arguments", "model", "status"),
    [
        ("evaluate_ollama.sh", [], "qwen3.5:9b", 0),
        ("evaluate_ollama.sh", ["org/model:tag", "--seed", "7"], "org/model:tag", 0),
        ("evaluate_baseline.sh", ["--seed", "7"], "qwen3:0.6b", 0),
        ("evaluate_ollama.sh", [], "qwen3.5:9b", 17),
    ],
)
def test_shell_wrappers_from_unrelated_cwd(tmp_path, script, arguments, model, status):
    binary_dir = tmp_path / "fake bin"
    binary_dir.mkdir()
    log = tmp_path / "commands.jsonl"
    # Both commands are stubs: baseline's existing pull never downloads a model.
    stub = (
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "with open(os.environ['TEST_COMMAND_LOG'], 'a') as log:\n"
        "    log.write(json.dumps({'command': Path(sys.argv[0]).name, "
        "'cwd': os.getcwd(), 'args': sys.argv[1:]}) + '\\n')\n"
        "if Path(sys.argv[0]).name == 'uv':\n"
        "    sys.exit(int(os.environ['TEST_UV_STATUS']))\n"
    )
    for command in ("uv", "ollama"):
        executable = binary_dir / command
        executable.write_text(stub)
        executable.chmod(0o755)
    result = subprocess.run(
        ["bash", str(ROOT / "scripts" / script), *arguments],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{binary_dir}{os.pathsep}{os.environ['PATH']}",
            "TEST_COMMAND_LOG": str(log),
            "TEST_UV_STATUS": str(status),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == status, result.stderr
    commands = read_rows(log)
    if script == "evaluate_baseline.sh":
        assert commands.pop(0) == {
            "command": "ollama",
            "cwd": str(ROOT),
            "args": ["pull", "qwen3:0.6b"],
        }
    assert len(commands) == 1
    assert commands[0]["command"] == "uv"
    assert commands[0]["cwd"] == str(ROOT)
    output_name = model.replace("/", "_").replace(":", "_")
    expected_args = [
        "run",
        "--extra",
        "eval",
        "python",
        "scripts/evaluate_ollama_unified.py",
        "--cases",
        "data/eval/cases_dev.jsonl",
        "--model",
        model,
        "--output",
        f"outputs/ollama/{output_name}_dev.jsonl",
    ]
    if arguments:
        expected_args.extend(["--seed", "7"])
    assert commands[0]["args"] == expected_args
