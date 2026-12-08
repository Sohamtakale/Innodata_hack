"""'Ask the models' plumbing with fake adapters (no network): parallel answers, scoring, cache, follow-ups, caps."""

import json

import pytest

from visionstress import live, live_models
from visionstress.models.base import ModelResponse
from visionstress.models.cache import ResponseCache


class Fake:
    def __init__(self, provider, reply):
        self.provider, self.model_id, self.reply, self.calls = provider, f"{provider}-fake", reply, 0

    def generate(self, prompt, image):
        self.calls += 1
        return ModelResponse(self.reply(prompt), 12.0)


@pytest.fixture
def task(tmp_path):
    return live.generate_one(tmp_path, "bar", "medium", 42), tmp_path


def test_both_models_answer_and_are_scored(task, tmp_path):
    t, root = task
    ads = {"gemini": Fake("gemini", lambda p: json.dumps({"answer": t.expected_answer, "status": "ANSWERED"})),
           "groq": Fake("groq", lambda p: json.dumps({"answer": "nonsense", "status": "ANSWERED"}))}
    cache = ResponseCache(tmp_path / "c.jsonl")
    res = {r["provider"]: r for r in live_models.ask(t, root / t.image_path, ads, cache=cache)}
    assert res["gemini"]["correct"] is True and res["gemini"]["source"] == "live"
    assert res["groq"]["correct"] is False and res["groq"]["failure_category"]
    again = {r["provider"]: r for r in live_models.ask(t, root / t.image_path, ads, cache=cache)}
    assert all(r["source"] == "cached" for r in again.values())
    assert ads["gemini"].calls == 1 and ads["groq"].calls == 1


def test_followup_is_answered_not_scored(task, tmp_path):
    t, root = task
    ads = {"groq": Fake("groq", lambda p: json.dumps({"answer": "South", "explanation": "shortest bar"}))}
    r = next(live_models.ask(t, root / t.image_path, ads, question="Which is lowest?",
                             cache=ResponseCache(tmp_path / "c.jsonl")))
    assert r["answer"] == "South" and r["explanation"] == "shortest bar" and "correct" not in r
    assert "Which is lowest?" in live_models.FOLLOWUP_PROMPT.format(question="Which is lowest?")


def test_errors_are_returned_not_raised(task, tmp_path):
    t, root = task

    class Boom(Fake):
        def generate(self, prompt, image):
            raise RuntimeError("every key in GROQ_API_KEY was rejected (401/403)")

    r = next(live_models.ask(t, root / t.image_path, {"groq": Boom("groq", None)},
                             cache=ResponseCache(tmp_path / "c.jsonl")))
    assert "rejected" in r["error"]


def test_daily_cap_blocks_live_calls_but_not_cache(task, tmp_path, monkeypatch):
    t, root = task
    monkeypatch.setattr(live_models, "CAP", live_models.DailyCap(0))
    ads = {"groq": Fake("groq", lambda p: json.dumps({"answer": 1}))}
    r = next(live_models.ask(t, root / t.image_path, ads, cache=ResponseCache(tmp_path / "c.jsonl")))
    assert r["source"] == "limit" and ads["groq"].calls == 0


def test_demo_adapters_use_interactive_settings(monkeypatch):
    ads = live_models.load_adapters()
    assert set(ads) == {"gemini", "groq"}
    assert all(a.max_retries == 2 and a.timeout_s == 90 for a in ads.values())
    # the live chat uses Flash-Lite for speed, and remembers which model the benchmark actually scored
    assert ads["gemini"].model_id == "gemini-3.5-flash-lite"
    assert ads["gemini"].benchmark_model_id == "gemini-3.5-flash"
    assert ads["groq"].model_id == ads["groq"].benchmark_model_id
    assert ads["gemini"].params.get("max_output_tokens")  # configured params survive the overrides
