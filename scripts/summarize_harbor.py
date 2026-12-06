"""Collect rewards from Harbor job directories into evidence/harbor_validation/summary.json."""

import json
import sys
from pathlib import Path

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def find_reward(run_dir: Path):
    rewards = []
    for p in sorted(run_dir.rglob("result.json")):
        try:
            data = json.loads(p.read_text())
        except ValueError:
            continue
        vr = data.get("verifier_result") if isinstance(data, dict) else None
        if isinstance(vr, dict) and isinstance(vr.get("rewards"), dict) and "reward" in vr["rewards"]:
            rewards.append(vr["rewards"]["reward"])
    if rewards:
        return rewards[0]
    for p in sorted(run_dir.rglob("reward.txt")):
        try:
            return float(p.read_text().strip())
        except ValueError:
            pass
    return None


def main(out: str) -> None:
    out_p = Path(out)
    rows = []
    for task_dir in sorted((out_p / "runs").iterdir()):
        if not task_dir.is_dir():
            continue
        for agent, exp in EXPECTED.items():
            r = find_reward(task_dir / agent) if (task_dir / agent).exists() else None
            rows.append({"task": task_dir.name, "agent": agent, "reward": r, "expected": exp,
                         "ok": r is not None and abs(float(r) - exp) < 1e-9})
    lint = json.loads((out_p / "lint.json").read_text()) if (out_p / "lint.json").is_file() else None
    summary = {"tasks": len({r["task"] for r in rows}), "runs": len(rows), "as_expected": sum(r["ok"] for r in rows),
               "null_rewards": sum(r["reward"] is None for r in rows), "lint_findings": lint, "rows": rows}
    (out_p / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=1))
    for r in rows:
        if not r["ok"]:
            print("UNEXPECTED:", r)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "evidence/harbor_validation")
