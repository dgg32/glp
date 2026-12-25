"""The test sets of article 5 in one form, so that every reader and the scorer treat them alike.

  first    labels/          29 labels, known while patterns, rules and prompt were written
  heldout  labels/heldout/  15 labels that nobody read before the readers were frozen; since 2026-12-25 the pilot round
  heldout2 labels/heldout2/ 15 more, drawn after the rules were clarified and prompt extract-v2 was frozen; the final round

Run as a script, it checks the form of an annotation sheet: short names, ages, and whether every quote occurs in its label.
A sheet without problems of form also goes through the SHACL gate that every reader has to pass (labels/shapes.ttl).
It prints row numbers and columns only, no label text and no opinion about the content.
Usage: .venv/bin/python scripts/label_sets.py [first|heldout|heldout2]
"""
import csv
import json
import re
import sys
from pathlib import Path

import openpyxl
from rdflib import RDF, Graph, Literal, Namespace
from rdflib.namespace import DCTERMS, RDFS, SKOS, XSD

import build_label_graph as B

ROOT, LABELS = B.ROOT, B.LABELS
SETS = ("first", "heldout", "heldout2")
SALTS = re.compile(r"\s+(hydrochloride|mesylate|sodium|potassium|calcium|acetate|phosphate|sulfate|tartrate|maleate|"
                   r"succinate|cilexetil|monohydrate|anhydrous)\b", re.I)


class LabelSet:
    def __init__(self, name):
        first = name == "first"
        self.name, self.folder = name, LABELS if first else LABELS / name
        self.runs, self.sheet = self.folder / "runs", self.folder / "reference.xlsx"
        self.scores = self.folder / "scores.json"
        self.manifest = json.loads((self.folder / "manifest.json").read_text())
        self.by_number = {m["label"]: (s, m) for s, m in self.manifest.items()}
        file = ROOT / "data" / "clean" / ("fda_label_texts.json" if first else f"fda_{name}_texts.json")
        self.texts = {self.manifest[t["set_id"]]["label"]: B.squeeze(t["text"]) for t in json.loads(file.read_text())}

    def reference(self):
        header, *rows = openpyxl.load_workbook(self.sheet, read_only=True, data_only=True)["Reference"].iter_rows(
            max_col=9, values_only=True)
        rows = [dict(zip(header, r)) for r in rows if any(v is not None for v in r)]
        return [dict(label=r["label"], product=r["product"], aim=r["aim"], min_age=r["min_age"], component=r["component"],
                     quote=r["quote"], conditions=[r["condition"], *B.split(r["also_required"], ";")]) for r in rows]

    def require_finished_annotation(self):
        if missing := sorted(self.texts.keys() - {r["label"] for r in self.reference()}):
            raise SystemExit(f"{self.sheet.relative_to(ROOT)} has no row for {', '.join(missing)}: no reader runs before "
                             "the annotation is finished")

    def product_names(self):
        """label -> its products, where it covers several: curated for the first set, as named in the reference for the second"""
        if self.name == "first":
            with open(LABELS / "product_names.csv", newline="") as f:
                return {r["label"]: r["names"].split("|") for r in csv.DictReader(f)}
        names = {}
        for r in self.reference():
            if r["product"]:
                names.setdefault(r["label"], set()).add(r["product"])
        return {l: sorted(n) for l, n in names.items()}

    def ingredients(self):
        """label -> names of its active substances, without salts"""
        if self.name != "first":
            return {m["label"]: [SALTS.sub("", s) for s in m["substances"]] for m in self.manifest.values()}
        g = Graph().parse(ROOT / "data" / "rdf" / "products.ttl").parse(ROOT / "vocab" / "substance.ttl")
        products = B.base_products()
        return {m["label"]: sorted(str(o) for s in g.objects(products[m["products"][0].lower()], B.DM.hasActiveSubstance)
                                   for o in g.objects(s, SKOS.prefLabel) if o.language == "en") for m in self.manifest.values()}

    def context(self):
        """(graph the gate needs besides the statements, function (label, product named) -> product IRIs, substance name -> IRI)"""
        g = B.new_graph().parse(LABELS / "vocabulary.ttl")
        # OTHER is a legitimate answer of a reader, but no concept: allowed here, and never loaded into the label graph
        g.add((B.COND.OTHER, RDF.type, B.LBL.Condition))
        for number, (set_id, m) in self.by_number.items():
            node, d = B.label_node(set_id), m["effective_time"]
            g.add((node, RDF.type, B.LBL.DrugLabel))
            g.add((node, DCTERMS.identifier, Literal(set_id)))
            g.add((node, B.LBL.labelVersion, Literal(int(m["version"]))))
            g.add((node, B.LBL.effectiveDate, Literal(f"{d[:4]}-{d[4:6]}-{d[6:]}", datatype=XSD.date)))
            g.add((node, B.LBL.indicationsText, Literal(self.texts[number])))
        if self.name == "first":
            g.parse(ROOT / "vocab" / "substance.ttl").parse(ROOT / "data" / "rdf" / "products.ttl")
            names = {str(o).lower(): s for p in (SKOS.hiddenLabel, SKOS.altLabel, SKOS.prefLabel) for s, o in g.subject_objects(p)
                     if (s, RDF.type, B.DM.Substance) in g}
            products = B.base_products()
            return g, lambda label, named: B.products_of(self.by_number[label][1], named, products), names
        names = {}
        for number, (_, m) in self.by_number.items():
            product = B.DATA[f"product/{number}"]
            g.add((product, RDF.type, B.DM.MedicinalProduct))
            for i, s in enumerate(m["substances"], 1):
                substance = B.DATA[f"substance/{number}-{i}"]
                g.add((substance, RDF.type, B.DM.Substance))
                g.add((product, B.DM.hasActiveSubstance, substance))
                names |= {s: substance, SALTS.sub("", s): substance}
        return g, lambda label, named: [B.DATA[f"product/{label}"]], names


def load(name):
    return LabelSet(name)


CONDITIONS = "T2DM T1DM HeartFailure CKD CVD CVRisk DiabeticNephropathy Obesity Overweight MASH OTHER".split()
AIMS = ["glycemic control", "risk reduction", "weight reduction", "treatment"]


def check_sheet(rows, texts):
    """Problems of form in annotation rows; rows are (row number, dict of the sheet's columns)."""
    out = []
    for n, r in rows:
        if r["label"] not in texts:
            out.append(f"row {n}: unknown label")
            continue
        if r["condition"] not in CONDITIONS:
            out.append(f"row {n}: condition is empty or not in the list")
        for c in B.split(r["also_required"], ";"):
            if c not in CONDITIONS:
                out.append(f"row {n}: also_required has a name that is not in the list: {c}")
        if r["aim"] not in AIMS:
            out.append(f"row {n}: aim is empty or not in the list")
        if r["min_age"] is not None and not (isinstance(r["min_age"], (int, float)) and r["min_age"] in range(19)):
            out.append(f"row {n}: min_age is not a whole number from 0 to 18")
        if not r["quote"]:
            out.append(f"row {n}: no quote")
        elif B.squeeze(r["quote"]) not in texts[r["label"]]:
            out.append(f"row {n}: the quote does not occur in the label exactly like this")
        if "OTHER" in (r["condition"], *B.split(r["also_required"], ";")) and not r["remark"]:
            out.append(f"row {n}: OTHER needs the name of the condition in the remark")
    missing = sorted(texts.keys() - {r["label"] for _, r in rows})
    return out + ([f"no row yet for: {', '.join(missing)}"] if missing else [])


def main():
    data = load(sys.argv[1] if len(sys.argv) > 1 else "heldout2")
    header, *rows = openpyxl.load_workbook(data.sheet, read_only=True, data_only=True)["Reference"].iter_rows(
        max_col=9, values_only=True)
    rows = [(n, dict(zip(header, r))) for n, r in enumerate(rows, 2) if any(v is not None for v in r)]
    problems = check_sheet(rows, data.texts)
    print("\n".join(problems) or "no problems of form", f"({len(rows)} rows)", sep="\n")
    if not problems:
        import score_labels  # here, because it imports this module
        for i, rules in sorted(score_labels.gate(data.reference(), data).items()):
            print(f"row {rows[i][0]}: look again, the SHACL gate objects ({', '.join(sorted(rules))}, see labels/shapes.ttl)"
                  + (". Q4: the quote does not state the minimum age; fine for ages under one year and for \"1 year\""
                     if "Q4" in rules else ""))


if __name__ == "__main__":
    main()
