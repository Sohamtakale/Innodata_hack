#!/bin/bash
# Verifier entry point (runs in the separate verifier container built from tests/Dockerfile).
# Artifacts collected from the agent container are re-materialised at their original paths:
#   /app/answer.json  (the agent's answer)
#   /app/click        (the agent's copy of pallets/click; must still pass its regression tests)
set -u
mkdir -p /logs/verifier
cd /tests

# pass_to_pass: pallets/click regression tests, run against the agent's checkout
if [ -d /app/click/src/click ]; then CLICK_SRC=/app/click; else CLICK_SRC=/opt/click; fi
echo "regression tests against ${CLICK_SRC}"
PYTHONPATH="${CLICK_SRC}/src" python -m pytest -p no:cacheprovider -q --rootdir="${CLICK_SRC}" \
  --ctrf /logs/verifier/ctrf_pass_to_pass.json $(python -c "import json;print(' '.join(sorted({t.split('::')[0] for t in json.load(open('/tests/pass_to_pass.json'))})))" | sed "s#tests/#${CLICK_SRC}/tests/#g") \
  > /logs/verifier/pass_to_pass.log 2>&1
echo "pass_to_pass exit code: $?"

# fail_to_pass: the visual-answer feature tests
python -m pytest -p no:cacheprovider -q --rootdir=/tests --ctrf /logs/verifier/ctrf_fail_to_pass.json \
  /tests/test_answer.py > /logs/verifier/fail_to_pass.log 2>&1
echo "fail_to_pass exit code: $?"

python /tests/grade.py
