"""Deterministic answer normalisation, response parsing and scoring."""

import pytest

from visionstress.eval.normalize import answers_match, parse_list, parse_number
from visionstress.eval.scoring import CANNOT_DETERMINE, UNPARSEABLE, extract_json, parse_response, score
from visionstress.schema import Task


@pytest.mark.parametrize("raw,val", [("198", 198), ("$1,250", 1250), ("12.5%", 12.5), ("-7", -7),
                                     ("−7", -7), ("about 40 units", 40), ("3k", 3000), (17, 17)])
def test_parse_number(raw, val):
    assert parse_number(raw) == val


def test_number_tolerance():
    assert answers_match(100, "101.4", "number", {"abs": 1.5})
    assert not answers_match(100, "102", "number", {"abs": 1.5})
    assert answers_match(198, "198000", "number", {"abs": 0.5}, unit="USD thousands")


def test_labels_lists_bools():
    assert answers_match("Order valid?", "order valid", "label")
    assert answers_match("North", "'NORTH'", "label")
    assert not answers_match("North", "South", "label")
    assert parse_list("Mar -> Apr") == ["mar", "apr"]
    assert answers_match(["Q1-23", "Q2-23"], "Q1-23, Q2-23", "list")
    assert answers_match(["Mar", "Apr"], "Mar-Apr", "list")
    assert not answers_match(["A", "B", "C"], ["A", "C", "B"], "list")
    assert answers_match(True, "Yes, it did", "bool")
    assert not answers_match(True, "no", "bool")


def test_extract_json_variants():
    assert extract_json('```json\n{"answer": 5, "status": "ANSWERED"}\n```') == {"answer": 5, "status": "ANSWERED"}
    assert extract_json('Sure! {"answer": "North"} hope that helps')["answer"] == "North"
    assert extract_json("nothing here") is None


def test_parse_response_conditions():
    assert parse_response('{"answer": null, "status": "CANNOT_DETERMINE"}', "A") == (None, CANNOT_DETERMINE)
    assert parse_response('{"answer": "The value is not shown in the chart"}', "B")[1] == CANNOT_DETERMINE
    assert parse_response("I think it's 5", "A")[1] == UNPARSEABLE


def _task(answer, at="number", answerability="answerable", cat="value_extraction"):
    return Task(task_id="t", image_type="bar", task_category=cat, question="q?", expected_answer=answer,
                answer_type=at, ground_truth={"spec": {"unit": "units"}}, answerability=answerability,
                tolerance={"abs": 0.5})


def test_scoring_outcomes():
    assert score(_task(10), 10, "ANSWERED")[1] == "correct"
    assert score(_task(10), 100, "ANSWERED")[2] == "axis_scale_misunderstanding"
    assert score(_task(10), None, CANNOT_DETERMINE)[1] == "false_abstention"
    un = _task(None, "none", "unanswerable")
    assert score(un, None, CANNOT_DETERMINE)[1] == "correct_abstention"
    assert score(un, 42, "ANSWERED")[1] == "hallucination"
