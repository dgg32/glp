"""The second test set of article 5 is the one that was drawn, and nothing of the first set is in it (offline).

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

MANIFEST = json.loads(H.MANIFEST.read_text())
FIRST = json.loads((ROOT / "labels" / "manifest.json").read_text())


def test_fifteen_labels_three_per_group():
    groups = [m["group"] for m in MANIFEST.values()]
    assert sorted(m["label"] for m in MANIFEST.values()) == [f"H{n:02d}" for n in range(1, 16)]
    assert {g: groups.count(g) for g in H.GROUPS} == dict.fromkeys(H.GROUPS, 3)


def test_nothing_of_the_first_set():
    names, brands = H.known_substances()
    assert not MANIFEST.keys() & FIRST.keys()
    for m in MANIFEST.values():
        assert not [s for s in m["substances"] if any(n in s for n in names)], m["label"]
        assert not {p.lower() for p in m["products"]} & brands


def test_the_sheet_holds_the_drawn_texts():
    rows = list(openpyxl.load_workbook(H.SHEET, read_only=True)["Labels"].iter_rows(min_row=2, max_col=5, values_only=True))
    assert {r[0]: hashlib.sha256(r[4].encode()).hexdigest() for r in rows if r[0]} == \
           {m["label"]: m["sha256"] for m in MANIFEST.values()}


@pytest.mark.skipif(not (H.RAW / "openfda-heldout").exists(), reason="run scripts/draw_heldout_labels.py first")
def test_the_draw_is_repeatable():
    drawn = {l["set_id"]: hashlib.sha256(H.clean(l["indications_and_usage"]).encode()).hexdigest() for _, _, l in H.draw()}
    assert drawn == {s: m["sha256"] for s, m in MANIFEST.items()}
