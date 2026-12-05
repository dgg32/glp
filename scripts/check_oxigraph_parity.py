"""Check that Oxigraph (+ an owlrl closure) answers every query in queries/ exactly as Stardog does.

Step 4 of retiring Stardog (japan_extension.md): the graph has to be queryable without it, reasoning included.

--snapshot  runs every query once more on the live Stardog database (read-only SELECTs over HTTP GET, reasoning
            off, and on as well for the queries marked "# reasoning: true"), with the ontology version Stardog
            holds, and freezes the exact results in tests/stardog-reference.json. After that, Stardog is no longer
            needed for this check. The results are aggregates, like docs/query-results.md: no prescriber appears.

default     loads data/rdf/manifest.csv into an in-memory pyoxigraph store (one named graph per file, as in
            Stardog), adds an OWL 2 RL closure (owlrl) of everything except the NDB observations (the scope of
            check_local.py's reasoning step) as one more graph of inferred triples only, and runs each query:
            reasoning off over the source graphs, reasoning on over the source graphs + the inferred graph
            (Stardog's reasoning=true, which infers at query time). Each result is compared with the snapshot as
            a multiset of rows: IRIs and strings (with language tags) exactly, numbers to 1e-9 relative.
            The two provenance queries describe the build itself (content hashes, build times; data/rdf/provenance.ttl
            is new with every build), so only their columns and row counts are compared.

Known changes of the graph since the snapshot (tests/stardog-reference-changes.json) are applied to the Stardog rows
first, each with its reason; a change that no longer matches its row fails, like any other difference.

Writes data/validation/oxigraph-parity.json; exits 1 if any query differs.
Usage: .venv/bin/python scripts/check_oxigraph_parity.py [--snapshot] [name-filter]
"""
import csv
import json
import sys
import time
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "tests" / "stardog-reference.json"
CHANGES = ROOT / "tests" / "stardog-reference-changes.json"  # known graph changes since the snapshot
OBSERVATIONS = "data/rdf/ndb-2024.ttl"
INFERRED = "urn:glp:inferred"
BUILD_SPECIFIC = {"provenance-of-a-graph", "lineage-of-a-table"}
NUMERIC = ("#integer", "#decimal", "#double", "#float", "#long", "#int")


def queries(name_filter=""):
    for path in sorted((ROOT / "queries").glob("*.rq")):
        if name_filter in path.name:
            text = path.read_text(encoding="utf-8")
            reasoning = any(l[1:].strip().lower() == "reasoning: true" for l in text.splitlines() if l.startswith("#"))
            yield path.stem, text, [False, True] if reasoning else [False]


def key(name, mode):
    return f"{name} reasoning={'on' if mode else 'off'}"


def snapshot(name_filter):
    from load_stardog import Stardog, settings
    sd = Stardog(settings())
    get = lambda q, reasoning=False: json.loads(sd.call("/query?" + urllib.parse.urlencode(  # noqa: E731
        {"query": q, **({"reasoning": "true"} if reasoning else {})}), method="GET",
        accept="application/sparql-results+json"))
    version = get("""SELECT ?v FROM <tag:stardog:api:context:all>
                     WHERE { <https://dgg32.github.io/glp/ontology> <http://www.w3.org/2002/07/owl#versionInfo> ?v }""")
    out = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "database": settings()["STARDOG_DATABASE"],
           "ontology_version": [b["v"]["value"] for b in version["results"]["bindings"]], "results": {}}
    for name, text, modes in queries(name_filter):
        for mode in modes:
            t = time.time()
            r = get(text, mode)
            out["results"][key(name, mode)] = {"vars": r["head"]["vars"], "bindings": r["results"]["bindings"]}
            print(f"{key(name, mode)}: {len(r['results']['bindings'])} rows, {time.time() - t:.1f} s", flush=True)
    REFERENCE.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {REFERENCE.relative_to(ROOT)} (Stardog ontology {out['ontology_version']})")


def store():
    """The source graphs as named graphs, plus the inferred triples of an owlrl closure in INFERRED."""
    import owlrl
    import pyoxigraph as ox
    from rdflib import Graph, Literal
    st, graphs = ox.Store(), []
    with open(ROOT / "data" / "rdf" / "manifest.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    t = time.time()
    for row in rows:
        st.bulk_load(path=str(ROOT / row["file"]), format=ox.RdfFormat.TURTLE, to_graph=ox.NamedNode(row["graph"]))
        graphs.append(ox.NamedNode(row["graph"]))
    print(f"loaded {len(st):,} quads from {len(rows)} files ({time.time() - t:.0f} s)", flush=True)
    t = time.time()
    g = Graph()
    for row in rows:
        if row["file"] != OBSERVATIONS:
            g.parse(ROOT / row["file"])
    before = set(g)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    # owlrl also derives triples about literals (literal subjects), which RDF cannot hold: dropped. Blank nodes of
    # inferred triples are not joined to the source graphs' blank nodes (no query here reaches one).
    new = {t for t in set(g) - before if not isinstance(t[0], Literal) and not isinstance(t[1], Literal)}
    nt = "".join(f"{s.n3()} {p.n3()} {o.n3()} .\n" for s, p, o in new)
    st.load(nt.encode(), format=ox.RdfFormat.N_TRIPLES, to_graph=ox.NamedNode(INFERRED))
    print(f"owlrl closure: {len(new):,} inferred triples ({time.time() - t:.0f} s)", flush=True)
    return st, graphs


def oxigraph_bindings(st, graphs, text, mode):
    import pyoxigraph as ox
    text = text.replace("FROM <tag:stardog:api:context:all>", "")
    result = st.query(text, default_graph=graphs + ([ox.NamedNode(INFERRED)] if mode else []))
    variables = [v.value for v in result.variables]
    rows = []
    for solution in result:
        row = {}
        for v in variables:
            term = solution[v]
            if term is None:
                continue
            if isinstance(term, ox.Literal):
                row[v] = {"type": "literal", "value": term.value, **({"xml:lang": term.language} if term.language
                                                                     else {"datatype": term.datatype.value})}
            else:
                row[v] = {"type": "uri" if isinstance(term, ox.NamedNode) else "bnode", "value": term.value}
        rows.append(row)
    return variables, rows


def cell(b):
    """A comparable form of one binding: numbers as floats, plain and xsd:string literals alike."""
    if b is None:
        return None
    if b.get("type") == "literal" and b.get("datatype", "").endswith(NUMERIC):
        return float(b["value"])
    if b.get("type") == "bnode":
        return ("bnode",)
    return (b["value"], b.get("xml:lang", "").lower())


def same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    return a == b


def compare(variables, ref_rows, got_rows):
    """Rows of ref not matched in got and vice versa (multisets; floats to 1e-9)."""
    ref = [tuple(cell(r.get(v)) for v in variables) for r in ref_rows]
    got = [tuple(cell(r.get(v)) for v in variables) for r in got_rows]
    exact = Counter(ref) & Counter(got)
    ref_left, got_left = list((Counter(ref) - exact).elements()), list((Counter(got) - exact).elements())
    for r in list(ref_left):
        match = next((g for g in got_left if len(g) == len(r) and all(same(x, y) for x, y in zip(r, g))), None)
        if match is not None:
            ref_left.remove(r)
            got_left.remove(match)
    return ref_left, got_left


def main():
    args = sys.argv[1:]
    name_filter = next((a for a in args if not a.startswith("--")), "")
    if "--snapshot" in args:
        return snapshot(name_filter)
    if not REFERENCE.exists():
        sys.exit(f"no {REFERENCE.relative_to(ROOT)}: run with --snapshot first (needs Stardog)")
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    print(f"reference: Stardog database {reference['database']}, {reference['at']}, "
          f"ontology {reference['ontology_version']}")
    changes = json.loads(CHANGES.read_text(encoding="utf-8"))["changes"] if CHANGES.exists() else []
    for c in changes:
        rows = [b for b in reference["results"][c["query"]]["bindings"]
                if all(b.get(k, {}).get("value") == v for k, v in c["where"].items())]
        if len(rows) != 1 or any(rows[0][k]["value"] != v for k, v in c["was"].items()):
            sys.exit(f"known change for {c['query']} does not match the snapshot: {c['where']}")
        for k, v in c["set"].items():
            rows[0][k]["value"] = v
        print(f"known change: {c['query']} {c['where']} {c['was']} -> {c['set']} ({c['since']})")
    st, graphs = store()
    results, failed = [], []
    for name, text, modes in queries(name_filter):
        for mode in modes:
            k = key(name, mode)
            ref = reference["results"].get(k)
            if ref is None:
                failed.append(k)
                print(f"FAIL {k}: not in the snapshot")
                continue
            t = time.time()
            variables, rows = oxigraph_bindings(st, graphs, text, mode)
            seconds = time.time() - t
            if name in BUILD_SPECIFIC:
                ok = variables == ref["vars"] and len(rows) == len(ref["bindings"])
                missing, extra = [], []
                how = "columns and row count (build-specific values)"
            else:
                missing, extra = compare(ref["vars"], ref["bindings"], rows)
                ok = variables == ref["vars"] and not missing and not extra
                how = "rows"
            results.append(dict(query=k, ok=ok, compared=how, rows_stardog=len(ref["bindings"]), rows_oxigraph=len(rows),
                                seconds=round(seconds, 2), only_in_stardog=[list(r) for r in missing[:10]],
                                only_in_oxigraph=[list(r) for r in extra[:10]]))
            print(f"{'ok  ' if ok else 'FAIL'} {k}: {len(rows)} rows (Stardog {len(ref['bindings'])}), "
                  f"{how}, {seconds:.1f} s", flush=True)
            if not ok:
                failed.append(k)
                for r in missing[:3]:
                    print(f"     only in Stardog:  {r}")
                for r in extra[:3]:
                    print(f"     only in Oxigraph: {r}")
                if variables != ref["vars"]:
                    print(f"     columns: Stardog {ref['vars']}, Oxigraph {variables}")
    out = ROOT / "data" / "validation" / "oxigraph-parity.json"
    out.write_text(json.dumps({"reference": {k: reference[k] for k in ("at", "database", "ontology_version")},
                               "results": results}, ensure_ascii=False, indent=1, default=str) + "\n")
    print(f"\n{len(results) - len([r for r in results if not r['ok']])}/{len(results)} match Stardog; "
          f"wrote {out.relative_to(ROOT)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
