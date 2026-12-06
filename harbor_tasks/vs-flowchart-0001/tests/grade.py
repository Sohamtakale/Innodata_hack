"""Compute the Harbor reward from CTRF reports.

reward = 0.0 if any pass_to_pass (regression) test failed or did not run;
otherwise the share of fail_to_pass (feature) tests that passed.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
LOGS = Path(os.environ.get("VS_LOGS_DIR", "/logs/verifier"))


def results(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    out = {}
    for t in data.get("results", {}).get("tests", []):
        name = t.get("name", "")
        out[name] = t.get("status")
    return out


def matches(node_id: str, res: dict) -> str | None:
    for name, status in res.items():
        if name == node_id or name.endswith(node_id) or node_id.endswith(name):
            return status
    return None


def main() -> float:
    f2p = json.loads((HERE / "fail_to_pass.json").read_text())
    p2p = json.loads((HERE / "pass_to_pass.json").read_text())
    rf, rp = results(LOGS / "ctrf_fail_to_pass.json"), results(LOGS / "ctrf_pass_to_pass.json")
    p2p_bad = [t for t in p2p if matches(t, rp) not in ("passed", "skipped")]
    f2p_ok = [t for t in f2p if matches(t, rf) == "passed"]
    reward = 0.0 if p2p_bad else (len(f2p_ok) / len(f2p) if f2p else 0.0)
    summary = {"reward": reward, "fail_to_pass_passed": len(f2p_ok), "fail_to_pass_total": len(f2p),
               "pass_to_pass_failed": len(p2p_bad), "pass_to_pass_total": len(p2p),
               "pass_to_pass_failed_examples": p2p_bad[:10]}
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "grading.json").write_text(json.dumps(summary, indent=1))
    (LOGS / "reward.txt").write_text(f"{reward}")
    print(json.dumps(summary))
    return reward


if __name__ == "__main__":
    main()
    sys.exit(0)
