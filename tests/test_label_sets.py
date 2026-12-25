"""The test sets of article 5 go through the same gate, the annotation check, and no reader sees a held-out set early.

Usage: .venv/bin/python -m pytest tests/test_label_sets.py    (after scripts/draw_heldout_labels.py)
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import label_sets  # noqa: E402
import read_labels_llm as L  # noqa: E402
import score_labels as S  # noqa: E402

if not (ROOT / "data" / "clean" / "fda_heldout_texts.json").exists():
    pytest.skip("run scripts/draw_heldout_labels.py first", allow_module_level=True)
SECOND = label_sets.load("heldout")


def invented(**fields):
    return {"label": "H01", "product": None, "conditions": ["OTHER"], "aim": "treatment", "min_age": None, "component": None,
            "quote": " ".join(SECOND.texts["H01"].split()[:9]), "remark": None, **fields}


def test_the_gate_works_on_the_second_set():
    unknown, fake = invented(conditions=["Stroke"]), invented(quote="words that are in no label of this set at all")
    broken = S.gate([invented(), unknown, fake], SECOND)
    assert "S3" not in broken.get(0, set()) and "Q2" not in broken.get(0, set())  # OTHER is a legitimate answer
    assert "S3" in broken[1] and "Q2" in broken[2]


def test_ingredients_are_known_without_their_salts():
    single = next(m for m in SECOND.manifest.values() if len(m["substances"]) == 1 and "hydrochloride" in m["substances"][0])
    assert SECOND.ingredients()[single["label"]] == [single["substances"][0].replace(" hydrochloride", "")]


def test_no_reader_runs_before_the_annotation_is_finished(monkeypatch):
    monkeypatch.setattr(SECOND, "reference", lambda: [{"label": "H01"}])
    with pytest.raises(SystemExit, match="H02"):
        SECOND.require_finished_annotation()


def test_the_annotation_check_finds_errors_of_form():
    row = dict(label="X", product=None, condition="CKD", also_required="CVDRisk", aim="cure", min_age=65, component=None,
               quote="not there", remark=None)
    found = label_sets.check_sheet([(2, row), (3, {**row, "condition": "OTHER", "also_required": None})], {"X": "a text", "Y": ""})
    for part in ("CVDRisk", "row 2: aim", "row 2: min_age", "row 2: the quote", "row 3: OTHER", "for: Y"):
        assert any(part in f for f in found), part


def test_the_prompt_quotes_no_label():
    """No run of eight words of a set occurs in a prompt.

    Not for heldout2: both prompts were frozen before it was drawn (b9b9dab, 50ae397), so nothing can be copied from it. One
    label does share the standard phrase "indicated to reduce the risk of ..." with the invented example.
    """
    words = lambda t: ["".join(c for c in w if c.isalnum()).lower() for w in t.split()]
    runs = lambda t: {tuple(w[i:i + 8]) for w in [words(t)] for i in range(len(w) - 7)}
    prompts = {name: runs(path.read_text()) for name, path in L.PROMPTS.items()}
    assert set(prompts) == {"extract-v1", "extract-v2"}  # a later prompt has to be checked against heldout2 as well
    for name in ("first", "heldout"):
        texts = label_sets.load(name).texts
        assert not [(p, l) for p, found in prompts.items() for l, t in texts.items() if found & runs(t)]
