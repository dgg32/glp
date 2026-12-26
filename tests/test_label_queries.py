"""The answers of article 5's queries, recomputed without SPARQL from the annotation sheet and the cleaned claims."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import query_label_graph as Q  # noqa: E402

CLAIMS = ROOT / "data" / "clean" / "partd_claims.csv"
pytestmark = pytest.mark.skipif(not CLAIMS.exists(), reason="needs data/clean and data/rdf (not in the repo)")
KIDNEY = {"CKD", "DiabeticNephropathy"}


@pytest.fixture(scope="module")
def graph():
    return Q.store()


@pytest.fixture(scope="module")
def answers():
    """lower-case product -> list of condition sets, straight from the sheet"""
    manifest = {m["label"]: m["products"] for m in json.loads((ROOT / "labels" / "manifest.json").read_text()).values()}
    part_d = {p.lower() for ps in manifest.values() for p in ps}
    out = defaultdict(list)
    rows = openpyxl.load_workbook(ROOT / "labels" / "reference.xlsx", read_only=True)["Reference"].iter_rows(
        min_row=2, max_col=9, values_only=True)
    for label, product, condition, also, *_ in rows:
        if label:
            own = product and product.lower() in part_d
            for p in [product] if own else manifest[label]:
                out[p.lower()].append({condition, *(x.strip() for x in (also or "").split(";") if x.strip())})
    return out


@pytest.fixture(scope="module")
def claims():
    with open(CLAIMS, newline="") as f:
        return [(r["prscrbr_npi"], r["brnd_name"].lower(), int(r["tot_clms"])) for r in csv.DictReader(f)]


def verdict(sets, wanted):
    if not sets:
        return "no label"
    hits = [s for s in sets if s & wanted]
    return "no" if not hits else "alone" if any(len(s) == 1 for s in hits) else "with T2DM"


def test_products(graph, answers, claims):
    total = defaultdict(int)
    for _, p, n in claims:
        total[p] += n
    _, rows = Q.run(graph, "heart-kidney-by-product")
    assert len(rows) == 23
    for product, _, n, heart, kidney in rows:
        sets = answers.get(product.lower())
        assert int(n) == total[product.lower()], product
        assert (heart, kidney) == (verdict(sets, {"HeartFailure"}), verdict(sets, KIDNEY)), product
        if "with T2DM" in (heart, kidney):  # the words of the query are true for every such statement
            assert all("T2DM" in s for s in sets if s & (KIDNEY | {"HeartFailure"})), product


def test_specialties(graph, answers, claims):
    with open(ROOT / "data" / "clean" / "npi_taxonomies.csv", newline="") as f:
        primary = {r["npi"]: r["taxonomy_code"] for r in csv.DictReader(f) if r["is_primary"] == "true"}
    with open(ROOT / "data" / "clean" / "nucc_taxonomy.csv", newline="") as f:
        name = {r["code"]: r["display_name"] for r in csv.DictReader(f)}
    sums, doctors = defaultdict(lambda: [0, 0, 0, 0]), defaultdict(set)
    for npi, p, n in claims:
        if npi not in primary:
            continue
        s, sets = name[primary[npi]], answers.get(p, [])
        doctors[s].add(npi)
        flags = (True, any("HeartFailure" in c for c in sets), any(c & KIDNEY for c in sets),
                 any(len(c) == 1 and c & (KIDNEY | {"HeartFailure"}) for c in sets))
        for i, flag in enumerate(flags):
            sums[s][i] += n * flag
    _, rows = Q.run(graph, "heart-kidney-by-specialty")
    assert {r[0] for r in rows} == {s for s, d in doctors.items() if len(d) >= 11}
    for s, prescribers, n, *shares in rows:
        assert (int(prescribers), int(n)) == (len(doctors[s]), sums[s][0]), s
        for share, part in zip(shares, sums[s][1:]):
            assert abs(float(share) - 100 * part / sums[s][0]) <= 0.0501, s


def test_evidence_and_named_only(graph, answers):
    _, rows = Q.run(graph, "heart-kidney-evidence")
    wanted = KIDNEY | {"HeartFailure"}
    assert len(rows) == sum(len(s & wanted) for sets in answers.values() for s in sets)
    _, rows = Q.run(graph, "heart-failure-named-not-required")
    assert {r[0] for r in rows} == {"Invokana", "Invokamet"}
