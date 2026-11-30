from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Protocol, runtime_checkable

import httpx

from app.config import Settings, get_settings


@dataclass
class LLMResponse:
    text: str
    model: str
    latency_ms: int = 0
    load_ms: int = 0
    prompt_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    raw: Dict[str, Any] = field(default_factory=dict)


class LLMBusyError(Exception):
    """Raised when the LLM lock cannot be acquired within the timeout."""


class LLMClientError(Exception):
    """Raised when the LLM client call fails or returns an error."""


@runtime_checkable
class LLMClient(Protocol):
    def generate(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        keep_alive: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        """Generate text from a prompt."""
        ...


class OllamaClient:
    """Ollama API client using httpx.

    Enforces non-streaming requests to /api/generate, parses timing and token stats,
    and supports one bounded retry on transport error.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    def generate(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        keep_alive: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        model_name = model or self.settings.ollama_model
        temp = temperature if temperature is not None else self.settings.ollama_temperature
        predict = num_predict if num_predict is not None else self.settings.ollama_num_predict
        ctx = num_ctx if num_ctx is not None else self.settings.ollama_num_ctx
        thread = num_thread if num_thread is not None else self.settings.ollama_num_thread
        alive = keep_alive or self.settings.ollama_keep_alive
        req_timeout = timeout if timeout is not None else self.settings.ollama_timeout_seconds

        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "keep_alive": alive,
            "options": {
                "temperature": temp,
                "num_predict": predict,
                "num_ctx": ctx,
                "num_thread": thread,
            },
        }

        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/generate"
        start_time = time.perf_counter()

        client_kwargs: Dict[str, Any] = {"timeout": req_timeout}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport

        resp_data: Optional[Dict[str, Any]] = None
        last_exc: Optional[Exception] = None

        # Bounded retry: up to 2 attempts (1 initial + 1 retry)
        for attempt in range(2):
            try:
                with httpx.Client(**client_kwargs) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    resp_data = resp.json()
                    break
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                raise LLMClientError(f"Ollama request failed after retry: {exc}") from exc

        if resp_data is None:
            raise LLMClientError(f"Ollama request failed: {last_exc}")

        total_wall_ms = int((time.perf_counter() - start_time) * 1000)

        # Parse Ollama timings (reported in nanoseconds)
        # total_duration, load_duration, prompt_eval_count, eval_count
        total_duration_ns = resp_data.get("total_duration")
        if total_duration_ns is not None:
            latency_ms = int(total_duration_ns / 1_000_000)
        else:
            latency_ms = total_wall_ms

        load_duration_ns = resp_data.get("load_duration", 0)
        load_ms = int(load_duration_ns / 1_000_000) if load_duration_ns else 0

        text = resp_data.get("response", "")
        prompt_tokens = resp_data.get("prompt_eval_count")
        output_tokens = resp_data.get("eval_count")

        return LLMResponse(
            text=text,
            model=model_name,
            latency_ms=latency_ms,
            load_ms=load_ms,
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            raw=resp_data,
        )


class FakeLLMClient:
    """In-memory fake client for testing without network/Ollama."""

    def __init__(
        self,
        canned_responses: Optional[list[str]] = None,
        default_response: str = "Worked on project tasks today.",
    ) -> None:
        self.canned_responses = list(canned_responses or [])
        self.default_response = default_response
        self.call_count = 0
        self.history: list[dict[str, Any]] = []

    def generate(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        keep_alive: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        self.call_count += 1
        self.history.append({"prompt": prompt, "model": model})

        if self.canned_responses:
            text = self.canned_responses.pop(0)
        else:
            text = self.default_response

        return LLMResponse(
            text=text,
            model=model or "qwen2.5:1.5b",
            latency_ms=10,
            load_ms=2,
            prompt_tokens=len(prompt.split()),
            output_tokens=len(text.split()),
            raw={"response": text},
        )
