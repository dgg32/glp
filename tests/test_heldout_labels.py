"""The held-out sets of article 5 are the ones that were drawn, and share nothing with the sets before them (offline).

Usage: .venv/bin/python -m pytest tests/test_heldout_labels.py
"""
import hashlib
import json
import sys
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import draw_heldout_labels as H  # noqa: E402

FIRST = json.loads((ROOT / "labels" / "manifest.json").read_text())


ROUNDS = [r for r in H.ROUNDS.values() if r.manifest.exists()]
each_round = pytest.mark.parametrize("r", ROUNDS, ids=lambda r: r.letter)
manifest = lambda r: json.loads(r.manifest.read_text())


@each_round
def test_fifteen_labels_three_per_group(r):
    MANIFEST = manifest(r)
    groups = [m["group"] for m in MANIFEST.values()]
    assert sorted(m["label"] for m in MANIFEST.values()) == [f"{r.letter}{n:02d}" for n in range(1, 16)]
    assert {g: groups.count(g) for g in H.GROUPS} == dict.fromkeys(H.GROUPS, 3)


@each_round
def test_nothing_of_the_sets_before(r):
    MANIFEST = manifest(r)
    earlier = {s for path in r.earlier for m in json.loads(path.read_text()).values() for s in m["substances"]}
    assert not earlier & {s for m in MANIFEST.values() for s in m["substances"]}
    names, brands = H.known_substances()
    assert not MANIFEST.keys() & FIRST.keys()
    for m in MANIFEST.values():
        assert not [s for s in m["substances"] if any(n in s for n in names)], m["label"]
        assert not {p.lower() for p in m["products"]} & brands


@each_round
def test_the_sheet_holds_the_drawn_texts(r):
    rows = list(openpyxl.load_workbook(r.sheet, read_only=True)["Labels"].iter_rows(min_row=2, max_col=5, values_only=True))
    assert {x[0]: hashlib.sha256(x[4].encode()).hexdigest() for x in rows if x[0]} == \
           {m["label"]: m["sha256"] for m in manifest(r).values()}


@each_round
@pytest.mark.skipif(not (H.RAW / "openfda-heldout").exists(), reason="run scripts/draw_heldout_labels.py first")
def test_the_draw_is_repeatable(r):
    drawn = {l["set_id"]: hashlib.sha256(H.clean(l["indications_and_usage"]).encode()).hexdigest() for _, _, l in H.draw(r)}
    assert drawn == {s: m["sha256"] for s, m in manifest(r).items()}
