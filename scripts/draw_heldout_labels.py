"""Draw the second, unseen test set of article 5: 15 FDA labels that no pattern or prompt was written for.

The rule was fixed on 2026-12-23, before the draw, and after reader A2 was frozen (commit 41617f7):

  1. openFDA labels of prescription drugs, from the original packager, with an NDA or BLA application number, whose
     "Indications and usage" section contains a term of one of the five groups below
  2. without any active substance of the first test set
  3. with an "Indications and usage" section of 40 to 3,000 characters
  4. one label per combination of active substances: the one with the latest effective date
  5. three labels per group, in the order of sha256(SEED + set id); a label drawn for one group is not drawn again

There is one draw. Labels are not replaced because they look difficult, odd or irrelevant: a label may name a term only
as an outcome or in a limitation. This script never prints label texts, only counts and product names.

Outputs: labels/heldout/manifest.json (fixed: a second run must give the same labels and texts, from the cache in
data/raw/openfda-heldout/), data/clean/fda_heldout_texts.json (git-ignored) and, only if it does not exist yet,
the empty sheet labels/heldout/reference.xlsx.
Usage: .venv/bin/python scripts/draw_heldout_labels.py
"""
import csv
import hashlib
import json
import urllib.parse

import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

from build_skos import RAW, ROOT, cached_json
from fetch_labels import API, clean, differences

SEED, PER_GROUP, PAGE = "glp-heldout-2026-12-23", 3, 500
GROUPS = {"diabetes": ["diabetes mellitus"], "heart failure": ["heart failure"], "kidney": ["chronic kidney disease"],
          "weight and liver": ["obesity", "overweight", "steatohepatitis"],
          "cardiovascular": ["cardiovascular disease", "cardiovascular risk", "cardiovascular events"]}
FOLDER = ROOT / "labels" / "heldout"
MANIFEST, SHEET, OUT = FOLDER / "manifest.json", FOLDER / "reference.xlsx", ROOT / "data" / "clean" / "fda_heldout_texts.json"


def candidates(group, terms):
    any_term = " OR ".join(f'indications_and_usage:"{t}"' for t in terms)
    search = (f'({any_term}) AND openfda.product_type:"HUMAN PRESCRIPTION DRUG" AND openfda.is_original_packager:true '
              "AND (openfda.application_number:NDA* OR openfda.application_number:BLA*)")
    out, skip = [], 0
    while True:
        url = f"{API}?{urllib.parse.urlencode({'search': search, 'limit': PAGE, 'skip': skip})}"
        body = cached_json(RAW / "openfda-heldout" / f"{group.replace(' ', '-')}_{skip}.json", url)
        out += body["results"]
        skip += PAGE
        if skip >= body["meta"]["results"]["total"]:
            return out


def known_substances():
    with open(ROOT / "scripts" / "products.csv", newline="") as f:
        brands = {r["brnd_name"] for r in csv.DictReader(f)}
    with open(ROOT / "scripts" / "substances.csv", newline="", encoding="utf-8") as f:
        names = [r["pref_en"].lower() for r in csv.DictReader(f)]
    return names, {b.lower() for b in brands}


def draw():
    names, brands = known_substances()
    drawn, taken = [], set()
    for group, terms in GROUPS.items():
        found, latest = candidates(group, terms), {}
        for label in found:
            substances = tuple(sorted({s.lower() for s in label["openfda"].get("substance_name", [])}))
            text = clean(label.get("indications_and_usage", []))
            if not substances or not 40 <= len(text) <= 3000 or any(n in s for n in names for s in substances) \
                    or {b.lower() for b in label["openfda"].get("brand_name", [])} & brands:
                continue
            if substances not in latest or (label["effective_time"], label["set_id"]) > \
                    (latest[substances]["effective_time"], latest[substances]["set_id"]):
                latest[substances] = label
        order = sorted(latest.items(), key=lambda x: hashlib.sha256((SEED + x[1]["set_id"]).encode()).hexdigest())
        chosen = [(s, l) for s, l in order if s not in taken][:PER_GROUP]
        taken |= {s for s, _ in chosen}
        drawn += [(group, s, l) for s, l in chosen]
        print(f"{group:18}{len(found):5} labels, {len(latest):4} substance combinations after the rules, {len(chosen)} drawn")
    return drawn


def write_sheet(texts):
    """The same two sheets as labels/reference.xlsx, empty."""
    source = openpyxl.load_workbook(ROOT / "labels" / "reference.xlsx")
    wb = openpyxl.Workbook()
    ref, lab = wb.active, wb.create_sheet("Labels")
    ref.title = "Reference"
    ref.append([c.value for c in source["Reference"][1]][:9])
    lab.append(["label", "products", "version", "effective", "text"])
    for t in texts:
        lab.append([t["label"], ", ".join(t["products"]), t["version"], t["effective_time"], t["text"]])
    for ws in (ref, lab):
        ws.freeze_panes = "A2"
        for col, dim in source[ws.title].column_dimensions.items():
            ws.column_dimensions[col].width = dim.width
        for cell in ws[1]:
            cell.font = Font(bold=True)
    for ws, last in ((ref, 300), (lab, len(texts) + 1)):
        for row in ws.iter_rows(min_row=2, max_row=last, max_col=9 if ws is ref else 5):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    lists = {"A": [t["label"] for t in texts],
             "C": "T2DM,T1DM,HeartFailure,CKD,CVD,CVRisk,DiabeticNephropathy,Obesity,Overweight,MASH,OTHER".split(","),
             "E": ["glycemic control", "risk reduction", "weight reduction", "treatment"]}
    for col, values in lists.items():
        dv = DataValidation(type="list", formula1=f'"{",".join(values)}"', allow_blank=True)
        dv.add(f"{col}2:{col}300")
        ref.add_data_validation(dv)
    wb.save(SHEET)


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    manifest, texts = {}, []
    for n, (group, substances, label) in enumerate(sorted(draw(), key=lambda x: x[1]), 1):
        text = clean(label["indications_and_usage"])
        manifest[label["set_id"]] = {
            "label": f"H{n:02d}", "products": sorted({b for b in label["openfda"].get("brand_name", [])}),
            "substances": list(substances), "group": group, "version": label["version"],
            "effective_time": label["effective_time"], "sha256": hashlib.sha256(text.encode()).hexdigest()}
        texts.append({**manifest[label["set_id"]], "set_id": label["set_id"], "text": text})
    if MANIFEST.exists():
        if changed := differences(json.loads(MANIFEST.read_text()), manifest):
            raise SystemExit(f"the draw differs from labels/heldout/manifest.json: {changed}")
    else:
        MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    OUT.write_text(json.dumps(texts, indent=1, ensure_ascii=False) + "\n")
    if not SHEET.exists():
        write_sheet(texts)
    for t in texts:
        print(f"{t['label']}  {t['group']:18}{', '.join(t['products'])[:50]:52}{len(t['text']):5} characters")


if __name__ == "__main__":
    main()
