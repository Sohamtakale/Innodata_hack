#!/usr/bin/env bash
# Clone pallets/click at the pinned base commit, install it, and (unless --no-tests) run its own
# test suite to prove the baseline is green. Log: evidence/click_baseline_tests.log
set -euo pipefail
cd "$(dirname "$0")/.."
read_cfg() { python - "$1" <<'PY'
import sys, tomllib
print(tomllib.load(open("configs/base_repo.toml", "rb"))["base_repo"][sys.argv[1]])
PY
}
URL=$(read_cfg url); COMMIT=$(read_cfg base_commit); TAG=$(read_cfg tag)
DEST=third_party/click
if [ ! -d "$DEST/.git" ]; then
  git clone --quiet "$URL.git" "$DEST"
fi
git -C "$DEST" fetch --quiet --tags origin || true
git -C "$DEST" checkout --quiet "$COMMIT"
HEAD=$(git -C "$DEST" rev-parse HEAD)
if [ "$HEAD" != "$COMMIT" ]; then echo "base commit mismatch: $HEAD != $COMMIT" >&2; exit 1; fi
pip install --quiet -e "$DEST"
echo "pallets/click checked out at $TAG ($HEAD) and installed"
if [ "${1:-}" != "--no-tests" ]; then
  mkdir -p evidence
  pip install --quiet "pytest==9.0.2" "iniconfig==2.3.0" "pluggy==1.6.0"
  {
    echo "# pallets/click baseline test run"
    echo "# tag: $TAG  commit: $HEAD  date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "# python: $(python --version 2>&1)  pytest: $(python -m pytest --version 2>&1)"
    (cd "$DEST" && python -m pytest -p no:cacheprovider -q 2>&1 | tail -n 5)
  } | tee evidence/click_baseline_tests.log
fi
