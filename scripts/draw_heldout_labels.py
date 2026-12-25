"""Draw an unseen test set of article 5: 15 FDA labels that no pattern or prompt was written for.

The rule was fixed on 2026-12-23, before the draw, and after reader A2 was frozen (commit 41617f7):

  1. openFDA labels of prescription drugs, from the original packager, with an NDA or BLA application number, whose
     "Indications and usage" section contains a term of one of the five groups below
  2. without any active substance of the first test set
  3. with an "Indications and usage" section of 40 to 3,000 characters
  4. one label per combination of active substances: the one with the latest effective date
  5. three labels per group, in the order of sha256(SEED + set id); a label drawn for one group is not drawn again

The second round (heldout2, rule fixed on 2026-12-25 before its draw, with the clarified guidelines and prompt extract-v2)
uses the same rule with a new seed, on the openFDA answers cached for the first round, and also leaves out every label that
shares an active substance with the first round.

There is one draw per round. Labels are not replaced because they look difficult, odd or irrelevant: a label may name a term only
as an outcome or in a limitation. This script never prints label texts, only counts and product names.

Outputs, for heldout2 likewise: labels/heldout/manifest.json (fixed: a second run must give the same labels and texts, from the cache in
data/raw/openfda-heldout/), data/clean/fda_heldout_texts.json (git-ignored) and, only if it does not exist yet,
the empty sheet labels/heldout/reference.xlsx.
Usage: .venv/bin/python scripts/draw_heldout_labels.py [heldout|heldout2]
"""
import csv
import hashlib
import json
import sys
import urllib.parse
from collections import namedtuple

import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

from build_skos import RAW, ROOT, cached_json
from fetch_labels import API, clean, differences

PER_GROUP, PAGE = 3, 500
GROUPS = {"diabetes": ["diabetes mellitus"], "heart failure": ["heart failure"], "kidney": ["chronic kidney disease"],
          "weight and liver": ["obesity", "overweight", "steatohepatitis"],
          "cardiovascular": ["cardiovascular disease", "cardiovascular risk", "cardiovascular events"]}
Round = namedtuple("Round", "seed letter manifest sheet out earlier")


def make_round(name, seed, letter, earlier=()):
    folder = ROOT / "labels" / name
    return Round(seed, letter, folder / "manifest.json", folder / "reference.xlsx",
                 ROOT / "data" / "clean" / f"fda_{name}_texts.json", earlier)


ROUNDS = {"heldout": make_round("heldout", "glp-heldout-2026-12-23", "H")}
ROUNDS["heldout2"] = make_round("heldout2", "glp-heldout2-2026-12-25", "K", (ROUNDS["heldout"].manifest,))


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


def draw(round_):
    names, brands = known_substances()
    used = {s for path in round_.earlier for m in json.loads(path.read_text()).values() for s in m["substances"]}
    drawn, taken = [], set()
    for group, terms in GROUPS.items():
        found, latest = candidates(group, terms), {}
        for label in found:
            substances = tuple(sorted({s.lower() for s in label["openfda"].get("substance_name", [])}))
            text = clean(label.get("indications_and_usage", []))
            if not substances or not 40 <= len(text) <= 3000 or any(n in s for n in names for s in substances) \
                    or used & set(substances) or {b.lower() for b in label["openfda"].get("brand_name", [])} & brands:
                continue
            if substances not in latest or (label["effective_time"], label["set_id"]) > \
                    (latest[substances]["effective_time"], latest[substances]["set_id"]):
                latest[substances] = label
        order = sorted(latest.items(), key=lambda x: hashlib.sha256((round_.seed + x[1]["set_id"]).encode()).hexdigest())
        chosen = [(s, l) for s, l in order if s not in taken][:PER_GROUP]
        taken |= {s for s, _ in chosen}
        drawn += [(group, s, l) for s, l in chosen]
        print(f"{group:18}{len(found):5} labels, {len(latest):4} substance combinations after the rules, {len(chosen)} drawn")
    return drawn


def write_sheet(texts, sheet):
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
    wb.save(sheet)


def main():
    round_ = ROUNDS[sys.argv[1] if len(sys.argv) > 1 else "heldout2"]
    round_.manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest, texts = {}, []
    for n, (group, substances, label) in enumerate(sorted(draw(round_), key=lambda x: x[1]), 1):
        text = clean(label["indications_and_usage"])
        manifest[label["set_id"]] = {
            "label": f"{round_.letter}{n:02d}", "products": sorted({b for b in label["openfda"].get("brand_name", [])}),
            "substances": list(substances), "group": group, "version": label["version"],
            "effective_time": label["effective_time"], "sha256": hashlib.sha256(text.encode()).hexdigest()}
        texts.append({**manifest[label["set_id"]], "set_id": label["set_id"], "text": text})
    if round_.manifest.exists():
        if changed := differences(json.loads(round_.manifest.read_text()), manifest):
            raise SystemExit(f"the draw differs from {round_.manifest}: {changed}")
    else:
        round_.manifest.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    round_.out.write_text(json.dumps(texts, indent=1, ensure_ascii=False) + "\n")
    if not round_.sheet.exists():
        write_sheet(texts, round_.sheet)
    for t in texts:
        print(f"{t['label']}  {t['group']:18}{', '.join(t['products'])[:50]:52}{len(t['text']):5} characters")


if __name__ == "__main__":
    main()
