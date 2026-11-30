from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest

from app.clients.lock import OLLAMA_ADVISORY_LOCK_KEY, acquire_llm_lock
from app.clients.ollama import (
    FakeLLMClient,
    LLMBusyError,
    LLMClientError,
    OllamaClient,
)
from app.config import Settings
from app.schemas.day_facts import DayFacts
from app.services.narrative_service import NarrativeService


def test_fake_llm_client():
    client = FakeLLMClient(canned_responses=["First response", "Second response"])
    r1 = client.generate("Prompt 1")
    assert r1.text == "First response"
    assert client.call_count == 1

    r2 = client.generate("Prompt 2")
    assert r2.text == "Second response"
    assert client.call_count == 2

    # Exhausted canned responses fallback to default
    r3 = client.generate("Prompt 3")
    assert r3.text == "Worked on project tasks today."
    assert client.call_count == 3


def test_ollama_client_mock_transport():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        return httpx.Response(
            200,
            json={
                "response": "Summary text here.",
                "total_duration": 150_000_000,  # 150ms
                "load_duration": 20_000_000,    # 20ms
                "prompt_eval_count": 45,
                "eval_count": 12,
            },
        )

    transport = httpx.MockTransport(handler)
    settings = Settings(ollama_base_url="http://mock-ollama:11434", ollama_model="qwen2.5:1.5b")
    client = OllamaClient(settings=settings, transport=transport)

    resp = client.generate("Hello Ollama")
    assert resp.text == "Summary text here."
    assert resp.latency_ms == 150
    assert resp.load_ms == 20
    assert resp.prompt_tokens == 45
    assert resp.output_tokens == 12


def test_ollama_client_retry_and_failure():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500, text="Internal Error")

    transport = httpx.MockTransport(handler)
    settings = Settings(ollama_base_url="http://mock-ollama:11434", ollama_timeout_seconds=5.0)
    client = OllamaClient(settings=settings, transport=transport)

    with pytest.raises(LLMClientError):
        client.generate("Test failure")

    assert calls == 2  # Bounded retry: 1 initial + 1 retry


def test_llm_lock_in_process_concurrency():
    # Verify in-process lock serializes threads
    active = 0
    max_active = 0
    lock = threading.Lock()

    def worker():
        nonlocal active, max_active
        with acquire_llm_lock(conn=None, timeout_seconds=2.0):
            with lock:
                active += 1
                if active > max_active:
                    max_active = active
            time.sleep(0.05)
            with lock:
                active -= 1

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert max_active == 1


def test_llm_lock_timeout():
    def holder():
        with acquire_llm_lock(conn=None, timeout_seconds=1.0):
            time.sleep(0.3)

    t = threading.Thread(target=holder)
    t.start()
    time.sleep(0.05)

    with pytest.raises(LLMBusyError):
        # Request with very short timeout should fail because holder holds the lock
        with acquire_llm_lock(conn=None, timeout_seconds=0.05):
            pass

    t.join()


def test_llm_lock_db_advisory_mock():
    # Mock psycopg Connection
    conn = MagicMock()
    cursor = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cursor

    # First attempt acquires
    cursor.fetchone.return_value = {"acquired": True, "released": True}

    with acquire_llm_lock(conn=conn, timeout_seconds=1.0):
        pass

    cursor.execute.assert_any_call("SELECT pg_try_advisory_lock(%s) AS acquired;", (OLLAMA_ADVISORY_LOCK_KEY,))
    cursor.execute.assert_any_call("SELECT pg_advisory_unlock(%s) AS released;", (OLLAMA_ADVISORY_LOCK_KEY,))


def test_narrative_service_flow():
    facts = DayFacts(
        employee="Alice Smith",
        date="2026-11-25",
        active_sec=14400,  # 4h
        idle_sec=3600,     # 1h
        total_commits=0,
        total_fixed=0,
        total_open=0,
    )

    valid_narrative = "Alice Smith worked for 4 hours with 1 hour of idle time. No commits were recorded on 2026-11-25."
    client = FakeLLMClient(canned_responses=[valid_narrative])
    settings = Settings(narrative_enabled=True, narrative_max_attempts=2)
    service = NarrativeService(conn=None, client=client, settings=settings)

    result = service.generate(facts)
    assert result.status == "ok"
    assert result.narrative == valid_narrative


def test_narrative_service_disabled():
    facts = DayFacts(
        employee="Alice",
        date="2026-11-25",
        active_sec=3600,
        idle_sec=0,
    )
    client = FakeLLMClient()
    settings = Settings(narrative_enabled=False)
    service = NarrativeService(conn=None, client=client, settings=settings)

    result = service.generate(facts)
    assert result.status == "skipped"
    assert result.narrative is None
    assert client.call_count == 0


def test_narrative_service_retry_on_invalid():
    facts = DayFacts(
        employee="Alice Smith",
        date="2026-11-25",
        active_sec=7200,
        idle_sec=1800,
    )
    # Attempt 1: hallucinated number 9999
    # Attempt 2: valid grounded output
    client = FakeLLMClient(
        canned_responses=[
            "Alice completed 9999 tasks today.",
            "Alice Smith was active for 2 hours on 2026-11-25.",
        ]
    )
    settings = Settings(narrative_enabled=True, narrative_max_attempts=2)
    service = NarrativeService(conn=None, client=client, settings=settings)

    result = service.generate(facts)
    assert result.status == "ok"
    assert client.call_count == 2
    assert "2 hours" in (result.narrative or "")
