"""Error table from the judged statements (labels/heldout/review.xlsx), article 5.

The judged reference is reference.xlsx without the statements judged wrong, plus the statements of the models judged right.
It is made after the runs and partly from their output, so its scores favour the models and stand beside the scores of
score_labels.py, never in their place. Statements on which reference and all model runs agree were not judged.

The type of an error is computed: the difference to the closest statement of the judged reference of the same label.

Usage: .venv/bin/python scripts/score_review.py      (writes labels/heldout/review_scores.json)
"""
import json
from collections import Counter

import openpyxl

import label_sets
import score_labels as S
from make_review_sheet import RUNS, VERDICTS, disputed

UNIT = ("label", "product", "conditions", "aim", "min_age", "component")


def verdicts(path):
    out = {}
    for r in openpyxl.load_workbook(path, data_only=True)["Review"].iter_rows(min_row=2, max_col=9, values_only=True):
        if isinstance(r[0], int):
            if r[6] not in VERDICTS:
                raise SystemExit(f"row nr {r[0]} has no verdict")
            conditions = frozenset(c.strip().lower() for c in r[2].split("+"))
            out[(r[1], None, conditions, r[4], None if r[5] == "no age" else int(r[5]), None)] = r[6]
    return out


def error_type(key, truth):
    same = [t for t in truth if t[0] == key[0]]
    if not same:
        return "no such indication"
    near = min(same, key=lambda t: (len(key[2] ^ t[2]), key[4] != t[4], key[3] != t[3], str(sorted(t[2]))))
    parts = []
    if key[2] != near[2]:
        parts.append("condition too many" if key[2] > near[2] else "condition missing" if key[2] < near[2] else "other condition")
    parts += [name for name, i in (("aim", 3), ("age", 4)) if key[i] != near[i]]
    return " + ".join(parts) or "ingredient"


def main():
    data = label_sets.load("heldout")
    names, judged = data.product_names(), verdicts(data.folder / "review.xlsx")
    if judged.keys() != disputed(data).keys():
        raise SystemExit("the sheet does not hold exactly the disputed statements")
    keys = lambda statements: S.keys([u for s in statements for u in S.units(s, names)], "full")
    reference = keys(data.reference())
    truth = (reference - {k for k, v in judged.items() if v != "right"}) | {k for k, v in judged.items() if v == "right"}
    units = [dict(zip(UNIT, k)) for k in truth]
    result = {"judged_reference": len(truth), "reference_v2": {
        "statements": len(reference), "judged": dict(Counter(judged[k] for k in reference if k in judged)),
        "errors": dict(Counter(error_type(k, truth) for k in reference if judged.get(k) == "wrong")),
        "missing": len(truth - reference)}, "runs": {}}
    for run in ["A2", *RUNS]:
        statements = json.loads((data.runs / f"{run}.json").read_text())
        broken = S.gate(statements, data)
        wrong = {i: min(keys([s]) - truth, key=str) for i, s in enumerate(statements) if keys([s]) - truth}
        level = lambda chosen: {l: S.compare(S.keys([u for s in chosen for u in S.units(s, names)], l), S.keys(units, l))
                                for l in S.LEVELS}
        result["runs"][run] = {
            "statements": len(statements), "wrong": len(wrong), "wrong_stopped": len(wrong.keys() & broken.keys()),
            "right_stopped": len(broken.keys() - wrong.keys()),
            "errors": dict(Counter(error_type(k, truth) for k in wrong.values()).most_common()),
            "errors_stopped": dict(Counter(error_type(wrong[i], truth) for i in wrong.keys() & broken.keys())),
            "raw": level(statements), "gated": level([s for i, s in enumerate(statements) if i not in broken])}
    (data.folder / "review_scores.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    print({k: v for k, v in result.items() if k != "runs"})
    for run, r in result["runs"].items():
        f1 = lambda part: "/".join(f"{r[part][l]['f1']:.2f}" for l in S.LEVELS)
        print(f"{run:8} F1 names/patients/full {f1('raw')} gated {f1('gated')}", {k: v for k, v in r.items() if k not in ("raw", "gated")})


if __name__ == "__main__":
    main()
