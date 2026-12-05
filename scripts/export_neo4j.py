"""Write the Neo4j import tables that the Ontology Graph Spec model maps (data/neo4j/{nodes,relationships}/*.csv).

Source: the Snowflake export tables in data/snowflake/ (generated from the RDF graph by export_snowflake.py and
parity-checked against the SPARQL queries), so Snowflake and Neo4j read the same numbers. One fact is not in
those tables: the indications of the Japanese products, read from data/rdf/ndb-products.ttl.

The columns of every table are the property ids of the model (semantic/ogs/diabetes-market.ogs.json, written by
build_ogs.py); relationship tables have from_<key>, to_<key>. The script fails if a table's columns differ from
the model's, so the model stays the single description of the import. Lists are |-separated, booleans
true/false, empty means absent. The data is pseudonymized but re-identifiable (see .gitignore): not published.

Usage: .venv/bin/python scripts/export_neo4j.py
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import SKOS

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "snowflake"
MODEL = ROOT / "semantic" / "ogs" / "diabetes-market.ogs.json"
DM = Namespace("https://dgg32.github.io/glp/ontology#")
VOCAB = "https://dgg32.github.io/glp/vocab/"
SCHEME = {"Substance": "substance", "TherapeuticClass": "therapeutic-class", "Specialty": "specialty",
          "Indication": "indication", "Prefecture": "prefecture", "SexAgeGroup": "sex-age",
          "CareSetting": "care-setting", "JapaneseDrugClass": "jp-drug-class"}
LABEL_KIND = {"Substance": "substance", "TherapeuticClass": "therapeutic_class", "Specialty": "specialty",
              "Indication": "indication", "Prefecture": "prefecture", "SexAgeGroup": "sex_age_group",
              "CareSetting": "care_setting", "JapaneseDrugClass": "jp_drug_class"}


def read(name):
    with open(SRC / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def lst(values):
    return "|".join(v for v in values if v)


# ---------------------------------------------------------------- vocabulary labels (alt and hidden, per language)
labels = defaultdict(list)    # (kind, id, type, lang) -> [labels]
for r in read("VOCAB.LABEL"):
    labels[(r["CONCEPT_KIND"], r["CONCEPT_ID"], r["LABEL_TYPE"], r["LANGUAGE"])].append(r["LABEL"])


def concept(node, cid, row, en, ja, zh):
    kind = LABEL_KIND[node]
    out = dict(id=cid, iri=row["IRI"], prefLabel=row[en], prefLabel_ja=row.get(ja) or "", prefLabel_zh=row.get(zh) or "",
               inScheme=VOCAB + SCHEME[node])
    for lang in ("en", "ja", "zh"):
        out[f"altLabels_{lang}"] = lst(sorted(labels[(kind, cid, "alt", lang)]))
    return out


def hidden(node, cid):
    kind = LABEL_KIND[node]
    return lst(sorted({l for lang in ("en", "ja", "zh") for l in labels[(kind, cid, "hidden", lang)]}))


def nodes():
    out = defaultdict(list)
    for r in read("US.PRESCRIBER"):
        out["HealthcareProfessional"].append(dict(pseudonymousId=r["PRESCRIBER_ID"], iri=r["IRI"], city=r["CITY"],
                                                  cmsPrescriberType=r["CMS_PRESCRIBER_TYPE"], state=r["STATE"]))
    for r in read("US.PRESCRIPTION"):
        out["Prescription"].append(dict(
            id=r["PRESCRIPTION_ID"], beneficiaryCountSuppressed=r["BENEFICIARIES_SUPPRESSED"], dataYear=r["DATA_YEAR"],
            total30DayFills=r["TOTAL_30DAY_FILLS"], totalBeneficiaries=r["TOTAL_BENEFICIARIES"],
            totalClaims=r["TOTAL_CLAIMS"], totalDaySupply=r["TOTAL_DAY_SUPPLY"], totalDrugCost=r["TOTAL_DRUG_COST"]))
    for r in read("US.PRODUCT"):
        out["MedicinalProduct"].append(dict(id=r["PRODUCT_ID"], iri=r["IRI"], name=r["BRAND_NAME"],
                                            cmsGenericName=r["CMS_GENERIC_NAME"], isCombinationProduct=r["IS_COMBINATION"]))
    ndb = Graph().parse(ROOT / "data" / "rdf" / "ndb-products.ttl")
    for r in read("JP.PRODUCT"):
        hidden_jp = sorted(str(o) for o in ndb.objects(URIRef(r["IRI"]), SKOS.hiddenLabel))
        out["MedicinalProduct"].append(dict(
            id=r["PRODUCT_ID"], iri=r["IRI"], name_ja=r["PRODUCT_NAME_JA"], hiddenLabels=lst(hidden_jp), receiptCode=r["PRODUCT_ID"],
            yjCode=r["YJ_CODE"], nhiPrice=r["NHI_PRICE"], dispensingUnit=r["DISPENSING_UNIT"], routeOfAdministration=r["ROUTE"],
            isGeneric=r["IS_GENERIC"], isOriginator=r["IS_ORIGINATOR"], isCombinationProduct=r["IS_COMBINATION"]))
    for r in read("JP.PRODUCT_PRICE"):  # one per product and fiscal year (ontology 0.7.0), ids as in the graph
        out["NhiPriceListing"].append(dict(id=f"{r['PRODUCT_ID']}/price/{r['FISCAL_YEAR']}", fiscalYear=r["FISCAL_YEAR"],
                                           listedPrice=r["NHI_PRICE"]))
    for r in read("VOCAB.SUBSTANCE"):
        c = concept("Substance", r["SUBSTANCE_ID"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(hiddenLabels=hidden("Substance", r["SUBSTANCE_ID"]), atcCodes=r["ATC_CODES"], rxcui=r["RXCUI"], meshId=r["MESH_ID"])
        out["Substance"].append(c)
    for r in read("VOCAB.THERAPEUTIC_CLASS"):
        c = concept("TherapeuticClass", r["CLASS_ID"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(definition=r["DEFINITION_EN"], notation=r["NOTATION"])
        out["TherapeuticClass"].append(c)
    for r in read("VOCAB.SPECIALTY"):
        c = concept("Specialty", r["SPECIALTY_CODE"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(definition=r["DEFINITION_EN"])
        out["Specialty"].append(c)
    for r in read("VOCAB.INDICATION"):
        c = concept("Indication", r["INDICATION_ID"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(meshId=r["MESH_ID"])
        out["Indication"].append(c)
    for r in read("US.ORGANIZATION"):
        out["Organization"].append(dict(id=r["ORGANIZATION_ID"], iri=r["IRI"], name=r["NAME_EN"], name_ja=r["NAME_JA"],
                                        name_zh=r["NAME_ZH"], lei=r["LEI"], altNames=r["ALT_NAMES"]))
    for r in read("JP.ORGANIZATION"):
        out["Organization"].append(dict(id=r["ORGANIZATION_ID"], iri=r["IRI"], name=r["NAME_EN"], name_ja=r["NAME_JA"]))
    for r in read("VOCAB.PREFECTURE"):
        c = concept("Prefecture", r["PREFECTURE_CODE"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(notation=r["PREFECTURE_CODE"], isoCode=r["ISO_CODE"], wikidataId=r["WIKIDATA_ID"])
        out["Prefecture"].append(c)
    for r in read("VOCAB.SEX_AGE_GROUP"):
        c = concept("SexAgeGroup", r["SEX_AGE_CODE"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(minAge=r["MIN_AGE"])
        out["SexAgeGroup"].append(c)
    for r in read("VOCAB.CARE_SETTING"):
        c = concept("CareSetting", r["CARE_SETTING_ID"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(definition=r["DEFINITION_EN"])
        out["CareSetting"].append(c)
    for r in read("VOCAB.JP_DRUG_CLASS"):
        c = concept("JapaneseDrugClass", r["JP_CLASS_CODE"], r, "PREF_LABEL_EN", "PREF_LABEL_JA", "PREF_LABEL_ZH")
        c.update(notation=r["JP_CLASS_CODE"])
        out["JapaneseDrugClass"].append(c)
    # Data Cube: one slice per product, care setting and breakdown; the national total is the same in all three
    totals = {(r["PRODUCT_ID"], r["CARE_SETTING_ID"]): r for r in read("JP.NATIONAL_TOTAL")}
    slices = {}
    for r in read("JP.QUANTITY"):
        sid = f"{r['PRODUCT_ID']}/{r['CARE_SETTING_ID']}/{r['BREAKDOWN']}"
        if sid not in slices:
            t = totals[(r["PRODUCT_ID"], r["CARE_SETTING_ID"])]
            slices[sid] = dict(id=sid, breakdown=r["BREAKDOWN"], masked=t["IS_MASKED"], totalQuantity=t["TOTAL_QUANTITY"])
        out["Observation"].append(dict(id=f"{sid}/{r['CELL']}", masked=r["IS_MASKED"], month=r["MONTH"], quantity=r["QUANTITY"]))
    out["QuantitySlice"] = list(slices.values())
    return out


def relationships():
    out = defaultdict(list)
    R = lambda rid, f, t: out[rid].append((f, t))
    for r in read("US.PRESCRIPTION"):
        R("prescribed-by", r["PRESCRIPTION_ID"], r["PRESCRIBER_ID"])
        R("for-product", r["PRESCRIPTION_ID"], r["PRODUCT_ID"])
    for t in ("US.PRODUCT_SUBSTANCE", "JP.PRODUCT_SUBSTANCE"):
        for r in read(t):
            R("has-active-substance", r["PRODUCT_ID"], r["SUBSTANCE_ID"])
    for r in read("US.PRODUCT_INDICATION"):
        R("has-indication", r["PRODUCT_ID"], r["INDICATION_ID"])
    g = Graph().parse(ROOT / "data" / "rdf" / "ndb-products.ttl")
    for s, o in sorted(g.subject_objects(DM.hasIndication)):
        R("has-indication", str(s).rsplit("/", 1)[1], str(o).rsplit("/", 1)[1])
    for r in read("US.PRESCRIBER_SPECIALTY"):
        R("has-specialty", r["PRESCRIBER_ID"], r["SPECIALTY_CODE"])   # rdfs:subPropertyOf: primary ones too
        if r["IS_PRIMARY"] == "true":
            R("has-primary-specialty", r["PRESCRIBER_ID"], r["SPECIALTY_CODE"])
    for r in read("JP.PRODUCT"):
        R("in-japanese-drug-class", r["PRODUCT_ID"], r["JP_CLASS_CODE"])
        if r["ORGANIZATION_ID"]:
            R("manufactured-by", r["PRODUCT_ID"], r["ORGANIZATION_ID"])
    for r in read("JP.PRODUCT_PRICE"):
        R("has-nhi-price-listing", r["PRODUCT_ID"], f"{r['PRODUCT_ID']}/price/{r['FISCAL_YEAR']}")
    for r in read("US.PRODUCT_MANUFACTURER"):
        R("manufactured-by", r["PRODUCT_ID"], r["ORGANIZATION_ID"])
    for r in read("VOCAB.SUBSTANCE"):
        if r["CLASS_ID"]:
            R("in-therapeutic-class", r["SUBSTANCE_ID"], r["CLASS_ID"])
    for r in read("JP.ORGANIZATION"):
        if r["CORPORATE_GROUP_ID"]:
            R("part-of-corporate-group", r["ORGANIZATION_ID"], r["CORPORATE_GROUP_ID"])
    for table, key, broader, rid in (("VOCAB.THERAPEUTIC_CLASS", "CLASS_ID", "BROADER_CLASS_ID", "broader-therapeuticclass"),
                                     ("VOCAB.SPECIALTY", "SPECIALTY_CODE", "BROADER_SPECIALTY_CODE", "broader-specialty"),
                                     ("VOCAB.JP_DRUG_CLASS", "JP_CLASS_CODE", "BROADER_JP_CLASS_CODE", "broader-japanesedrugclass"),
                                     ("VOCAB.CARE_SETTING", "CARE_SETTING_ID", "BROADER_CARE_SETTING_ID", "broader-caresetting"),
                                     ("VOCAB.SEX_AGE_GROUP", "SEX_AGE_CODE", "SEX", "broader-sexagegroup")):
        for r in read(table):
            if r[broader]:
                R(rid, r[key], r[broader])
    for r in read("VOCAB.JP_CLASS_MATCH"):
        R(f"{r['MATCH_TYPE']}-match", r["JP_CLASS_CODE"], r["CLASS_ID"])
    seen = set()
    for r in read("JP.QUANTITY"):
        sid = f"{r['PRODUCT_ID']}/{r['CARE_SETTING_ID']}/{r['BREAKDOWN']}"
        oid = f"{sid}/{r['CELL']}"
        if sid not in seen:
            seen.add(sid)
            R("about-product", sid, r["PRODUCT_ID"])
            R("care-setting", sid, r["CARE_SETTING_ID"])
        R("observation", sid, oid)
        if r["PREFECTURE_CODE"]:
            R("prefecture", oid, r["PREFECTURE_CODE"])
        if r["SEX_AGE_CODE"]:
            R("sex-age-group", oid, r["SEX_AGE_CODE"])
    return out


def main():
    model = json.loads(MODEL.read_text())
    tables = model["extensions"]["data_source_tables"]
    mappings = model["extensions"]["data_source_mappings"]["neo4j-import"]
    data_nodes, data_rels = nodes(), relationships()
    errors, summary = [], []
    for m in mappings:
        t = tables[m["table"]]
        cols = [c["name"] for c in t["columns"]]
        path = ROOT / t["source"]
        path.parent.mkdir(parents=True, exist_ok=True)
        if m["type"] == "NODE":
            rows = data_nodes.pop(m["node"], None)
            if rows is None:
                errors.append(f"no data for node {m['node']}")
                continue
            extra = {k for r in rows for k in r} - set(cols)
            if extra:
                errors.append(f"{m['node']}: columns not in the model: {sorted(extra)}")
            keys = [r[m["key"][0]] for r in rows]
            if len(keys) != len(set(keys)):
                errors.append(f"{m['node']}: duplicate keys")
            out = [{c: r.get(c, "") or "" for c in cols} for r in rows]
        else:
            pairs = data_rels.pop(m["relationship"], [])
            if not pairs:
                print(f"  note: no {m['relationship']} relationships in the data (empty table)")
            if len(pairs) != len(set(pairs)):
                errors.append(f"{m['relationship']}: duplicate pairs")
            out = [dict(zip(cols, p)) for p in sorted(set(pairs))]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(out)
        summary.append((path.relative_to(ROOT), len(out)))
    errors += [f"data for {k} has no mapping in the model" for k in list(data_nodes) + list(data_rels)]
    for p, n in summary:
        print(f"  {n:>7}  {p}")
    if errors:
        sys.exit("FAILED:\n  " + "\n  ".join(errors))
    print(f"wrote {len(summary)} tables")


if __name__ == "__main__":
    main()
