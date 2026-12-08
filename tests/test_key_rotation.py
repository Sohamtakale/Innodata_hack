"""Multi-key rotation in ModelAdapter: switch on 429, drop on 401/403 (and Gemini's 400 API_KEY_INVALID),
rest a limited key for as long as the provider asks, and never mark the wrong key under concurrency."""

import threading
import time

import httpx
import pytest

from visionstress.models.base import ModelAdapter
from visionstress.models.providers import _retry_after


class Scripted(ModelAdapter):
    """Responds per key from a script: {key: [status, status, ...]} (last status repeats)."""

    provider = "fake"

    def __init__(self, script, retry_after=None, **kw):
        super().__init__("fake-model", "VS_TEST_KEYS", rpm=0, max_retries=1, **kw)
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[str] = []
        self.ra = retry_after

    def _request(self, prompt, image_b64):
        key = self.api_key()
        self.calls.append(key)
        seq = self.script[key]
        status = seq.pop(0) if len(seq) > 1 else seq[0]
        self._retry_after = self.ra if status == 429 else None
        payload = {"error": {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}} \
            if status == 400 else {"text": "ok"}
        return status, payload

    def _extract_text(self, payload):
        return payload["text"]


@pytest.fixture
def img(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(b"\x89PNG fake")
    return p


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)


def test_429_switches_to_next_key_immediately(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "a,b,c")
    m = Scripted({"a": [429], "b": [200], "c": [200]})
    r = m.generate("q", img)
    assert r.text == "ok" and m.calls == ["a", "b"]
    m.generate("q", img)
    assert m.calls[-1] == "b"  # sticks with the working key


def test_rejected_keys_are_dropped_for_the_run(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "a,b,c")
    m = Scripted({"a": [401], "b": [400], "c": [200]})  # 400 = Gemini's API_KEY_INVALID for old-format keys
    assert m.generate("q", img).text == "ok"
    assert m.calls == ["a", "b", "c"]
    p = Scripted({"a": [402], "b": [200]})  # 402 = that key's project has no prepaid credits left
    assert p.generate("q", img).text == "ok" and p.calls == ["a", "b"]
    m.keys._idx = 0  # even if pointed back at a dead key, it is skipped
    m.generate("q", img)
    assert m.calls[-1] == "c"


def test_limited_key_rests_for_retry_after_then_returns(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "a,b")
    m = Scripted({"a": [429, 200], "b": [200]}, retry_after=120)
    m.generate("q", img)
    assert m.keys._cool_until[0] - time.monotonic() > 100
    m.keys._cool_until[0] = 0  # cooldown over
    m.keys._idx = 0
    m.generate("q", img)
    assert m.calls[-1] == "a"


def test_single_key_keeps_old_backoff_behaviour(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "only")
    m = Scripted({"only": [429, 200]})
    assert m.generate("q", img).text == "ok" and m.calls == ["only", "only"]


def test_all_keys_dead_gives_a_clear_error(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "a,b")
    m = Scripted({"a": [401], "b": [403]})
    with pytest.raises(RuntimeError, match="rejected"):
        m.generate("q", img)


def test_concurrent_callers_mark_the_key_they_used(monkeypatch, img):
    monkeypatch.setenv("VS_TEST_KEYS", "a,b,c,d")
    m = Scripted({"a": [429], "b": [200], "c": [200], "d": [200]}, retry_after=300)
    out = []
    ts = [threading.Thread(target=lambda: out.append(m.generate("q", img).text)) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert out == ["ok"] * 8
    assert set(m.keys._cool_until) == {0}  # only key "a" was rate-limited
    assert not m.keys._dead


def _resp(headers=None):
    return httpx.Response(429, headers=headers or {})


def test_retry_after_header_and_gemini_body():
    assert _retry_after(_resp({"retry-after": "7"})) == 7
    body = {"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "41s"}]}}
    assert _retry_after(_resp(), body) == 41
    per_day = {"error": {"details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "12s"}]}}
    assert _retry_after(_resp(), per_day) == 3600
    assert _retry_after(_resp(), {"error": {"message": "slow down"}}) is None


def test_gemini_thinking_level_goes_into_the_request(monkeypatch):
    from visionstress.models.providers import GeminiAdapter

    sent = {}

    class Client:
        def post(self, url, json, headers):
            sent.update(json)
            class R:
                status_code, headers = 200, {}
                def json(self): return {"candidates": []}
            return R()

    monkeypatch.setenv("VS_TEST_GEMINI", "k")
    a = GeminiAdapter("gemini-x", "VS_TEST_GEMINI", params={"thinking_level": "low"})
    a.client = Client()
    a._request("q", "aW1n")
    assert sent["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    b = GeminiAdapter("gemini-x", "VS_TEST_GEMINI", params={"thinking_level": "low", "thinking_budget": 0})
    b.client = Client()
    with pytest.raises(ValueError):
        b._request("q", "aW1n")
