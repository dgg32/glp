"""Run the semantic layer locally on DuckDB and check it against the graph: no Snowflake, no Stardog.

Needs data/duckdb/glp.duckdb (scripts/load_duckdb.py). Run with .venv-duckdb (DuckDB 2.0.0; the community
extensions rdf, ossie and semantic_views are installed on first use). Expected results come from the graph, as stored in
data/snowflake/tables.json ("parity", written by export_snowflake.py from the SPARQL queries).

1. Virtual graph: the business SPARQL queries run through the rdf extension's execute_sparql() over
   mapping/glp.r2rml.ttl (R2RML translated to DuckDB SQL), the same mapping Stardog's virtual graph uses.
2. Ossie: the OSI 0.1.1 YAML from build_osi.py, upgraded to the Ossie 0.2.0.dev0 document shape (one model at
   the root instead of a semantic_model array) and split into one model per fact table. The split is needed
   because the ossie extension refuses a model in which two fact tables share a dimension ("more than one join
   path"), which Snowflake semantic views resolve from each metric's own table. Written to data/duckdb/ossie/.

Exits non-zero if any check differs from the graph.
"""
import copy, json, re, sys
from decimal import Decimal
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "duckdb" / "glp.duckdb"
MAPPING = ROOT / "mapping" / "glp.r2rml.ttl"
OSSIE = ROOT / "data" / "duckdb" / "ossie"
PARITY = json.loads((ROOT / "data" / "snowflake" / "tables.json").read_text())["parity"]

# SPARQL query -> file; the graph original where the rdf extension translates it, else its virtual twin.
SPARQL = {
    "sglt2-vs-glp1-by-specialty": "queries/virtual/sglt2-vs-glp1-by-specialty.rq",  # original: IF over a subquery
    "cost-per-claim-by-class": "queries/cost-per-claim-by-class.rq",                  # uses skos:broader*
    "jp-class-share-yen": "queries/jp-class-share-yen.rq",
    "jp-age-profile-by-class": "queries/jp-age-profile-by-class.rq",
    "jp-boehringer-share-by-class": "queries/jp-boehringer-share-by-class.rq",
    "jp-generic-share-by-month": "queries/jp-generic-share-by-month.rq",
    "jp-glp1-monthly-uptake": "queries/jp-glp1-monthly-uptake.rq",
    "jp-sglt2-share-by-prefecture": "queries/jp-sglt2-share-by-prefecture.rq",
    "jp-vs-connecticut-class-mix": "queries/jp-vs-connecticut-class-mix.rq",
}
# Not checked: jp-glp1-by-japanese-category-reasoning needs a reasoner (owl:equivalentClass), which the
# rdf extension does not have: it returns 0 rows instead of 3.


def norm(v):
    try:
        return Decimal(str(v)).normalize()
    except ArithmeticError:
        return str(v)


def rows_of(expected):
    if isinstance(expected, dict):
        return [[k] + (v if isinstance(v, list) else [v]) for k, v in expected.items()]
    return [list(x.values()) if isinstance(x, dict) else list(x) for x in expected]


def same(got, expected):
    """Equal as multisets; the graph result may hold only the leading columns."""
    exp = rows_of(expected)
    width = len(exp[0]) if exp else 0
    return sorted(tuple(map(norm, r[:width])) for r in got) == sorted(tuple(map(norm, r)) for r in exp)


def check_sparql(con):
    con.execute("INSTALL rdf FROM community")
    con.execute("LOAD rdf")
    assert con.execute("SELECT is_valid_r2rml(?)", [str(MAPPING)]).fetchone()[0], "mapping is not valid R2RML"
    results = {}
    for name, path in SPARQL.items():
        text = (ROOT / path).read_text()
        text = re.sub(r"(?m)^\s*FROM\s+(NAMED\s+)?<[^>]+>\s*$", "", text)  # graph names: the mapping is one graph
        got = con.execute("SELECT * FROM execute_sparql(?, ?)", [text, str(MAPPING)]).fetchall()
        if name == "sglt2-vs-glp1-by-specialty":  # graph result keeps specialty, SGLT2 and GLP-1 claims only
            got = [(r[0], r[2], r[3]) for r in got]
        results[f"sparql {name}"] = same(got, PARITY[name])
    return results


def ossie_models():
    """OSI 0.1.1 (build_osi.py) -> Ossie 0.2.0.dev0, one model per fact table."""
    OSSIE.mkdir(parents=True, exist_ok=True)
    splits = {"diabetes-market": {"us-class": {"prescription_class_company", "organization"},
                                  "us-company": {"prescription_class"}},
              "japan-market": {f"jp-{f}": {"national_value", "prefecture_value", "month_value", "sex_age_value"} - {f}
                               for f in ("national_value", "prefecture_value", "month_value", "sex_age_value")}}
    for source, parts in splits.items():
        doc = yaml.safe_load((ROOT / "semantic" / f"{source}.osi.yaml").read_text())
        (model,) = doc["semantic_model"]
        model = {"version": "0.2.0.dev0", **model}
        for part, drop in parts.items():
            m = copy.deepcopy(model)
            m["name"] = f"{model['name']}_{part.upper().replace('-', '_')}"
            m["datasets"] = [d for d in m["datasets"] if d["name"] not in drop]
            m["relationships"] = [r for r in m.get("relationships", []) if r["from"] not in drop and r["to"] not in drop]
            m["metrics"] = [x for x in m["metrics"] if not any(f"{d}." in json.dumps(x["expression"]) for d in drop)]
            (OSSIE / f"{part}.ossie.yaml").write_text(yaml.safe_dump(m, allow_unicode=True, sort_keys=False))


def check_ossie(con):
    con.execute("INSTALL ossie FROM community")
    con.execute("LOAD ossie")
    ossie_models()

    def query(model, metrics, dims, filters=()):
        con.execute("CALL ossie_load(?)", [str(OSSIE / f"{model}.ossie.yaml")])
        return con.execute("SELECT * FROM ossie_query(?, ?, ?)", [metrics, dims, list(filters)]).fetchall()

    results = {}
    r = query("us-class", ["sglt2_claims", "glp1_claims"], ["specialty.specialty_name"])
    results["ossie sglt2-vs-glp1-by-specialty"] = (
        {s: [int(a), int(b)] for s, a, b in r if a or b} == PARITY["sglt2-vs-glp1-by-specialty"])
    # The SPARQL query counts single-ingredient products only; the class metrics count a combination in each class.
    r = query("us-class", ["class_claims", "class_drug_cost"], ["therapeutic_class.class_name"],
              ["product.is_combination = FALSE"])
    got = {c: [int(a), round(float(b))] for c, a, b in r}
    results["ossie cost-per-claim-by-class"] = all(got.get(k) == v for k, v in PARITY["cost-per-claim-by-class"].items())
    r = query("jp-prefecture_value", ["prefecture_sglt2_value_share", "prefecture_value_yen_all"],
              ["prefecture.prefecture_name_ja"])
    got = {p: (round(100 * float(s), 1), round(float(t) / 1e6)) for p, s, t in r}
    results["ossie jp-sglt2-share-by-prefecture"] = got == {
        x["prefecture"]: (float(x["sglt2SharePct"]), int(x["allYenMillion"])) for x in PARITY["jp-sglt2-share-by-prefecture"]}
    return results


def check_semantic_views(con):
    """The four semantic views ported from Snowflake (load_duckdb.py), queried with SEMANTIC_VIEW(...).
    A semantic view keeps prescribers without a primary specialty as a NULL group; the graph query drops them."""
    con.execute("LOAD semantic_views")
    con.execute("SET search_path = 'glp.SEMANTIC,glp.main'")
    results = {}
    for view in ("DIABETES_MARKET", "DIABETES_MARKET_OSI"):
        r = con.execute(f"SELECT * FROM SEMANTIC_VIEW({view} DIMENSIONS specialty.specialty_name "
                        "METRICS sglt2_claims, glp1_claims)").fetchall()
        results[f"semantic_views {view} sglt2-vs-glp1-by-specialty"] = (
            {s: [int(a), int(b)] for s, a, b in r if s is not None and (a or b)} == PARITY["sglt2-vs-glp1-by-specialty"])
        r = con.execute(f"SELECT * FROM SEMANTIC_VIEW({view} DIMENSIONS therapeutic_class.class_name "
                        "METRICS class_claims, class_drug_cost WHERE product.is_combination = FALSE)").fetchall()
        got = {c: [int(a), round(float(b))] for c, a, b in r}
        results[f"semantic_views {view} cost-per-claim-by-class"] = all(
            got.get(k) == v for k, v in PARITY["cost-per-claim-by-class"].items())
    for view in ("JAPAN_MARKET", "JAPAN_MARKET_OSI"):
        r = con.execute(f"SELECT * FROM SEMANTIC_VIEW({view} DIMENSIONS prefecture.prefecture_name_ja "
                        "METRICS prefecture_sglt2_value_share, prefecture_value_yen_all)").fetchall()
        got = {p: (round(100 * float(s), 1), round(float(t) / 1e6)) for p, s, t in r}
        results[f"semantic_views {view} jp-sglt2-share-by-prefecture"] = got == {
            x["prefecture"]: (float(x["sglt2SharePct"]), int(x["allYenMillion"])) for x in PARITY["jp-sglt2-share-by-prefecture"]}
    return results


def main():
    con = duckdb.connect(str(DB), read_only=True)
    results = check_sparql(con) | check_ossie(con) | check_semantic_views(con)
    for name, ok in results.items():
        print(("MATCH " if ok else "DIFF  ") + name)
    failed = [n for n, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} match the graph")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
