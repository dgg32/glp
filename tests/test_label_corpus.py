"""The frozen label texts of article 5 are complete and match the manifest (offline).

Usage: .venv/bin/python -m pytest tests/test_label_corpus.py
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_labels  # noqa: E402

MANIFEST = json.loads(fetch_labels.MANIFEST.read_text())


def test_every_branded_product_has_exactly_one_label():
    with open(ROOT / "scripts" / "products.csv", newline="", encoding="utf-8") as f:
        branded = sorted(r["brnd_name"] for r in csv.DictReader(f) if r["label_source"] == "brand")
    assert sorted(b for m in MANIFEST.values() for b in m["products"]) == branded


@pytest.mark.skipif(not fetch_labels.OUT.exists(), reason="run scripts/fetch_labels.py first")
def test_texts_match_the_manifest():
    texts = {t["set_id"]: t["text"] for t in json.loads(fetch_labels.OUT.read_text())}
    assert {s: hashlib.sha256(t.encode()).hexdigest() for s, t in texts.items()} == \
           {s: m["sha256"] for s, m in MANIFEST.items()}


def test_a_changed_text_is_noticed():
    changed = json.loads(json.dumps(MANIFEST))
    first = next(iter(changed))
    changed[first]["sha256"] = "0" * 64
    assert fetch_labels.differences(MANIFEST, changed) == [first]
    assert fetch_labels.differences(MANIFEST, MANIFEST) == []
