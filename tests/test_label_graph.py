"""The label graph of article 5: rules, ontology and reference set (offline, no Stardog).

Usage: .venv/bin/python -m pytest tests/test_label_graph.py    (after scripts/build_label_graph.py)
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import owlrl
import pytest
from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_label_graph as B  # noqa: E402

SH = Namespace("http://www.w3.org/ns/shacl#")
T = Namespace("https://dgg32.github.io/glp/test/")
ERROR = Namespace("http://www.daml.org/2002/03/agents/agent-ont#").error
SHAPES = Graph().parse(ROOT / "labels" / "shapes.ttl")
built = pytest.mark.skipif(not (B.OUT / "manifest.csv").exists(), reason="run scripts/build_label_graph.py first")


def load(*files):
    g = Graph()
    for f in files:
        g.parse(ROOT / f)
    return g


def broken_rules(g):
    """focus node -> ids of the rules it breaks"""
    _, report, _ = validate(g, shacl_graph=SHAPES, inference="none", advanced=True)
    out = defaultdict(set)
    for r in report.subjects(RDF.type, SH.ValidationResult):
        ids = {str(m).split(":")[0] for m in report.objects(r, SH.resultMessage)}
        assert len(ids) == 1, ids
        out[report.value(r, SH.focusNode)] |= ids
    return dict(out)


def test_each_broken_example_breaks_exactly_its_rules():
    g = load("labels/vocabulary.ttl", "tests/labels/broken-examples.ttl")
    expected = {s: set(str(o).split()) for s, o in g.subject_objects(T.breaks)}
    g.remove((None, T.breaks, None))  # the marker itself is an unknown property
    assert broken_rules(g) == expected


def test_every_rule_has_a_broken_example():
    rules = {str(m).split(":")[0] for m in SHAPES.objects(None, SH.message) if m.language == "en"}
    examples = load("tests/labels/broken-examples.ttl")
    assert rules == {i for o in examples.objects(None, T.breaks) for i in str(o).split()}


def test_wrong_links_are_inconsistent():
    g = load("labels/ontology.ttl", "tests/labels/inconsistent-examples.ttl")
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    errors = [str(m) for m in g.objects(None, ERROR)]
    assert {m.rsplit(" ", 1)[-1] for m in errors} == {str(s) for s in g.subjects(T.mustClash, Literal(True))}, errors


@pytest.fixture(scope="module")
def label_graph():
    """The label graph without the claims, which no rule here looks at."""
    return load("labels/ontology.ttl", "ontology/diabetes-market.ttl", "vocab/substance.ttl", "data/rdf/products.ttl",
                "labels/vocabulary.ttl", "data/rdf-labels/labels.ttl", "data/rdf-labels/reference.ttl")


@built
def test_the_reference_set_passes_every_rule(label_graph):
    assert broken_rules(label_graph) == {}


@built
def test_the_reference_set_is_complete(label_graph):
    statements = set(label_graph.subjects(RDF.type, B.LBL.IndicationStatement))
    assert len(statements) == len(B.reference_rows())
    assert set(label_graph.objects(None, B.LBL.statedIn)) == set(label_graph.subjects(RDF.type, B.LBL.DrugLabel))


@built
def test_consistent_and_valid_under_reasoning(label_graph):
    g = Graph()
    for t in label_graph:
        g.add(t)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    assert not list(g.objects(None, ERROR))
    assert broken_rules(g) == {}


@built
def test_the_two_graphs_stay_apart():
    """The graph of articles 1-4 neither loads nor mentions the label graph."""
    with open(ROOT / "data" / "rdf" / "manifest.csv", newline="") as f:
        shared = [r["file"] for r in csv.DictReader(f)]
    assert not [f for f in shared if "labels" in f]
    small = [f for f in shared if f not in ("data/rdf/ndb-2024.ttl", "data/rdf/cms-partd-2024.ttl")]
    assert not [f for f in small if "glp/labels/" in (ROOT / f).read_text(encoding="utf-8")]
    with open(B.OUT / "manifest.csv", newline="") as f:
        assert all((ROOT / r["file"]).exists() for r in csv.DictReader(f))
