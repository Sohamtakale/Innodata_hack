#!/usr/bin/env bash
# Harbor validation matrix (hackathon guideline): for every exported task run
#   harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y   -> expected reward 0.0
#   harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y   -> expected reward 1.0
# Requires: Docker running, harbor==0.25.* on PATH (or HARBOR=/path/to/harbor).
# Output: evidence/harbor_validation/{lint.json,summary.json,runs/...}
set -uo pipefail
cd "$(dirname "$0")/.."
HARBOR=${HARBOR:-harbor}
TASKS_DIR=${1:-harbor_tasks}
OUT=evidence/harbor_validation
mkdir -p "$OUT/runs"
"$HARBOR" --version
docker info >/dev/null 2>&1 || { echo "Docker is not running" >&2; exit 2; }

echo "== harbor lint (all rules)"
"$HARBOR" lint --select ALL --json "$TASKS_DIR"/vs-* > "$OUT/lint.json"; echo "lint exit: $?"

for task in "$TASKS_DIR"/vs-*/; do
  name=$(basename "$task")
  for agent in nop oracle; do
    echo "== $name / $agent"
    "$HARBOR" run -p "$task" -a "$agent" -k 1 -o "$OUT/runs/$name/$agent" --no-delete -y \
      > "$OUT/runs/$name.$agent.log" 2>&1
    echo "exit: $?"
  done
done
python scripts/summarize_harbor.py "$OUT"
