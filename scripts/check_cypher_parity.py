"""Check that every Cypher twin in queries/cypher/ returns what its SPARQL query returns.

Reference: the SPARQL query run on the generated RDF files (the pyoxigraph store of run_queries.py --local: all
graphs, union, no reasoning). The two reasoning queries cannot run locally; their reference is the "reasoning on"
table Stardog produced in docs/query-results.md (numbers there are rounded to 2 decimals). The queries about
provenance (provenance-of-a-graph, lineage-of-a-table) have no twin: the provenance graph is not in Neo4j.

Rows are compared as multisets, column by position (the twins return the same columns in the same order),
after normalizing: numbers to floats (exact match for local references, 0.005 for the Markdown ones), IRIs
without the project prefix. The order of the rows is reported separately (ties may legitimately differ).

Writes data/validation/cypher-parity.json. Exits 1 if any query differs.
Usage: .venv/bin/python scripts/check_cypher_parity.py [name-filter]
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from neo4j import GraphDatabase

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_neo4j import env  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PREFIX = "https://dgg32.github.io/glp/"


def norm(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(PREFIX, "")
    t = s.replace(",", "")
    if re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", t):
        return float(t)
    return s


def same(a, b, tol):
    if isinstance(a, float) and isinstance(b, float):
        scale = max(1.0, abs(a)) if tol < 1e-6 else 1.0   # exact: relative; Markdown: absolute 0.005
        return abs(a - b) <= tol * scale
    return a == b


def md_reference(name):
    """The 'reasoning on' table of a query in docs/query-results.md."""
    text = (ROOT / "docs" / "query-results.md").read_text(encoding="utf-8")
    section = text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0]
    block = section.split("*reasoning on", 1)[1]
    lines = [l for l in block.splitlines() if l.startswith("|")]
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    rows = [[c.strip() for c in l.strip("|").split("|")] for l in lines[2:]]
    return header, rows


def compare(ref, got, tol):
    ref_n = [tuple(norm(c) for c in r) for r in ref]
    got_n = [tuple(norm(c) for c in r) for r in got]
    unmatched_ref, unmatched_got = list(ref_n), []
    for g in got_n:
        hit = next((i for i, r in enumerate(unmatched_ref)
                    if len(r) == len(g) and all(same(a, b, tol) for a, b in zip(r, g))), None)
        if hit is None:
            unmatched_got.append(g)
        else:
            unmatched_ref.pop(hit)
    order = len(ref_n) == len(got_n) and all(
        all(same(a, b, tol) for a, b in zip(r, g)) for r, g in zip(ref_n, got_n))
    return unmatched_ref, unmatched_got, order


def main():
    name_filter = next((a for a in sys.argv[1:] if not a.startswith("--")), "")
    uri, auth, database = env()
    driver = GraphDatabase.driver(uri, auth=auth)
    local = None
    results, failed = [], 0
    for cy in sorted((ROOT / "queries" / "cypher").glob("*.cypher")):
        name = cy.stem
        if name_filter not in name:
            continue
        rq = (ROOT / "queries" / f"{name}.rq").read_text(encoding="utf-8")
        reasoning = any(l.strip("# ").lower() == "reasoning: true" for l in rq.splitlines() if l.startswith("#"))
        if reasoning:
            columns, ref = md_reference(name)
            source, tol = "Stardog, reasoning on (docs/query-results.md)", 0.005
            t_ref = None
        else:
            if local is None:
                from run_queries import Local
                t = time.time()
                local = Local()
                print(f"loaded the RDF files into pyoxigraph in {time.time() - t:.0f} s")
            t = time.time()
            columns, rows = local.call(rq, False)
            t_ref = time.time() - t
            ref = [[r.get(c, {}).get("value") for c in columns] for r in rows]
            source, tol = "SPARQL on the generated RDF (pyoxigraph)", 1e-9
        t = time.time()
        recs, _, keys = driver.execute_query(cy.read_text(encoding="utf-8"), database_=database)
        t_cy = time.time() - t
        got = [[r[k] for k in keys] for r in recs]
        miss, extra, order = compare(ref, got, tol)
        ok = not miss and not extra and len(columns) == len(keys)
        failed += not ok
        results.append(dict(query=name, reference=source, rows_reference=len(ref), rows_cypher=len(got),
                            columns_sparql=columns, columns_cypher=list(keys), match=ok, same_order=order,
                            seconds_sparql_local=round(t_ref, 2) if t_ref is not None else None,
                            seconds_cypher=round(t_cy, 2),
                            only_in_reference=[list(r) for r in miss[:10]], only_in_cypher=[list(r) for r in extra[:10]]))
        flag = "OK  " if ok else "DIFF"
        print(f"{flag} {name}: {len(ref)} vs {len(got)} rows{'' if order else ', order differs'} "
              f"(Cypher {t_cy:.2f} s)")
        for r in miss[:5]:
            print(f"     only in reference: {r}")
        for r in extra[:5]:
            print(f"     only in Cypher:    {r}")
    driver.close()
    out = ROOT / "data" / "validation" / "cypher-parity.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"{len(results) - failed} of {len(results)} queries match; wrote {out.relative_to(ROOT)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
