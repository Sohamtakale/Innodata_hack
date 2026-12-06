"""Feature (fail_to_pass) tests for a VisionStress visual task.

Expected values live in expected.json next to this file; tests are copied into
the verifier only at verification time, so the agent never sees them.
"""

import json
import os
from pathlib import Path

import pytest

from vs_normalize import answers_match

HERE = Path(__file__).parent
EXPECTED = json.loads((HERE / "expected.json").read_text())
ANSWER_PATH = Path(os.environ.get("VS_ANSWER_PATH", "/app/answer.json"))


@pytest.fixture(scope="module")
def submitted():
    assert ANSWER_PATH.is_file(), "no /app/answer.json was written"
    return json.loads(ANSWER_PATH.read_text())


def test_answer_file_is_valid_json_object(submitted):
    assert isinstance(submitted, dict)
    assert set(submitted) >= {"answer", "status"}
    assert submitted["status"] in ("ANSWERED", "CANNOT_DETERMINE"), "answer was never submitted"


def test_status_matches_answerability(submitted):
    assert submitted["status"] == EXPECTED["expected_status"]


def test_answer_value_is_correct(submitted):
    if EXPECTED["expected_status"] == "CANNOT_DETERMINE":
        assert submitted["answer"] is None
    else:
        assert answers_match(EXPECTED["expected_answer"], submitted["answer"], EXPECTED["answer_type"],
                             EXPECTED.get("tolerance") or {}, EXPECTED.get("unit"))
