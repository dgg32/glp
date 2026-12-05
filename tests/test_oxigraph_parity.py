"""The comparison in scripts/check_oxigraph_parity.py fires: each case damages one row of the frozen Stardog results
(tests/stardog-reference.json) and expects compare() to report it. No store is built, so this runs in a second.

  .venv/bin/python -m pytest tests/test_oxigraph_parity.py
"""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_oxigraph_parity as P  # noqa: E402

REF = json.loads(P.REFERENCE.read_text(encoding="utf-8"))["results"]


def first_with(result, pred):
    for row in result["bindings"]:
        for v, b in row.items():
            if pred(b):
                return row, v
    raise LookupError


def damaged(k, change):
    ref = REF[k]
    got = copy.deepcopy(ref["bindings"])
    change(got)
    return P.compare(ref["vars"], ref["bindings"], got)


NUMBER = lambda b: b.get("datatype", "").endswith(P.NUMERIC) and float(b["value"]) != 0  # noqa: E731


def bump(rows):
    row, v = first_with({"bindings": rows}, NUMBER)
    row[v]["value"] = repr(float(row[v]["value"]) * (1 + 1e-6))


def relabel(rows):
    row, v = first_with({"bindings": rows}, lambda b: "xml:lang" in b)
    row[v]["xml:lang"] = "zh" if row[v]["xml:lang"] != "zh" else "ja"


CASES = {
    "a number off by one millionth": ("jp-sglt2-share-by-prefecture reasoning=off", bump),
    "a label in another language": ("sglt2-by-japanese-label reasoning=off", relabel),
    "a row missing": ("sglt2-vs-glp1-by-specialty reasoning=off", lambda rows: rows.pop()),
    "a row twice": ("market-share-by-manufacturer reasoning=off", lambda rows: rows.append(rows[0])),
}


@pytest.mark.parametrize("label", list(CASES))
def test_compare_fires(label):
    k, change = CASES[label]
    missing, extra = damaged(k, change)
    assert missing or extra, label


def test_identical_rows_pass():
    for k, ref in REF.items():
        assert P.compare(ref["vars"], ref["bindings"], list(reversed(ref["bindings"]))) == ([], []), k


def test_reasoning_changes_the_answer():
    """Without the inferred graph, the reasoning queries would not match: Stardog's on and off results differ."""
    for name in ("prescriber-overlap-reasoning", "jp-glp1-by-japanese-category-reasoning"):
        on, off = REF[f"{name} reasoning=on"], REF[f"{name} reasoning=off"]
        assert P.compare(on["vars"], on["bindings"], off["bindings"]) != ([], []), name
