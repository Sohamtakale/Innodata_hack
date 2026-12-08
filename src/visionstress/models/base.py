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


class KeyPool:
    """Several API keys for one provider, given comma-separated in one env var.

    Sticks with the current key until it is rate-limited (429) or rejected (401/403),
    then switches to the next usable key at once. A 429'd key cools down (Retry-After,
    else ``cooldown_s``); a rejected key is dropped for the rest of the run.
    """

    def __init__(self, env_name: str, cooldown_s: float = 60.0):
        self.env_name = env_name
        self.cooldown_s = cooldown_s
        self._keys: list[str] | None = None
        self._idx = 0
        self._cool_until: dict[int, float] = {}
        self._dead: set[int] = set()
        self._lock = threading.Lock()

    def _load(self) -> list[str]:
        if self._keys is None:
            raw = os.environ.get(self.env_name, "")
            self._keys = list(dict.fromkeys(k.strip() for k in raw.split(",") if k.strip()))
            if not self._keys:
                raise RuntimeError(f"{self.env_name} is not set (use --offline to evaluate from cache)")
        return self._keys

    def __len__(self) -> int:
        return len(self._load())

    def current(self) -> str:
        return self.acquire()[1]

    def acquire(self) -> tuple[int, str]:
        """(index, key) to use now; waits only if every live key is cooling down. Callers report problems
        against the returned index, so a concurrent switch by another thread never marks the wrong key."""
        while True:
            with self._lock:
                keys = self._load()
                live = [i for i in range(len(keys)) if i not in self._dead]
                if not live:
                    raise RuntimeError(f"every key in {self.env_name} was rejected (401/403)")
                now = time.monotonic()
                n = len(keys)
                for step in range(n):
                    i = (self._idx + step) % n
                    if i in live and self._cool_until.get(i, 0.0) <= now:
                        self._idx = i
                        return i, keys[i]
                wait = min(self._cool_until[i] for i in live) - now
            time.sleep(max(0.5, wait))

    def mark_limited(self, idx: int | None = None, retry_after: float | None = None) -> None:
        with self._lock:
            idx = self._idx if idx is None else idx
            self._cool_until[idx] = time.monotonic() + (retry_after or self.cooldown_s)
            if self._idx == idx:
                self._idx = (idx + 1) % len(self._load())

    def mark_dead(self, idx: int | None = None) -> None:
        with self._lock:
            idx = self._idx if idx is None else idx
            self._dead.add(idx)
            if self._idx == idx:
                self._idx = (idx + 1) % len(self._load())

    def label(self, idx: int | None = None) -> str:
        return f"key {(self._idx if idx is None else idx) + 1}/{len(self._load())}"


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
        self.keys = KeyPool(api_key_env, cooldown_s=float(self.params.get("key_cooldown_s", 60)))
        self._retry_after: float | None = None
        self._key_idx: int | None = None
        # One request at a time per adapter: the dashboard shares adapters across sessions, and _key_idx /
        # _retry_after describe the request in flight. The eval runner already uses one thread per provider.
        self._call_lock = threading.Lock()

    @property
    def name(self) -> str:
        return f"{self.provider}/{self.model_id}"

    def api_key(self) -> str:
        self._key_idx, key = self.keys.acquire()
        return key

    def config(self) -> dict:
        return {"provider": self.provider, "model_id": self.model_id, **self.params}

    def _request(self, prompt: str, image_b64: str) -> tuple[int, dict]:  # pragma: no cover - provider specific
        raise NotImplementedError

    def _extract_text(self, payload: dict) -> str:  # pragma: no cover - provider specific
        raise NotImplementedError

    def generate(self, prompt: str, image_path: Path) -> ModelResponse:
        with self._call_lock:
            return self._generate(prompt, image_path)

    def _generate(self, prompt: str, image_path: Path) -> ModelResponse:
        image_b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        last_err = None
        attempt = 0
        switches = 0
        while attempt <= self.max_retries:
            self.limiter.wait()
            self._retry_after = None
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
                # Another key may still have quota (429) or be valid (401/403): switch with no
                # backoff. Capped at a few passes over the pool so a hard outage still ends.
                # 402 = the key's project has run out of prepaid credits: as useless as a revoked key for this run
                bad_key = status in (401, 402, 403) or (status == 400 and "API_KEY_INVALID" in str(payload))
                if (status == 429 or bad_key) and len(self.keys) > 1 and switches < 3 * len(self.keys):
                    was = self.keys.label(self._key_idx)
                    if status == 429:
                        self.keys.mark_limited(self._key_idx, self._retry_after)
                    else:
                        self.keys.mark_dead(self._key_idx)
                    switches += 1
                    print(f"[{self.name}] HTTP {status} on {was} -> switching to next key", flush=True)
                    continue
                if status not in (408, 409, 429, 500, 502, 503, 504):
                    return ModelResponse(None, latency, error=last_err, raw=_trim(payload), http_status=status)
            # exponential backoff with jitter for retryable errors
            time.sleep(min(60.0, (2 ** attempt) * 2 + random.random()))
            attempt += 1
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
