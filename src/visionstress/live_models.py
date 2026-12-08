"""Live model calls for the dashboard's "Ask the models" step.

The same image and the same benchmark prompt go to Gemini and Groq in parallel. Each answer is scored with the
deterministic scorer used for the benchmark. Free-text follow-up questions are answered but not scored, since there
is no ground truth for them.

Safety for a public demo:
- API keys come only from environment variables (comma-separated lists rotate on 429).
- One request at a time per provider (ModelAdapter's call lock), so concurrent visitors share the key pool safely.
- A process-wide daily cap on model calls; per-visitor limits are enforced by the UI.
- Responses are cached in a demo-only cache, so asking the same thing twice is instant and does not touch the
  committed benchmark cache.
"""

from __future__ import annotations

import datetime as dt
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterator

import yaml

from .eval.prompts import build_prompt
from .eval.scoring import extract_json, parse_response, score
from .models.base import ModelAdapter
from .models.cache import ResponseCache, cache_key, image_digest
from .models.providers import build_adapter
from .schema import Task
from .versions import PROMPT_VERSION

ROOT = Path(__file__).resolve().parents[2]
DEMO_OVERRIDES = {"rpm": 30, "max_retries": 2, "timeout_s": 90}
# The benchmark scored gemini-3.5-flash, but free-tier requests for it queue on Google's side for 15-90 s even for
# a one-word reply. The live demo uses its Flash-Lite sibling (1-9 s, 6/6 correct on our spot check); the UI says so.
DEMO_MODELS = {"gemini": os.environ.get("VS_LIVE_GEMINI_MODEL", "gemini-3.5-flash-lite"),
               "groq": os.environ.get("VS_LIVE_GROQ_MODEL", "")}
DAILY_CAP = int(os.environ.get("VS_LIVE_DAILY_CAP", "300"))
DISPLAY = {"gemini": "Gemini", "groq": "Groq · Qwen"}

FOLLOWUP_PROMPT = """You are given an image of a chart or diagram and a question about it.
Answer using ONLY information that is visible in the image. Keep it short.

Respond with exactly one JSON object and nothing else:
{{"answer": <your short answer>, "explanation": "<one sentence>"}}

Question: {question}"""


class DailyCap:
    """Thread-safe count of live model calls per UTC day, shared by every visitor of this server process."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day = None
        self._n = 0
        self._lock = threading.Lock()

    def take(self, n: int = 1) -> bool:
        with self._lock:
            today = dt.datetime.now(dt.timezone.utc).date()
            if today != self._day:
                self._day, self._n = today, 0
            if self._n + n > self.limit:
                return False
            self._n += n
            return True

    def remaining(self) -> int:
        with self._lock:
            today = dt.datetime.now(dt.timezone.utc).date()
            return self.limit if today != self._day else max(0, self.limit - self._n)


CAP = DailyCap(DAILY_CAP)
_CACHE: ResponseCache | None = None
_CACHE_LOCK = threading.Lock()


def demo_cache() -> ResponseCache:
    global _CACHE
    with _CACHE_LOCK:
        if _CACHE is None:
            path = os.environ.get("VS_LIVE_CACHE") or str(Path(tempfile.gettempdir()) / "vstress_live_cache.jsonl")
            _CACHE = ResponseCache(Path(path))
        return _CACHE


def keys_configured() -> dict[str, bool]:
    return {p: bool(os.environ.get(env, "").strip()) for p, env in (("gemini", "GEMINI_API_KEY"),
                                                                     ("groq", "GROQ_API_KEY"))}


def load_adapters(cfg_path: Path | None = None, overrides: dict | None = None) -> dict[str, ModelAdapter]:
    """The benchmark's two models (configs/models.yaml), tuned for interactive use."""
    cfg = yaml.safe_load(Path(cfg_path or ROOT / "configs" / "models.yaml").read_text())
    out = {}
    for m in cfg["models"]:
        spec = {**m, **(overrides if overrides is not None else DEMO_OVERRIDES)}
        if overrides is None and DEMO_MODELS.get(m["provider"]):
            spec["model_id"] = DEMO_MODELS[m["provider"]]
        a = build_adapter(spec)
        a.benchmark_model_id = m["model_id"]
        out[m["provider"]] = a
    return out


def _call(adapter: ModelAdapter, task: Task | None, image: Path, prompt: str, condition: str,
          cache: ResponseCache) -> dict:
    key = cache_key(adapter.provider, adapter.model_id, PROMPT_VERSION, condition, prompt, image_digest(image))
    hit = cache.get(key)
    if hit is not None:
        text, latency, err, source = hit["raw_response"], hit.get("latency_ms"), None, "cached"
    elif not CAP.take():
        return {"provider": adapter.provider, "model_id": adapter.model_id, "error":
                "The demo's daily limit of live model calls is used up. Cached answers still work.",
                "source": "limit"}
    else:
        try:
            resp = adapter.generate(prompt, image)
        except Exception as e:  # noqa: BLE001 - e.g. every key rejected; shown to the user
            return {"provider": adapter.provider, "model_id": adapter.model_id, "error": str(e), "source": "live"}
        text, latency, err, source = resp.text, resp.latency_ms, resp.error, "live"
        if not err:
            cache.put({"key": key, "provider": adapter.provider, "model_id": adapter.model_id,
                       "task_id": task.task_id if task else None, "condition": condition,
                       "prompt_version": PROMPT_VERSION, "raw_response": text, "latency_ms": latency,
                       "error": None, "source": "live"})
    out = {"provider": adapter.provider, "model_id": adapter.model_id, "raw_response": text,
           "latency_ms": latency, "error": err, "source": source}
    if err:
        return out
    if condition == "followup":
        obj = extract_json(text or "") or {}
        out["answer"] = obj.get("answer", text)
        out["explanation"] = obj.get("explanation")
        return out
    parsed, status = parse_response(text, condition)
    correct, outcome, failure = score(task, parsed, status)
    out.update(answer=parsed, status=status, correct=correct, outcome=outcome, failure_category=failure)
    return out


def ask(task: Task, image: Path, adapters: dict[str, ModelAdapter], question: str | None = None,
        cache: ResponseCache | None = None) -> Iterator[dict]:
    """Ask every model about ``image`` in parallel; yields each result as soon as that model answers.

    ``question=None`` sends the task's own benchmark prompt (condition A) and scores the answer against the ground
    truth; a free-text ``question`` is a follow-up and is not scored.
    """
    cache = demo_cache() if cache is None else cache
    if question is None:
        prompt, condition = build_prompt(task, "A"), "A"
    else:
        prompt, condition = FOLLOWUP_PROMPT.format(question=question.strip()), "followup"
    with ThreadPoolExecutor(max_workers=max(1, len(adapters))) as ex:
        futs = [ex.submit(_call, a, task, Path(image), prompt, condition, cache) for a in adapters.values()]
        for f in as_completed(futs):
            yield f.result()
