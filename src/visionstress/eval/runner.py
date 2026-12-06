"""Evaluation engine (PRD F8/F10): submit -> store raw -> parse -> normalise -> score -> record.

* online mode: cache hit -> reuse (source='cache'); miss -> live call, cached (source='live')
* offline mode: cache only; misses are recorded as outcome 'missing' and excluded from metrics
Providers run concurrently (one thread each); calls within a provider are rate-limited.
"""

from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..models.base import ModelAdapter
from ..models.cache import ResponseCache, cache_key, image_digest
from ..models.providers import MockAdapter
from ..schema import G_ABSTENTION, PASS, EvalRecord, Task
from ..versions import PROMPT_VERSION, SCORING_VERSION
from .prompts import build_prompt
from .scoring import parse_response, score


def conditions_for(task: Task) -> list[str]:
    """Condition A everywhere; Condition B (no abstention option) on the abstention set."""
    return ["A", "B"] if task.group == G_ABSTENTION else ["A"]


def eligible(tasks: list[Task]) -> list[Task]:
    return [t for t in tasks if t.validation_status == PASS]


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def evaluate_one(task: Task, root: Path, adapter: ModelAdapter, cache: ResponseCache, condition: str,
                 run_id: str, offline: bool) -> EvalRecord:
    prompt = build_prompt(task, condition)
    img = root / task.image_path
    key = cache_key(adapter.provider, adapter.model_id, PROMPT_VERSION, condition, prompt, image_digest(img))
    hit = cache.get(key)
    if hit is not None:
        text, latency, source, err = hit["raw_response"], hit.get("latency_ms"), "cache", None
    elif offline:
        return EvalRecord(run_id, task.task_id, adapter.model_id, adapter.provider, condition, PROMPT_VERSION,
                          SCORING_VERSION, None, None, "MISSING", None, "missing", None, None, "missing",
                          error="no cached response (offline mode)", timestamp=_now(), model_config=adapter.config())
    else:
        if isinstance(adapter, MockAdapter):
            adapter.register(prompt, task)
        resp = adapter.generate(prompt, img)
        text, latency, err = resp.text, resp.latency_ms, resp.error
        source = "mock" if isinstance(adapter, MockAdapter) else "live"
        cache.put({"key": key, "provider": adapter.provider, "model_id": adapter.model_id, "task_id": task.task_id,
                   "condition": condition, "prompt_version": PROMPT_VERSION, "raw_response": text,
                   "latency_ms": latency, "error": err, "http_status": resp.http_status, "meta": resp.raw,
                   "timestamp": _now(), "source": source})
    parsed, status = parse_response(text, condition)
    correct, outcome, fcat = score(task, parsed, status)
    return EvalRecord(run_id, task.task_id, adapter.model_id, adapter.provider, condition, PROMPT_VERSION,
                      SCORING_VERSION, text, parsed, status, correct, outcome, fcat, latency, source,
                      error=err, timestamp=_now(), model_config=adapter.config())


def run_evaluation(tasks: list[Task], root: Path, adapters: list[ModelAdapter], cache: ResponseCache, run_id: str,
                   offline: bool, log=print, progress_every: int = 50) -> list[EvalRecord]:
    jobs = [(t, c) for t in eligible(tasks) for c in conditions_for(t)]

    def run_for(adapter: ModelAdapter) -> list[EvalRecord]:
        recs = []
        for i, (t, c) in enumerate(jobs, 1):
            recs.append(evaluate_one(t, root, adapter, cache, c, run_id, offline))
            if i % progress_every == 0 or i == len(jobs):
                n_live = sum(r.source == "live" for r in recs)
                n_err = sum(r.outcome == "error" for r in recs)
                log(f"[eval] {adapter.name}: {i}/{len(jobs)} (live calls {n_live}, errors {n_err})")
        return recs

    with ThreadPoolExecutor(max_workers=max(1, len(adapters))) as ex:
        results = list(ex.map(run_for, adapters))
    return [r for rs in results for r in rs]
