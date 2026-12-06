"""Common multimodal model adapter interface (PRD F8)."""

from __future__ import annotations

import base64
import os
import random
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx


@dataclass
class ModelResponse:
    text: str | None
    latency_ms: float | None
    error: str | None = None
    raw: dict = field(default_factory=dict)
    http_status: int | None = None


class RateLimiter:
    def __init__(self, rpm: float):
        self.interval = 60.0 / rpm if rpm else 0.0
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._last + self.interval - now
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


class ModelAdapter:
    provider: str = "base"

    def __init__(self, model_id: str, api_key_env: str, rpm: float = 10, timeout_s: float = 90,
                 max_retries: int = 5, params: dict | None = None):
        self.model_id = model_id
        self.api_key_env = api_key_env
        self.limiter = RateLimiter(rpm)
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.params = params or {}
        self.client = httpx.Client(timeout=timeout_s)

    @property
    def name(self) -> str:
        return f"{self.provider}/{self.model_id}"

    def api_key(self) -> str:
        k = os.environ.get(self.api_key_env, "").strip()
        if not k:
            raise RuntimeError(f"{self.api_key_env} is not set (use --offline to evaluate from cache)")
        return k

    def config(self) -> dict:
        return {"provider": self.provider, "model_id": self.model_id, **self.params}

    def _request(self, prompt: str, image_b64: str) -> tuple[int, dict]:  # pragma: no cover - provider specific
        raise NotImplementedError

    def _extract_text(self, payload: dict) -> str:  # pragma: no cover - provider specific
        raise NotImplementedError

    def generate(self, prompt: str, image_path: Path) -> ModelResponse:
        image_b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        last_err = None
        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            t0 = time.perf_counter()
            try:
                status, payload = self._request(prompt, image_b64)
            except httpx.HTTPError as exc:
                last_err, status, payload = f"transport error: {exc!r}", None, {}
            latency = (time.perf_counter() - t0) * 1000
            if status == 200:
                try:
                    return ModelResponse(self._extract_text(payload), latency, raw=_trim(payload), http_status=200)
                except (KeyError, IndexError, TypeError) as exc:
                    return ModelResponse(None, latency, error=f"unexpected payload: {exc!r}", raw=_trim(payload),
                                         http_status=200)
            if status is not None:
                last_err = f"HTTP {status}: {str(payload)[:300]}"
                if status not in (408, 409, 429, 500, 502, 503, 504):
                    return ModelResponse(None, latency, error=last_err, raw=_trim(payload), http_status=status)
            # exponential backoff with jitter for retryable errors
            time.sleep(min(60.0, (2 ** attempt) * 2 + random.random()))
        return ModelResponse(None, None, error=f"gave up after retries: {last_err}")


def _trim(payload: dict) -> dict:
    """Keep usage metadata and finish reasons; drop nothing the analysis needs."""
    keep = {}
    for k in ("usage", "usageMetadata", "modelVersion", "model", "id", "responseId"):
        if k in payload:
            keep[k] = payload[k]
    try:
        if "candidates" in payload:
            keep["finishReason"] = payload["candidates"][0].get("finishReason")
        if "choices" in payload:
            keep["finish_reason"] = payload["choices"][0].get("finish_reason")
    except (IndexError, AttributeError):
        pass
    return keep
