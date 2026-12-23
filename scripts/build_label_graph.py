"""Build the label graph of article 5: a graph of its own, apart from the one of articles 1-4.

Nothing in ontology/, vocab/, shapes/ or data/rdf/ is changed, and scripts/load_stardog.py does not know these files.
The dependency goes one way: the manifest below also lists the Connecticut files of articles 1-4 (products,
substances, claims) that the questions of article 5 need. They are read as they are.

  labels/vocabulary.ttl            conditions (labels/vocab/conditions.csv, labels from MeSH and Wikidata) and aims
  data/rdf-labels/labels.ttl       the 29 pinned labels with version, date and indications text
  data/rdf-labels/reference.ttl    the hand-made reference set (labels/reference.xlsx) as indication statements
  data/rdf-labels/manifest.csv     every file of the label graph and its named graph

Run after scripts/fetch_labels.py and scripts/build_rdf.py. Look-ups are cached in data/raw/label-vocab/.
Usage: .venv/bin/python scripts/build_label_graph.py
"""
import csv
import json
import re
from pathlib import Path

import openpyxl
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS, SKOS, XSD

import fetch_wikidata_labels
import resolve_vocab

ROOT = Path(__file__).resolve().parent.parent
LABELS, OUT = ROOT / "labels", ROOT / "data" / "rdf-labels"
CACHE = ROOT / "data" / "raw" / "label-vocab"  # apart from data/raw/mesh, whose hash is in the other graph's lineage
fetch_wikidata_labels.RAW = resolve_vocab.RAW = CACHE

BASE = "https://dgg32.github.io/glp/"
DM = Namespace(BASE + "ontology#")
DMSUB = Namespace(BASE + "vocab/substance/")
DMIND = Namespace(BASE + "vocab/indication/")
LBL = Namespace(BASE + "labels/ontology#")
COND = Namespace(BASE + "labels/vocab/condition/")
AIM = Namespace(BASE + "labels/vocab/aim/")
DATA = Namespace(BASE + "labels/data/")
GRAPH = Namespace(BASE + "labels/graph/")
MESH = Namespace("http://id.nlm.nih.gov/mesh/")
WD = Namespace("http://www.wikidata.org/entity/")
MATCH = {"exact": SKOS.exactMatch, "close": SKOS.closeMatch, "broad": SKOS.broadMatch}
DRAFTED = "Japanese and Chinese labels not taken from Wikidata were drafted 2026-12-23 and are pending native-speaker review."

# files of articles 1-4 the label graph reads (Connecticut only, no Japanese data)
BASE_FILES = ["ontology/diabetes-market.ttl", "ontology/imports/idmp-o-1.4.0-extract.ttl", "vocab/therapeutic-class.ttl",
              "vocab/substance.ttl", "vocab/indication.ttl", "vocab/nucc-specialty.ttl", "data/rdf/products.ttl",
              "data/rdf/npi-registry.ttl", "data/rdf/cms-partd-2024.ttl"]
OWN_FILES = {"ontology": "labels/ontology.ttl", "vocabulary": "labels/vocabulary.ttl", "labels": "data/rdf-labels/labels.ttl",
             "reference": "data/rdf-labels/reference.ttl", "shapes": "labels/shapes.ttl"}


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def split(s, sep="|"):
    return [x.strip() for x in str(s or "").split(sep) if x.strip()]


def squeeze(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def new_graph():
    g = Graph()
    for prefix, ns in (("lbl", LBL), ("dm", DM), ("dmsub", DMSUB), ("dmind", DMIND), ("cond", COND), ("aim", AIM),
                       ("mesh", MESH), ("wd", WD), ("skos", SKOS), ("dcterms", DCTERMS)):
        g.bind(prefix, ns)
    return g


def add_scheme(g, scheme, titles, description):
    g.add((scheme, RDF.type, SKOS.ConceptScheme))
    for lang, title in titles.items():
        g.add((scheme, DCTERMS.title, Literal(title, lang=lang)))
        g.add((scheme, RDFS.label, Literal(title, lang=lang)))
    g.add((scheme, DCTERMS.description, Literal(description, lang="en")))
    g.add((scheme, SKOS.editorialNote, Literal(DRAFTED, lang="en")))


def add_concept(g, node, cls, scheme, pref, alt=(), definition="", scope_note=""):
    g.add((node, RDF.type, SKOS.Concept))
    g.add((node, RDF.type, cls))
    g.add((node, SKOS.inScheme, scheme))
    g.add((node, SKOS.topConceptOf, scheme))
    g.add((scheme, SKOS.hasTopConcept, node))
    for lang, label in pref.items():
        g.add((node, SKOS.prefLabel, Literal(label, lang=lang)))
        g.add((node, RDFS.label, Literal(label, lang=lang)))
    for a in sorted(set(alt) - {pref["en"]}):
        g.add((node, SKOS.altLabel, Literal(a, lang="en")))
    if definition:
        g.add((node, SKOS.definition, Literal(definition, lang="en")))
    if scope_note:
        g.add((node, SKOS.scopeNote, Literal(scope_note, lang="en")))


def build_vocabulary():
    g = new_graph()
    conditions = read(LABELS / "vocab" / "conditions.csv")
    # Only an exact descriptor supplies English label, terms, definition and the Wikidata item; any other means something else.
    exact = {c["mesh_id"] for c in conditions if c["mesh_match"] == "exact"}
    mesh = resolve_vocab.mesh_descriptors(exact)
    wikidata = fetch_wikidata_labels.wikidata_labels("P486", exact)
    scheme = URIRef(BASE + "labels/vocab/condition")
    add_scheme(g, scheme, {"en": "Conditions in drug labels", "ja": "添付文書の疾患・状態", "zh": "药品说明书中的疾病或状态"},
               "Conditions that the indications in the 29 labels require of the patient, linked to MeSH.")
    for c in conditions:
        node, m = COND[c["id"]], mesh.get(c["mesh_id"], {"label": c["pref_en"], "terms": split(c["alt_en"]),
                                                         "scope": c["definition_en"]})
        w, keep = wikidata.get(c["mesh_id"], {}), split(c["keep_curated"])
        pref = {"en": m["label"]}
        for lang, found in (("ja", w.get("ja")), ("zh", w.get("zh_hans"))):
            pref[lang] = found if found and lang not in keep else c[f"pref_{lang}"]
        add_concept(g, node, LBL.Condition, scheme, pref, m["terms"], m["scope"], c["scope_note_en"])
        g.add((node, MATCH[c["mesh_match"]], MESH[c["mesh_id"]]))
        if w:
            g.add((node, SKOS.exactMatch, WD[w["item"]]))
        if c["base_indication"]:
            g.add((node, SKOS.exactMatch, DMIND[c["base_indication"]]))
        for other in split(c["alternative_to"]):
            g.add((node, LBL.alternativeTo, COND[other]))
    scheme = URIRef(BASE + "labels/vocab/aim")
    add_scheme(g, scheme, {"en": "Therapeutic aims", "ja": "治療目的", "zh": "治疗目的"},
               "What a product is meant to achieve according to an indication statement in its label.")
    for a in read(LABELS / "vocab" / "aims.csv"):
        add_concept(g, AIM[a["id"]], LBL.TherapeuticAim, scheme, {l: a[f"pref_{l}"] for l in ("en", "ja", "zh")},
                    definition=a["definition_en"])
    return g


def label_node(set_id):
    return DATA[f"label/{set_id}"]


def build_labels(manifest):
    g = new_graph()
    texts = {t["set_id"]: t["text"] for t in json.loads((ROOT / "data" / "clean" / "fda_label_texts.json").read_text())}
    for set_id, m in manifest.items():
        node, d = label_node(set_id), m["effective_time"]
        g.add((node, RDF.type, LBL.DrugLabel))
        g.add((node, RDFS.label, Literal(f"{m['label']}: {', '.join(m['products'])}", lang="en")))
        g.add((node, DCTERMS.identifier, Literal(set_id)))
        g.add((node, LBL.labelVersion, Literal(int(m["version"]))))
        g.add((node, LBL.effectiveDate, Literal(f"{d[:4]}-{d[4:6]}-{d[6:]}", datatype=XSD.date)))
        g.add((node, LBL.indicationsText, Literal(squeeze(texts[set_id]))))
        g.add((node, RDFS.seeAlso, URIRef(f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}")))
    return g


def add_statement(g, node, set_id, products, conditions, aim, quote, min_age=None, substance=None, named=None, remark=None):
    """One indication statement; products are IRIs, everything else as in labels/GUIDELINES.md."""
    g.add((node, RDF.type, LBL.IndicationStatement))
    g.add((node, LBL.statedIn, label_node(set_id)))
    for p in products:
        g.add((p, LBL.hasIndicationStatement, node))
    for c in conditions:
        g.add((node, LBL.requiresCondition, COND[c]))
    if aim:
        g.add((node, LBL.hasAim, AIM[aim.replace(" ", "-")]))
    if quote:
        g.add((node, LBL.quote, Literal(squeeze(quote))))
    if min_age is not None:
        g.add((node, LBL.minimumPatientAge, Literal(int(min_age))))
    if substance:
        g.add((node, LBL.aboutSubstance, substance))
    if named:
        g.add((node, LBL.productAsNamed, Literal(named)))
    if remark:
        g.add((node, RDFS.comment, Literal(remark, lang="en")))


def add_shortcuts(g):
    """lbl:indicatedFor from the statements that require exactly one condition (OWL cannot count them)."""
    for product, statement in list(g.subject_objects(LBL.hasIndicationStatement)):
        conditions = list(g.objects(statement, LBL.requiresCondition))
        if len(conditions) == 1:
            g.add((product, LBL.indicatedFor, conditions[0]))


def base_products():
    """Lower-case product name -> IRI, from the products of articles 1-4."""
    g = Graph().parse(ROOT / "data" / "rdf" / "products.ttl")
    return {str(g.value(p, RDFS.label)).lower(): p for p in g.subjects(RDF.type, DM.MedicinalProduct)}


def products_of(label, named, products):
    """The Part D products a statement is about: the named one if Part D has it as a product of its own (SYNJARDY XR),
    otherwise all products of the label (WEGOVY tablets are part of the product Wegovy)."""
    if named and named.lower() in products:
        return [products[named.lower()]]
    return [products[p.lower()] for p in label["products"]]


def reference_rows():
    sheet = openpyxl.load_workbook(LABELS / "reference.xlsx", read_only=True, data_only=True)["Reference"]
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(header, r)) for r in rows if any(v is not None for v in r)]


def build_reference(manifest):
    g, products = new_graph(), base_products()
    by_number, count = {m["label"]: (s, m) for s, m in manifest.items()}, {}
    for r in reference_rows():
        set_id, label = by_number[r["label"]]
        count[r["label"]] = n = count.get(r["label"], 0) + 1
        add_statement(g, DATA[f"reference/{r['label']}-{n}"], set_id, products_of(label, r["product"], products),
                      [r["condition"], *split(r["also_required"], ";")], r["aim"], r["quote"], r["min_age"],
                      DMSUB[r["component"].lower()] if r["component"] else None, r["product"], r["remark"])
    add_shortcuts(g)
    return g


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((LABELS / "manifest.json").read_text())
    for file, g in ((OWN_FILES["vocabulary"], build_vocabulary()), (OWN_FILES["labels"], build_labels(manifest)),
                    (OWN_FILES["reference"], build_reference(manifest))):
        g.serialize(ROOT / file, format="turtle")
        print(f"wrote {file}: {len(g)} triples")
    with open(OUT / "manifest.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "graph"])
        w.writerows((file, GRAPH["base/" + Path(file).stem]) for file in BASE_FILES)
        w.writerows((file, GRAPH[name]) for name, file in OWN_FILES.items())


if __name__ == "__main__":
    main()
