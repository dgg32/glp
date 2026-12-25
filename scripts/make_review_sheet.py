"""Sheet for judging the statements on which the reference and the language models disagree (second test set, article 5).

Every distinct statement that only one side has (the reference, or at least one of the model runs) becomes one row, in random
order within its label and without its origin. A person judges each row against the label text. The verdicts explain the
errors; they do not change the reference or the scores.

The blinding is weak: the annotator may remember the own rows, and the wording of a remark can give the origin away.

Usage: .venv/bin/python scripts/make_review_sheet.py      (writes labels/heldout/review.xlsx, never overwrites it)
"""
import json
import random

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

import label_sets
import score_labels as S

RUNS = [f"{model}-{i}" for model in ("haiku", "opus") for i in (1, 2, 3)]
HEADER = ["nr", "label", "condition(s) the patient must have", "OTHER means", "aim", "min_age", "verdict", "reason", "comment"]
WIDTHS = [6, 8, 38, 44, 18, 10, 14, 28, 50]
VERDICTS = ["right", "wrong", "rule unclear"]
REASONS = ["condition too many", "condition missing", "outcome, not a condition", "not an indication", "wrong aim", "wrong age",
           "something else"]
HELP = """How to use this sheet

Each row in "Review" is a statement on which the reference and the models disagree. The origin is left out on purpose.
Judge every row on its own against the label text above it, with the rules in labels/GUIDELINES.md and labels/heldout/README.md.
Several rows of one label can be right, and all of them can be wrong.

verdict
   right          the label says this, and nothing is missing or added
   wrong          the label does not say this; choose the reason
   rule unclear   the rules allow two answers, or do not cover the case; say why in the comment
reason            only for "wrong"; if several fit, choose the first one and put the rest into the comment
comment           optional, but welcome for "rule unclear"

Do not look at reference.xlsx, runs/ or scores.json while judging, and use no language model.
The verdicts do not change the reference or the scores."""


def disputed(data):
    """{unit key: names of its OTHER conditions} for the statements that only one side has"""
    names = data.product_names()
    header, *rows = openpyxl.load_workbook(data.sheet, data_only=True)["Reference"].iter_rows(max_col=9, values_only=True)
    remarks = [dict(zip(header, r))["remark"] for r in rows if any(v is not None for v in r)]
    truth = [dict(s, remark=m) for s, m in zip(data.reference(), remarks, strict=True)]
    sides, meaning = [], {}
    for statements in [truth] + [json.loads((data.runs / f"{r}.json").read_text()) for r in RUNS]:
        found = set()
        for s in statements:
            for key in S.keys(S.units(s, names), "full"):
                found.add(key)
                meaning[key] = meaning.get(key) or ("other" in key[2] and s["remark"]) or None
        sides.append(found)
    reference, *runs = sides
    return {k: meaning[k] for k in set().union(*(reference ^ run for run in runs))}


def main():
    data = label_sets.load("heldout")
    target = data.folder / "review.xlsx"
    if target.exists():
        raise SystemExit(f"{target} exists and may hold verdicts; not overwritten")
    items = disputed(data)
    if any(k[1] or k[5] for k in items):
        raise SystemExit("a disputed statement names a product or an ingredient: the sheet needs a column for it")
    short = {c.lower(): c for c in label_sets.CONDITIONS}
    texts = {r[0]: r[4] for r in openpyxl.load_workbook(data.sheet, data_only=True)["Labels"].iter_rows(min_row=2, values_only=True)}
    rng, book = random.Random(20261225), openpyxl.Workbook()
    ws, wrap = book.active, Alignment(wrap_text=True, vertical="top")
    ws.title = "Review"
    ws.append(HEADER)
    for cell, width in zip(ws[1], WIDTHS):
        cell.font = Font(bold=True)
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = "A2"
    number, chars = 0, sum(WIDTHS) * 0.9
    for label in sorted({k[0] for k in items}):
        text = texts[label].replace("_x000D_", "").replace("\r", "")
        lines = lambda t: sum(int(len(p) // chars) + 1 for p in t.split("\n"))
        if lines(text) > 25:  # Excel shows at most 409 points per row
            text = data.texts[label]
        ws.append([f"{label}: {text}"])
        row = ws.max_row
        ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=len(HEADER))
        ws.cell(row, 1).alignment, ws.cell(row, 1).fill = wrap, PatternFill("solid", fgColor="EEF3F8")
        ws.row_dimensions[row].height = min(409, 16 * (lines(text) + 1))
        group = sorted((k for k in items if k[0] == label), key=lambda k: (sorted(k[2]), k[3], str(k[4])))
        rng.shuffle(group)
        for k in group:
            number += 1
            ws.append([number, label, " + ".join(short[c] for c in sorted(k[2], key=lambda c: (c == "other", c))), items[k], k[3],
                       "no age" if k[4] is None else k[4]])
            for cell in ws[ws.max_row]:
                cell.alignment = wrap
    for column, values in (("G", VERDICTS), ("H", REASONS)):
        choice = DataValidation(type="list", formula1='"' + ",".join(v.replace(",", " -") for v in values) + '"', allow_blank=True)
        ws.add_data_validation(choice)
        choice.add(f"{column}2:{column}{ws.max_row}")
    help_sheet = book.create_sheet("Help")
    help_sheet.column_dimensions["A"].width = 130
    for line in HELP.split("\n"):
        help_sheet.append([line])
    book.save(target)
    print(f"{number} statements from {len({k[0] for k in items})} labels -> {target.relative_to(label_sets.ROOT)}")


if __name__ == "__main__":
    main()
