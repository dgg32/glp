"""The scorer of article 5 (scripts/score_labels.py) finds every kind of error and forgives only what it should.

Usage: .venv/bin/python -m pytest tests/test_label_scores.py    (after scripts/build_label_graph.py)
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_label_graph as B  # noqa: E402
import label_sets  # noqa: E402
import read_labels_pattern as A  # noqa: E402
import score_labels as S  # noqa: E402

DATA = label_sets.load("first")
NAMES, TRUTH = DATA.product_names(), DATA.reference()
needs_texts = pytest.mark.skipif(not (B.OUT / "manifest.csv").exists(), reason="run scripts/build_label_graph.py first")


def changed(i, **fields):
    out = copy.deepcopy(TRUTH)
    out[i].update(fields)
    return out


def index(label, **fields):
    return next(i for i, s in enumerate(TRUTH) if s["label"] == label and all(s[k] == v for k, v in fields.items()))


def full(statements):
    return S.score(statements, TRUTH, NAMES)["full"]


def test_the_reference_scores_one_against_itself():
    s = S.score(TRUTH, TRUTH, NAMES)
    assert all(s[level]["f1"] == 1 for level in S.LEVELS) and s["labels_fully_right"] == 29


def test_order_case_and_spacing_do_not_matter():
    other = [{**s, "conditions": s["conditions"][::-1], "component": s["component"] and s["component"].upper(),
              "aim": s["aim"].replace(" ", "  ")} for s in reversed(TRUTH)]
    assert full(other)["f1"] == 1


def test_an_empty_product_stands_for_all_products():
    i = index("L05", component=None)
    both = [s for j, s in enumerate(TRUTH) if j != i] + [{**TRUTH[i], "product": p} for p in ("Invokamet", "INVOKAMET XR")]
    assert full(both)["f1"] == 1
    one = changed(i, product="INVOKAMET")  # says nothing about INVOKAMET XR
    assert full(one)["correct"] == full(TRUTH)["truth"] - 1 and full(one)["precision"] == 1


@pytest.mark.parametrize("fields", [dict(conditions=["HeartFailure"]), dict(aim="treatment"), dict(min_age=12),
                                    dict(min_age=None), dict(component="metformin")])
def test_every_wrong_field_costs_precision_and_recall(fields):
    s = full(changed(index("L10", min_age=10), **fields))
    assert s["correct"] == s["truth"] - 1 and s["precision"] < 1 and s["recall"] < 1


def test_missing_and_invented_statements():
    assert full(TRUTH[1:])["precision"] == 1 and full(TRUTH[1:])["recall"] < 1
    invented = TRUTH + [{**TRUTH[0], "conditions": ["MASH"]}]
    assert full(invented)["recall"] == 1 and full(invented)["precision"] < 1


@needs_texts
def test_the_gate_stops_form_errors_and_lets_errors_of_meaning_through():
    i = index("L10", min_age=10)
    outcome = changed(i, conditions=["HeartFailure"], aim="risk reduction")  # a genuine quote, a wrong condition
    invented = changed(i, conditions=["Stroke"], quote="indicated for the treatment of stroke", component="unobtainium")
    assert S.gate(TRUTH, DATA) == {} and S.gate(outcome, DATA) == {}
    assert S.gate(invented, DATA) == {i: {"S3", "S7", "S9", "Q2", "Q4"}}  # S9: glycemic control without diabetes


def test_patterns_tell_condition_from_outcome():
    terms, alternatives = A.vocabulary()
    text = ("1 INDICATIONS AND USAGE EXAMPLEX is indicated: • to reduce the risk of hospitalization for heart failure in adults "
            "with type 2 diabetes mellitus and either established CV disease or multiple CV risk factors. Limitations of Use "
            "EXAMPLEX is not recommended in patients with type 1 diabetes mellitus.")
    found = A.read_a2("L99", text, terms, alternatives, [], [])
    assert sorted(s["conditions"] for s in found) == [["CVD", "T2DM"], ["CVRisk", "T2DM"]]
    assert {(s["aim"], s["min_age"]) for s in found} == {("risk reduction", 18)}
