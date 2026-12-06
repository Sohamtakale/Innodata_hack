"""Append-only JSONL response cache (PRD F10 'Offline reproducibility').

Key = sha256(provider | model | prompt_version | condition | prompt | sha256(image bytes)).
Changing the image, the prompt text, the prompt version or the model therefore
never silently reuses a stale response.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from ..schema import append_jsonl, read_jsonl


def image_digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cache_key(provider: str, model_id: str, prompt_version: str, condition: str, prompt: str, img_sha: str) -> str:
    h = hashlib.sha256()
    for part in (provider, model_id, prompt_version, condition, prompt, img_sha):
        h.update(part.encode())
        h.update(b"\x1e")
    return h.hexdigest()


class ResponseCache:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._rows: dict[str, dict] = {}
        for r in read_jsonl(self.path):
            # keep the latest successful response for a key
            if r.get("error") and r["key"] in self._rows and not self._rows[r["key"]].get("error"):
                continue
            self._rows[r["key"]] = r

    def get(self, key: str) -> dict | None:
        r = self._rows.get(key)
        if r and not r.get("error"):
            return r
        return None

    def put(self, row: dict) -> None:
        with self._lock:
            self._rows[row["key"]] = row
            append_jsonl(self.path, row)

    def __len__(self) -> int:
        return sum(1 for r in self._rows.values() if not r.get("error"))

    def compact(self) -> int:
        """Rewrite the file keeping one (preferably successful) row per key, sorted for stable diffs."""
        rows = sorted(self._rows.values(), key=lambda r: (r.get("model_id", ""), r.get("task_id", ""),
                                                          r.get("condition", ""), r["key"]))
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
        tmp.replace(self.path)
        return len(rows)
