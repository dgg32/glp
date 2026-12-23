"""Compare the statements of a reader with the hand-made reference set (labels/reference.xlsx), article 5.

Rules as in labels/GUIDELINES.md: conditions are a set without order, upper and lower case do not matter, and an empty
product stands for all products of the label (labels/product_names.csv). A statement about two products therefore counts
as two units, whether it is written in one row or in two.

Three levels, from lenient to strict:
  names     which conditions a label requires at all (label, condition)
  patients  who the product is for (label, product, set of conditions)
  full      the whole statement (label, product, set of conditions, aim, minimum age, ingredient)

The gate is labels/shapes.ttl. "gated" scores only what passes it; the error table says how many wrong statements it
stopped, by which rule, and how many correct ones.

Usage: .venv/bin/python scripts/score_labels.py [run ...]     (default: all of labels/runs/; writes labels/scores.json)
"""
import json
import sys
from collections import Counter
from urllib.parse import quote as url_quote

from pyshacl import validate
from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

import build_label_graph as B
from read_labels_pattern import RUNS, product_names

SH = Namespace("http://www.w3.org/ns/shacl#")
FIELDS = ("product", "conditions", "aim", "min_age", "component")
LEVELS = {"names": None, "patients": ("product", "conditions"), "full": FIELDS}


def reference():
    return [dict(label=r["label"], product=r["product"], aim=r["aim"], min_age=r["min_age"], component=r["component"],
                 quote=r["quote"], conditions=[r["condition"], *B.split(r["also_required"], ";")]) for r in B.reference_rows()]


def low(value):
    return B.squeeze(value).lower() if value else None


def units(s, names):
    """The statement once per product it is about, with comparable values."""
    known = [n.lower() for n in names.get(s["label"], [])]
    products = ([low(s["product"])] if s["product"] else known) if known else [None]  # one product: its name says nothing
    age = None if s["min_age"] is None else int(s["min_age"])
    return [dict(label=s["label"], product=p, conditions=frozenset(low(c) for c in s["conditions"]), aim=low(s["aim"]),
                 min_age=age, component=low(s["component"])) for p in products]


def keys(us, level):
    if level == "names":
        return {(u["label"], c) for u in us for c in u["conditions"]}
    return {(u["label"], *(u[f] for f in LEVELS[level])) for u in us}


def compare(found, truth):
    hit = len(found & truth)
    p, r = hit / len(found) if found else 0.0, hit / len(truth) if truth else 0.0
    return dict(found=len(found), correct=hit, truth=len(truth), precision=round(p, 3), recall=round(r, 3),
                f1=round(2 * p * r / (p + r), 3) if hit else 0.0)


def score(statements, truth, names):
    f = [u for s in statements for u in units(s, names)]
    t = [u for s in truth for u in units(s, names)]
    out = {level: compare(keys(f, level), keys(t, level)) for level in LEVELS}
    labels = {u["label"] for u in t}
    out["labels_fully_right"] = sum(keys([u for u in f if u["label"] == l], "full") == keys([u for u in t if u["label"] == l], "full")
                                    for l in labels)
    return out


def difference(unit, truth):
    """The fields in which a wrong unit differs from the closest reference unit of its label."""
    same = [t for t in truth if t["label"] == unit["label"]]
    return min(([f for f in FIELDS if unit[f] != t[f]] for t in same), key=lambda d: (len(d), d), default=["label"])


def substances():
    g = Graph().parse(B.ROOT / "vocab" / "substance.ttl")
    return {str(o).lower(): s for p in (SKOS.hiddenLabel, SKOS.altLabel, SKOS.prefLabel) for s, o in g.subject_objects(p)}


def gate(statements):
    """index of a statement -> ids of the rules it breaks"""
    manifest = json.loads((B.LABELS / "manifest.json").read_text())
    by_number = {m["label"]: (s, m) for s, m in manifest.items()}
    g, products, substance = B.new_graph(), B.base_products(), substances()
    for file in ("labels/vocabulary.ttl", "data/rdf-labels/labels.ttl", "vocab/substance.ttl", "data/rdf/products.ttl"):
        g.parse(B.ROOT / file)
    node = lambda i: B.DATA[f"run/{i}"]
    for i, s in enumerate(statements):
        set_id, label = by_number[s["label"]]
        component = s["component"] and substance.get(low(s["component"]), B.DMSUB[url_quote(s["component"])])
        B.add_statement(g, node(i), set_id, B.products_of(label, s["product"], products),
                        [url_quote(c) for c in s["conditions"]], s["aim"] and url_quote(s["aim"].replace(" ", "-")),
                        s["quote"], s["min_age"], component, s["product"])
    _, report, _ = validate(g, shacl_graph=Graph().parse(B.LABELS / "shapes.ttl"), inference="none", advanced=True)
    index, broken = {node(i): i for i in range(len(statements))}, {}
    for r in report.subjects(RDF.type, SH.ValidationResult):
        i = index.get(report.value(r, SH.focusNode))
        if i is not None:
            broken.setdefault(i, set()).add(str(next(report.objects(r, SH.resultMessage))).split(":")[0])
    return broken


def evaluate(statements, truth, names):
    t_units = [u for s in truth for u in units(s, names)]
    right = keys(t_units, "full")
    broken = gate(statements)
    result = {"statements": len(statements), "raw": score(statements, truth, names),
              "gated": score([s for i, s in enumerate(statements) if i not in broken], truth, names)}
    wrong = {i for i, s in enumerate(statements) if keys(units(s, names), "full") - right}
    result["errors"] = {
        "wrong_statements": len(wrong), "wrong_stopped_by_gate": len(wrong & broken.keys()),
        "correct_stopped_by_gate": len(broken.keys() - wrong),
        "rules": dict(sorted(Counter(r for rs in broken.values() for r in rs).items())),
        "wrong_fields": dict(Counter("+".join(difference(u, t_units)) for i in sorted(wrong) for u in units(statements[i], names)
                                     if not keys([u], "full") <= right).most_common())}
    found = keys([u for s in statements for u in units(s, names)], "full")
    show = lambda k: [sorted(x) if isinstance(x, frozenset) else x for x in k]
    result["wrong"] = sorted((show(k) for k in found - right), key=str)
    result["missed"] = sorted((show(k) for k in right - found), key=str)
    return result


def main():
    truth, names, results = reference(), product_names(), {}
    for run in sys.argv[1:] or sorted(p.stem for p in RUNS.glob("*.json")):
        results[run] = evaluate(json.loads((RUNS / f"{run}.json").read_text()), truth, names)
    print(f"{'run':14}{'level':10}{'found':>6}{'right':>6}{'truth':>6}{'prec':>7}{'recall':>7}{'F1':>7}")
    for run, r in results.items():
        for part in ("raw", "gated"):
            for level in LEVELS:
                s = r[part][level]
                print(f"{run + ' ' + part:14}{level:10}{s['found']:6}{s['correct']:6}{s['truth']:6}{s['precision']:7.2f}{s['recall']:7.2f}{s['f1']:7.2f}")
        print(f"{'':14}labels fully right {r['raw']['labels_fully_right']} of 29; " + json.dumps(r["errors"]))
    if not sys.argv[1:]:
        (B.LABELS / "scores.json").write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
