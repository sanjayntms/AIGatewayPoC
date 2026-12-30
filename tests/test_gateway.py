"""Integration tests for Azure AI Gateway and Direct Azure OpenAI modes."""

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()

AIGATEWAY_BASE_URL = os.getenv("AIGATEWAY_BASE_URL", "").rstrip("/")
AIGATEWAY_API_KEY = os.getenv("AIGATEWAY_API_KEY", "")
AIGATEWAY_MODEL = os.getenv("AIGATEWAY_MODEL", "ntmsai/gpt-4o")

DIRECT_ENDPOINT = os.getenv("DIRECT_AZURE_OPENAI_ENDPOINT", "").rstrip("/")
DIRECT_API_KEY = os.getenv("DIRECT_AZURE_OPENAI_API_KEY", "")
DIRECT_DEPLOYMENT = os.getenv("DIRECT_AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
DIRECT_API_VERSION = os.getenv("DIRECT_AZURE_OPENAI_API_VERSION", "2024-10-21")


def _build_target(mode: str, deployment_override: str | None = None) -> tuple[str, dict[str, str], str]:
    """Return (url, headers, model) for the selected mode."""
    if mode == "direct":
        if not DIRECT_ENDPOINT or not DIRECT_API_KEY:
            pytest.skip("DIRECT_AZURE_OPENAI_ENDPOINT and DIRECT_AZURE_OPENAI_API_KEY must be set.")
        dep = deployment_override or DIRECT_DEPLOYMENT
        url = f"{DIRECT_ENDPOINT}/openai/deployments/{dep}/chat/completions?api-version={DIRECT_API_VERSION}"
        headers = {"Content-Type": "application/json", "api-key": DIRECT_API_KEY}
        return url, headers, dep

    if not AIGATEWAY_BASE_URL or not AIGATEWAY_API_KEY:
        pytest.skip("AIGATEWAY_BASE_URL and AIGATEWAY_API_KEY must be set.")
    url = f"{AIGATEWAY_BASE_URL}/chat/completions"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {AIGATEWAY_API_KEY}"}
    return url, headers, deployment_override or AIGATEWAY_MODEL


def test_chat_completion_succeeds(target_mode: str) -> None:
    """Verify normal chat completion succeeds in the selected mode."""
    url, headers, model = _build_target(target_mode)
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with the single word: OK"}],
        "max_tokens": 10,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, headers=headers, json=payload)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "choices" in body and len(body["choices"]) > 0


def test_unknown_model_or_deployment_returns_404(target_mode: str) -> None:
    """Verify unmapped model alias (gateway) or nonexistent deployment (direct) returns 404."""
    url, headers, model = _build_target(target_mode, deployment_override="nonexistent-alias")
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 10,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, headers=headers, json=payload)

    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"


def test_concurrent_requests(target_mode: str) -> None:
    """Send a small burst of concurrent requests in the selected mode."""
    url, headers, model = _build_target(target_mode)
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Say hello in one word."}],
        "max_tokens": 10,
    }

    def _call() -> int:
        with httpx.Client(timeout=30.0) as client:
            return client.post(url, headers=headers, json=payload).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(_call) for _ in range(5)]
        statuses = [f.result() for f in as_completed(futures)]

    assert any(code == 200 for code in statuses), f"All requests failed: {statuses}"
    assert all(code in (200, 429) for code in statuses), f"Unexpected status codes: {statuses}"
