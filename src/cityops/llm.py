"""Gemini (Google AI Studio, free tier) through the Interactions REST API. One function, disk-cached.

Free tier: Google may use prompts and outputs to improve its products, so send only public or
synthetic text (never secrets, never the hand-written evaluation set).
Request/response shape from the official docs (aistudio.google.com/docs/structured-output and
/api-reference/interactions-api), checked 2026-11-27.
"""

import hashlib
import json
import os
import re
import time
from pathlib import Path

import httpx

from cityops import config

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF_SECONDS = 5
ATTEMPTS = 3  # worst case ~15 s of waiting, so a web request fails fast; evaluation re-runs resume from the cache


class LLMError(RuntimeError):
    pass


def model_name() -> str:
    return os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)


NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _numbers(obj) -> list[float]:
    if isinstance(obj, bool) or obj is None:
        return []
    if isinstance(obj, int | float):
        return [float(obj)]
    if isinstance(obj, dict):
        return [n for v in obj.values() for n in _numbers(v)] + [n for k in obj for n in _numbers(str(k))]
    if isinstance(obj, list | tuple):
        return [n for v in obj for n in _numbers(v)]
    return [float(m.replace(",", "")) for m in NUMBER.findall(str(obj))]


def unsupported_numbers(text: str, data) -> list[str]:
    """Numbers in LLM prose that do not appear in the source data (at the precision written, or as a percent).
    Integers 0-10 are allowed (\"top 3\", \"2 boroughs\")."""
    source = _numbers(data)
    bad = []
    for token in NUMBER.findall(text):
        value = float(token.replace(",", ""))
        decimals = len(token.split(".")[1]) if "." in token else 0
        if decimals == 0 and 0 <= value <= 10:
            continue
        if not any(round(s, decimals) == value or round(s * 100, decimals) == value for s in source):
            bad.append(token)
    return bad


def _output_text(resp: dict) -> str:
    texts = [c["text"] for step in resp.get("steps", []) if step.get("type") == "model_output"
             for c in step.get("content", []) if c.get("type") == "text"]
    if not texts:
        raise LLMError(f"no model_output text in response (top-level keys: {sorted(resp)})")
    return "".join(texts)


def generate_json(prompt: str, schema: dict, cache_dir: Path | None = None,
                  client: httpx.Client | None = None):
    """Return the model's JSON output for `prompt`, constrained to `schema`. Cached by (model, prompt, schema)."""
    model = model_name()
    cache_dir = cache_dir or config.DATA_DIR / "llm_cache"
    digest = hashlib.sha256(json.dumps([model, API_REVISION, prompt, schema], sort_keys=True).encode()).hexdigest()
    path = cache_dir / f"{digest}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["output"]

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise LLMError("GEMINI_API_KEY is not set: create a free key in Google AI Studio and put it in .env")
    body = {"model": model, "input": prompt,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema}}
    headers = {"x-goog-api-key": api_key, "Api-Revision": API_REVISION}
    own = client is None
    client = client or httpx.Client(timeout=120)
    try:
        for attempt in range(ATTEMPTS):
            r = client.post(URL, json=body, headers=headers)
            if r.status_code == 200:
                break
            if r.status_code not in RETRY_STATUS:
                raise LLMError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
            if attempt < ATTEMPTS - 1:  # no pointless wait after the last try
                time.sleep(BACKOFF_SECONDS * 2**attempt)
        else:
            raise LLMError(f"Gemini still rate-limited/unavailable after {ATTEMPTS} attempts (free-tier quota?)")
    finally:
        if own:
            client.close()

    text = _output_text(r.json())
    try:
        output = json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"model returned non-JSON output: {text[:200]!r}") from e
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")  # write then rename: a killed run never leaves a half-written cache entry
    tmp.write_text(json.dumps({"model": model, "api_revision": API_REVISION, "prompt": prompt, "output": output}),
                   encoding="utf-8")
    tmp.replace(path)
    return output
