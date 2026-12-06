"""Provider adapters: Google Gemini and Groq (thin REST clients, no vendor SDKs) + a mock."""

from __future__ import annotations

import hashlib
import json

from .base import ModelAdapter, ModelResponse

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GeminiAdapter(ModelAdapter):
    provider = "gemini"

    def _request(self, prompt, image_b64):
        gen = {"temperature": 0.0, "maxOutputTokens": int(self.params.get("max_output_tokens", 2048)),
               "responseMimeType": "application/json"}
        if "thinking_budget" in self.params:
            gen["thinkingConfig"] = {"thinkingBudget": int(self.params["thinking_budget"])}
        body = {
            "contents": [{"role": "user", "parts": [
                {"inline_data": {"mime_type": "image/png", "data": image_b64}},
                {"text": prompt},
            ]}],
            "generationConfig": gen,
        }
        r = self.client.post(GEMINI_URL.format(model=self.model_id), json=body,
                             headers={"x-goog-api-key": self.api_key(), "Content-Type": "application/json"})
        return r.status_code, _json(r)

    def _extract_text(self, payload):
        parts = payload["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    def list_models(self) -> list[str]:
        r = self.client.get("https://generativelanguage.googleapis.com/v1beta/models",
                            headers={"x-goog-api-key": self.api_key()}, params={"pageSize": 200})
        r.raise_for_status()
        return [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]


class GroqAdapter(ModelAdapter):
    provider = "groq"

    def _request(self, prompt, image_b64):
        body = {
            "model": self.model_id,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
            ]}],
            "temperature": 0.0,
            "max_completion_tokens": int(self.params.get("max_output_tokens", 1024)),
        }
        if self.params.get("json_mode", True):
            body["response_format"] = {"type": "json_object"}
        r = self.client.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {self.api_key()}"})
        payload = _json(r)
        # JSON mode can be rejected when the model's output fails Groq's JSON validation;
        # retry once in free-text mode and let the deterministic parser handle it.
        if r.status_code == 400 and body.get("response_format") and "json" in str(payload).lower():
            body.pop("response_format")
            r = self.client.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {self.api_key()}"})
            payload = _json(r)
        return r.status_code, payload

    def _extract_text(self, payload):
        return payload["choices"][0]["message"]["content"]

    def list_models(self) -> list[str]:
        r = self.client.get("https://api.groq.com/openai/v1/models",
                            headers={"Authorization": f"Bearer {self.api_key()}"})
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]


class MockAdapter(ModelAdapter):
    """Deterministic simulated model for tests and pipeline smoke runs ONLY.

    It answers from the task's own answer key with a fixed, hash-based error
    rate. Results produced by it are labelled ``source='mock'`` and are never
    reported as model findings.
    """

    provider = "mock"

    def __init__(self, model_id="mock-oracle-noisy", error_rate: float = 0.25, **kw):
        super().__init__(model_id, api_key_env="", rpm=0, **kw)
        self.error_rate = error_rate
        self._answers: dict[str, object] = {}

    def register(self, prompt: str, task) -> None:
        self._answers[prompt] = task

    def generate(self, prompt, image_path):
        task = self._answers.get(prompt)
        h = int(hashlib.sha256((prompt + str(image_path)).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        if task is None:
            return ModelResponse(json.dumps({"answer": None, "status": "CANNOT_DETERMINE"}), 1.0)
        if task.expected_answer is None:
            obj = {"answer": None, "status": "CANNOT_DETERMINE"} if h > 0.5 else {"answer": 42, "status": "ANSWERED"}
        elif h < self.error_rate:
            obj = {"answer": "wrong", "status": "ANSWERED"}
        else:
            obj = {"answer": task.expected_answer, "status": "ANSWERED"}
        return ModelResponse(json.dumps(obj), 1.0)


def _json(r) -> dict:
    try:
        return r.json()
    except ValueError:
        return {"text": r.text[:500]}


ADAPTERS = {"gemini": GeminiAdapter, "groq": GroqAdapter, "mock": MockAdapter}


def build_adapter(cfg: dict) -> ModelAdapter:
    cls = ADAPTERS[cfg["provider"]]
    if cls is MockAdapter:
        return MockAdapter(cfg.get("model_id", "mock-oracle-noisy"))
    return cls(cfg["model_id"], cfg["api_key_env"], rpm=cfg.get("rpm", 10), timeout_s=cfg.get("timeout_s", 90),
               max_retries=cfg.get("max_retries", 5), params=cfg.get("params", {}))
