"""Deterministic seed derivation.

Every random decision in the pipeline is driven by a ``numpy.random.Generator``
derived from the run's master seed plus a stable string key, so that any single
task can be regenerated in isolation from (master_seed, key).
"""

from __future__ import annotations

import hashlib

import numpy as np


def derive_seed(master_seed: int, *keys: object) -> int:
    h = hashlib.sha256(str(master_seed).encode())
    for k in keys:
        h.update(b"\x1f")
        h.update(str(k).encode())
    return int.from_bytes(h.digest()[:8], "big") % (2**32)


def rng_for(master_seed: int, *keys: object) -> np.random.Generator:
    return np.random.default_rng(derive_seed(master_seed, *keys))
