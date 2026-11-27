"""Load the diabetes market graph into Neo4j, driven entirely by the Ontology Graph Spec model.

Reads semantic/ogs/diabetes-market.ogs.json (build_ogs.py) and the tables it maps in data/neo4j/ (export_neo4j.py):
  1. constraints: KEY, UNIQUE and EXISTS from the property shorthands, PROPERTY_TYPE from the model's constraints
  2. nodes: one MERGE per mapping, with the identifier label and the implied labels (Concept, Person, Slice, ...)
  3. relationships: one MERGE per mapping; every row must find both ends
  4. the OWL defined classes: the Cypher patterns build_ogs.py compiled from the owl:equivalentClass restrictions
     (custom.glp.definedClasses) set the optional labels SGLT2Prescriber, GLP1Prescriber, SGLT2Product, GLP1Product
  5. checks: every label, relationship type and constraint against the model and the table row counts

The data is local only (pseudonymized, but re-identifiable). Credentials: NEO4J_URI, NEO4J_USERNAME,
NEO4J_PASSWORD, NEO4J_DATABASE in .env. Refuses a non-empty database unless --reset, which deletes everything in it
and drops its constraints first.

Usage: .venv/bin/python scripts/load_neo4j.py [--reset]
"""
import csv
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "semantic" / "ogs" / "diabetes-market.ogs.json"
BATCH = 5000
CYPHER_TYPE = {"STRING": "STRING", "INTEGER": "INTEGER", "FLOAT": "FLOAT", "BOOLEAN": "BOOLEAN", "DATE": "DATE",
               "LIST<STRING>": "LIST<STRING NOT NULL>"}


def env():
    vals = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    get = lambda k, d=None: os.environ.get(k) or vals.get(k) or d
    return get("NEO4J_URI", "bolt://localhost:7687"), (get("NEO4J_USERNAME", "neo4j"), get("NEO4J_PASSWORD")), \
        get("NEO4J_DATABASE", "neo4j")


def convert(value, typ):
    if value == "":
        return None
    if typ == "INTEGER":
        return int(float(value))
    if typ == "FLOAT":
        return float(value)
    if typ == "BOOLEAN":
        return {"true": True, "false": False}[value.lower()]
    if typ == "DATE":
        return dt.date.fromisoformat(value[:10])
    if typ == "LIST<STRING>":
        return value.split("|")
    return value


def rows_of(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def batched(rows):
    for i in range(0, len(rows), BATCH):
        yield rows[i:i + BATCH]


def constraints(model):
    """(name, cypher) for every constraint the model declares, shorthand included."""
    out = []
    for nid, n in model["nodes"].items():
        label = n["label"]
        for pid, p in n["properties"].items():
            prop = p.get("name", pid)
            base = f"{nid.lower()}-{pid.lower()}"
            if p.get("key"):
                out.append((f"{base}-key", f"FOR (n:{label}) REQUIRE n.{prop} IS NODE KEY"))
            if p.get("unique"):
                out.append((f"{base}-unique", f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE"))
            if p.get("must_exist"):
                out.append((f"{base}-exists", f"FOR (n:{label}) REQUIRE n.{prop} IS NOT NULL"))
        for cid, c in n.get("constraints", {}).items():
            assert c["type"] == "PROPERTY_TYPE", c
            (pid,) = c["properties"]
            p = n["properties"][pid]
            out.append((c.get("name", cid), f"FOR (n:{label}) REQUIRE n.{p.get('name', pid)} IS :: {CYPHER_TYPE[p['type']]}"))
    return out


def main():
    model = json.loads(MODEL.read_text())
    tables = model["extensions"]["data_source_tables"]
    mappings = model["extensions"]["data_source_mappings"]["neo4j-import"]
    uri, auth, database = env()
    if not auth[1]:
        sys.exit("NEO4J_PASSWORD missing (.env)")
    driver = GraphDatabase.driver(uri, auth=auth)
    run = lambda q, **kw: driver.execute_query(q, kw, database_=database)
    t0 = time.time()
    version = run("CALL dbms.components() YIELD versions RETURN versions[0] AS v").records[0]["v"]
    n_nodes = run("MATCH (n) RETURN count(n) AS n").records[0]["n"]
    print(f"Neo4j {version} at {uri}, database {database}: {n_nodes} nodes; model {model['id']} {model['version']}")
    if n_nodes or run("SHOW CONSTRAINTS YIELD name RETURN count(*) AS n").records[0]["n"]:
        if "--reset" not in sys.argv:
            sys.exit("Database not empty. Rerun with --reset to delete everything in it first.")
        with driver.session(database=database) as s:
            s.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS").consume()
        for r in run("SHOW CONSTRAINTS YIELD name RETURN name").records:
            run(f"DROP CONSTRAINT `{r['name']}`")
        print("  reset: deleted all nodes and constraints")

    # 1. constraints
    cons = constraints(model)
    for name, body in cons:
        run(f"CREATE CONSTRAINT `{name}` IF NOT EXISTS {body}")
    print(f"  {len(cons)} constraints")

    # 2. nodes
    expected_nodes = {}
    for m in (m for m in mappings if m["type"] == "NODE"):
        node = model["nodes"][m["node"]]
        label, key = node["label"], m["key"][0]
        implied = "".join(f":{l}" for l in node.get("labels", {}).get("implied", []))
        types = {pid: p["type"] for pid, p in node["properties"].items()}
        rows = []
        for r in rows_of(tables[m["table"]]["source"]):
            props = {pid: convert(r[col["column"]], types[pid]) for pid, col in m["properties"].items()}
            rows.append({"key": props[key], "props": {k: v for k, v in props.items() if v is not None}})
        verb = "MERGE" if m.get("mode", "MERGE") == "MERGE" else "CREATE"
        q = f"UNWIND $rows AS r {verb} (n:{label} {{{key}: r.key}}) SET n += r.props" + (f" SET n{implied}" if implied else "")
        for b in batched(rows):
            run(q, rows=b)
        expected_nodes[label] = expected_nodes.get(label, 0) + len(rows)
        print(f"  {len(rows):>7} :{label}{implied}")

    # 3. relationships
    expected_rels = {}
    for m in (m for m in mappings if m["type"] == "RELATIONSHIP"):
        rel = model["relationships"][m["relationship"]]
        f, t = m["from_node"], m["to_node"]
        (fk, fc), = f["properties"].items()
        (tk, tc), = t["properties"].items()
        rows = [{"f": r[fc["column"]], "t": r[tc["column"]]} for r in rows_of(tables[m["table"]]["source"])]
        q = (f"UNWIND $rows AS r MATCH (a:{f['label']} {{{fk}: r.f}}) MATCH (b:{t['label']} {{{tk}: r.t}}) "
             f"MERGE (a)-[x:{rel['type']}]->(b) RETURN count(x) AS n")
        matched = sum(run(q, rows=b).records[0]["n"] for b in batched(rows))
        if matched != len(rows):
            sys.exit(f"FAILED: {m['relationship']}: {len(rows) - matched} of {len(rows)} rows found no end node")
        key = (rel["type"], f["label"], t["label"])
        expected_rels[key] = expected_rels.get(key, 0) + len(rows)
        print(f"  {len(rows):>7} ({f['label']})-[:{rel['type']}]->({t['label']})")

    # 4. OWL defined classes
    defined = {}
    for nid, n in model["nodes"].items():
        for name, d in n.get("extensions", {}).get("custom", {}).get("glp", {}).get("definedClasses", {}).items():
            run(d["materialize"])
            defined[name] = run(f"MATCH (n:{name}) RETURN count(n) AS n").records[0]["n"]
            print(f"  {defined[name]:>7} :{name} (owl:equivalentClass, compiled to Cypher)")

    # 5. checks
    errors = []
    for label, n in expected_nodes.items():
        got = run(f"MATCH (n:{label}) RETURN count(n) AS n").records[0]["n"]
        if got != n:
            errors.append(f":{label} {got} nodes, expected {n}")
    for (rtype, fl, tl), n in expected_rels.items():
        got = run(f"MATCH (:{fl})-[r:{rtype}]->(:{tl}) RETURN count(r) AS n").records[0]["n"]
        if got != n:
            errors.append(f":{rtype} {fl}->{tl} {got}, expected {n}")
    names = {r["name"] for r in run("SHOW CONSTRAINTS YIELD name RETURN name").records}
    missing = {n for n, _ in cons} - names
    if missing:
        errors.append(f"constraints missing: {sorted(missing)}")
    labels = {r["label"] for r in run("CALL db.labels() YIELD label RETURN label").records}
    declared = {n["label"] for n in model["nodes"].values()}
    declared |= {l for n in model["nodes"].values() for k in ("implied", "optional") for l in n.get("labels", {}).get(k, [])}
    if labels - declared:
        errors.append(f"labels not in the model: {sorted(labels - declared)}")
    total = run("MATCH (n) RETURN count(n) AS n").records[0]["n"]
    rels_total = run("MATCH ()-[r]->() RETURN count(r) AS n").records[0]["n"]
    driver.close()
    print(f"  {total} nodes, {rels_total} relationships, {len(names)} constraints in {time.time() - t0:.0f} s")
    if errors:
        sys.exit("FAILED:\n  " + "\n  ".join(errors))
    print("OK: every label, relationship type and constraint matches the model and the tables")


if __name__ == "__main__":
    main()
