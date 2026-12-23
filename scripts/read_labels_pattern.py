"""Reader A of article 5: indication statements by pattern matching, without a language model.

  A0  the code of articles 1-4 as it is (resolve_products.stated_indications): searches the text for the MeSH terms of
      three diseases and returns names only
  A1  the same keyword search with all ten conditions of labels/vocabulary.ttl
  A2  patterns for the sentence structure: who the patient is ("in adults with ..."), aim, age, ingredient, product

A2 was written by somebody who had already seen the 29 texts and the reference set, so its score is what patterns can
reach on known texts, not on new ones. Its first run scored F1 0.94 on whole statements (79 of 84 units, 5 without their
ingredient). Two defects were then fixed: CMS shortens ingredient names ("Dapaglifloz"), and a section mark "( 1 )" before
the ingredient hid it. labels/scores.json holds the result after that.

Output: labels/runs/<reader>.json, a list of {label, product, conditions, aim, min_age, component, quote}, the format
that scripts/score_labels.py reads for every reader.
Usage: .venv/bin/python scripts/read_labels_pattern.py
"""
import csv
import json
import re
from pathlib import Path

from rdflib import Graph
from rdflib.namespace import RDF, RDFS, SKOS

from build_label_graph import DM, LABELS, LBL, ROOT, squeeze
from resolve_products import LIMITING, stated_indications

RUNS = LABELS / "runs"
# How labels write the conditions, beyond the MeSH terms of the vocabulary
SPELLINGS = {"CVD": ["cardiovascular disease", "CV disease"], "CKD": ["chronic kidney disease"],
             "CVRisk": ["cardiovascular risk factors", "CV risk factors", "high risk for these events"],
             "DiabeticNephropathy": ["diabetic nephropathy"]}
UNTYPED = "diabetes mellitus"  # without a type: both types (rule 9 of labels/GUIDELINES.md)
AIMS = [("weight reduction", r"body weight|weight reduction"), ("glycemic control", r"glycemic control"),
        ("risk reduction", r"reduce the risk"), ("treatment", r"treatment of")]
POPULATION = re.compile(r"\b(?:adults?|patients)\b[^:]*?\bwith\b.*?(?=\bto (?:reduce|improve)\b|\bin adults\b|$)", re.I)


def labels():
    texts = json.loads((ROOT / "data" / "clean" / "fda_label_texts.json").read_text())
    manifest = json.loads((LABELS / "manifest.json").read_text())
    return {manifest[t["set_id"]]["label"]: (manifest[t["set_id"]], squeeze(t["text"])) for t in texts}


def product_names():
    with open(LABELS / "product_names.csv", newline="") as f:
        return {r["label"]: r["names"].split("|") for r in csv.DictReader(f)}


def vocabulary():
    """condition id -> English terms, and the pairs of conditions that are alternatives"""
    g = Graph().parse(LABELS / "vocabulary.ttl")
    key = lambda node: str(node).rsplit("/", 1)[1]
    terms = {key(c): {str(o) for p in (SKOS.prefLabel, SKOS.altLabel) for o in g.objects(c, p) if o.language == "en"}
             for c in g.subjects(RDF.type, LBL.Condition)}
    return terms, {(key(a), key(b)) for a, b in g.subject_objects(LBL.alternativeTo)}


def statement(label, conditions, product=None, aim=None, min_age=None, component=None, quote=None):
    return dict(label=label, product=product, conditions=sorted(conditions), aim=aim, min_age=min_age,
                component=component, quote=quote)


def read_a0(label, text):
    with open(ROOT / "scripts" / "indications.csv", newline="", encoding="utf-8") as f:
        found = stated_indications({"indications_and_usage": [text]}, list(csv.DictReader(f)))
    return [statement(label, [c]) for c in sorted(found)]


def read_a1(label, text, terms):
    rows = [{"id": c, "match_terms": "|".join(t), "implied_by_terms": UNTYPED if c in ("T1DM", "T2DM") else ""}
            for c, t in terms.items()]
    return [statement(label, [c]) for c in sorted(stated_indications({"indications_and_usage": [text]}, rows))]


def find_conditions(text, terms):
    """condition ids in text; at each place the longest term wins"""
    hits = [(m.start(), m.end(), c) for c, ts in terms.items() for t in [*ts, *SPELLINGS.get(c, [])]
            for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"(?!\w)", text, re.I)]
    hits += [(m.start(), m.end(), c) for m in re.finditer(UNTYPED, text, re.I) for c in ("T1DM", "T2DM")]
    return {c for s, e, c in hits if not any(a <= s and e <= b and b - a > e - s for a, b, _ in hits)}


def min_age(text):
    if m := re.search(r"\b(\d+) years", text):
        return int(m.group(1))
    return 18 if re.search(r"\badults?\b", text, re.I) and not re.search("pediatric", text, re.I) else None


def groups(conditions, alternatives):
    """Split a set at its alternatives: {CVD, Obesity, Overweight} -> {CVD, Obesity}, {CVD, Overweight}"""
    for a in sorted(conditions):
        for b in sorted(conditions):
            if (a, b) in alternatives:
                return groups(conditions - {a}, alternatives) + groups(conditions - {b}, alternatives)
    return [conditions]


def read_a2(label, text, terms, alternatives, names, ingredients):
    out, active = [], False
    lead = dict(start=None, conditions=set(), age=None, aim=None, product=None, component=None)
    # sentences, bullets and list introductions, with their positions in the text
    cuts = [0, *(m.end() for m in re.finditer(r"[.;:]\s+(?=\S)|\s[•●]\s|\so\s(?=[a-z])|(?=limitations of use)", text, re.I)), len(text)]
    for start, end in zip(cuts, cuts[1:]):
        part = text[start:end]
        if re.match("limitations of use", part, re.I):
            active = False
        elif re.search(r"\bindicated\b", part) and not LIMITING.search(part):
            active = True
            before = re.sub(r"^\W*(\d+\W+)*", "", part[:re.search(r"\bindicated\b", part).start()])  # without "( 1 )"
            named = [n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?! XR)(?!\w)", before)]
            own = next((i for i in ingredients if re.match(r"(?:.*\. )?(?:\w+ )?" + re.escape(i) + r"\b", before, re.I)), None)
            lead = dict(start=None, conditions=set(), age=None, aim=None, component=own,
                        product=named[0] if len(named) == 1 and not own else None)
        if not active or LIMITING.search(part):
            continue
        aim = next((a for a, pattern in AIMS if re.search(pattern, part, re.I)), None)
        people = [m.group(0) for m in POPULATION.finditer(part)]
        if part.rstrip().endswith(":"):  # introduces a list: remember what it says for the items
            lead["aim"] = aim or lead["aim"]
            if found := set().union(*(find_conditions(p, terms) for p in people)):
                lead.update(start=start, conditions=found, age=min_age(part))
            continue
        if aim == "treatment" and not people:  # "for the treatment of X in adults": X is the condition
            people = [part]
        quote = text[lead["start"] if lead["start"] is not None else start:end]
        for group in groups(set().union(lead["conditions"], *(find_conditions(p, terms) for p in people)), alternatives):
            own = [p for p in people if find_conditions(p, terms) & group]
            if own and (aim or lead["aim"]):
                age = min_age(" ".join(own))
                out.append(statement(label, group, lead["product"], aim or lead["aim"],
                                     lead["age"] if age is None and "pediatric" not in " ".join(own) else age,
                                     lead["component"], re.sub(r"[\s•o]*$", "", quote) if quote.endswith(" o ") else quote.strip(" •●")))
    unique = {}
    for s in out:  # full text and summary say the same: keep the first
        unique.setdefault(json.dumps({k: v for k, v in s.items() if k != "quote"}, sort_keys=True), s)
    return list(unique.values())


def ingredients_of():
    """Part D product name -> names of its active substances (from the graph: CMS shortens them, "Dapaglifloz")"""
    g = Graph().parse(ROOT / "data" / "rdf" / "products.ttl").parse(ROOT / "vocab" / "substance.ttl")
    return {str(g.value(p, RDFS.label)): sorted(str(o) for s in g.objects(p, DM.hasActiveSubstance)
                                                for o in g.objects(s, SKOS.prefLabel) if o.language == "en")
            for p in g.subjects(RDF.type, DM.MedicinalProduct)}


def main():
    RUNS.mkdir(exist_ok=True)
    (terms, alternatives), names, ingredients = vocabulary(), product_names(), ingredients_of()
    runs = {"A0": [], "A1": [], "A2": []}
    for label, (m, text) in sorted(labels().items()):
        runs["A0"] += read_a0(label, text)
        runs["A1"] += read_a1(label, text, terms)
        own = ingredients[m["products"][0]]
        runs["A2"] += read_a2(label, text, terms, alternatives, names.get(label, []), own if len(own) > 1 else [])
    for name, statements in runs.items():
        (RUNS / f"{name}.json").write_text(json.dumps(statements, ensure_ascii=False, indent=1) + "\n")
        print(f"{name}: {len(statements)} statements -> labels/runs/{name}.json")


if __name__ == "__main__":
    main()
