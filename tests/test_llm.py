import json

import httpx
import pytest

from cityops import llm

SCHEMA = {"type": "array", "items": {"type": "string"}}


def mock(responses):
    calls = []

    def handler(request):
        calls.append(request)
        status, body = responses[min(len(calls) - 1, len(responses) - 1)]
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def ok(text):
    return 200, {"id": "x", "status": "completed",
                 "steps": [{"type": "user_input"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "BACKOFF_SECONDS", 0)


def test_parses_and_caches(tmp_path):
    client, calls = mock([ok('["pothole on 5th ave"]')])
    assert llm.generate_json("p", SCHEMA, tmp_path, client) == ["pothole on 5th ave"]
    assert llm.generate_json("p", SCHEMA, tmp_path, client) == ["pothole on 5th ave"]
    assert len(calls) == 1
    req = json.loads(calls[0].content)
    assert req["response_format"]["schema"] == SCHEMA and calls[0].headers["x-goog-api-key"] == "test-key"
    assert "test-key" not in next(tmp_path.iterdir()).read_text()  # key never cached


def test_retries_429_then_succeeds(tmp_path):
    client, calls = mock([(429, {}), ok("[]")])
    assert llm.generate_json("p", SCHEMA, tmp_path, client) == []
    assert len(calls) == 2


def test_gives_up_after_attempts(tmp_path, monkeypatch):
    slept = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    client, calls = mock([(429, {})])
    with pytest.raises(llm.LLMError, match="after 3 attempts"):
        llm.generate_json("p", SCHEMA, tmp_path, client)
    assert len(calls) == llm.ATTEMPTS and len(slept) == llm.ATTEMPTS - 1  # no wait after the last try
    assert not list(tmp_path.iterdir())  # nothing cached on failure


def test_errors(tmp_path, monkeypatch):
    client, _ = mock([(400, {"error": "bad"})])
    with pytest.raises(llm.LLMError, match="400"):
        llm.generate_json("p", SCHEMA, tmp_path, client)
    client, _ = mock([ok("not json")])
    with pytest.raises(llm.LLMError, match="non-JSON"):
        llm.generate_json("q", SCHEMA, tmp_path, client)
    client, _ = mock([(200, {"steps": []})])
    with pytest.raises(llm.LLMError, match="model_output"):
        llm.generate_json("r", SCHEMA, tmp_path, client)
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.generate_json("s", SCHEMA, tmp_path)
