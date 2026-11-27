"""Smoke test of n10s (Neosemantics) on the local Neo4j with the project's real files.

Imports the ontology, the therapeutic-class SKOS scheme and the substance vocabulary, then checks language
tags, query-time inference, RDF export and SHACL. SHACL is probed unit by unit (each node shape's own
constraints, each property shape, each SHACL-SPARQL constraint), because n10s rejects a whole shapes file on
the first construct it does not support. The accepted units are then validated together against the vocab.
Cleans up at the end unless --keep. Password is read from .mcp.json and never printed.

Run with the project venv (needs rdflib): .venv/bin/python scripts/ogs/test_n10s.py
"""
import base64, json, sys, urllib.error, urllib.request
from collections import Counter
from pathlib import Path

import rdflib
from rdflib import BNode
from rdflib.namespace import RDF, SH

GLP = Path(__file__).resolve().parents[2]
env = json.load(open(GLP / ".mcp.json"))["mcpServers"]["neo4j"]["env"]
AUTH = "Basic " + base64.b64encode(f"{env['NEO4J_USERNAME']}:{env['NEO4J_PASSWORD']}".encode()).decode()
PREFIXES = {
    "dm": "https://dgg32.github.io/glp/ontology#",
    "dmtc": "https://dgg32.github.io/glp/vocab/therapeutic-class/",
    "dmsub": "https://dgg32.github.io/glp/vocab/substance/",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "dct": "http://purl.org/dc/terms/",
    "qb": "http://purl.org/linked-data/cube#",
    "prov": "http://www.w3.org/ns/prov#",
}


def run(stmt, params=None):
    req = urllib.request.Request("http://localhost:7474/db/neo4j/tx/commit", method="POST",
        data=json.dumps({"statements": [{"statement": stmt, "parameters": params or {}}]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": AUTH})
    d = json.load(urllib.request.urlopen(req))
    if d["errors"]:
        return None, d["errors"][0]["message"]
    r = d["results"][0]
    return [dict(zip(r["columns"], x["row"])) for x in r["data"]], None


def cy(title, stmt, params=None, show=12):
    rows, err = run(stmt, params)
    print(f"\n## {title}")
    if err:
        print("   ERROR", err[:600])
        return []
    for row in rows[:show]:
        print("  ", json.dumps(row, ensure_ascii=False)[:500])
    if len(rows) > show:
        print(f"   ... {len(rows)} rows")
    return rows


def ttl(path):
    return (GLP / path).read_text(encoding="utf-8")


cy("versions", "RETURN n10s.version() AS n10s, apoc.version() AS apoc")
if cy("empty?", "MATCH (n) RETURN count(n) AS nodes")[0]["nodes"]:
    sys.exit("database not empty; refusing to run")

# 1. Setup: graph config, then our prefixes so names read dm__Substance, not ns2__Substance
cy("constraint", "CREATE CONSTRAINT n10s_unique_uri IF NOT EXISTS FOR (r:Resource) REQUIRE r.uri IS UNIQUE")
cy("graphconfig", "CALL n10s.graphconfig.init({handleVocabUris:'SHORTEN', handleMultival:'ARRAY', keepLangTag:true, "
   "handleRDFTypes:'LABELS_AND_NODES'}) YIELD param RETURN count(*) AS params")
for p, ns in PREFIXES.items():
    run("CALL n10s.nsprefixes.add($p, $ns)", {"p": p, "ns": ns})

# 2. Import
for f in ["ontology/diabetes-market.ttl", "vocab/therapeutic-class.ttl", "vocab/substance.ttl"]:
    cy(f"import {f}", "CALL n10s.rdf.import.inline($t, 'Turtle') YIELD terminationStatus, triplesLoaded, extraInfo "
       "RETURN terminationStatus, triplesLoaded, extraInfo", {"t": ttl(f)})
cy("labels in graph", "MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n ORDER BY n DESC", show=8)

# 3. Language tags
cy("empagliflozin as stored", "MATCH (s:dm__Substance) WHERE s.uri ENDS WITH '/empagliflozin' "
   "RETURN s.skos__prefLabel AS prefLabel")
cy("getLangValue", "MATCH (c:skos__Concept) WHERE c.uri ENDS WITH 'SGLT2Inhibitor' "
   "RETURN [l IN ['en','ja','zh'] | n10s.rdf.getLangValue(l, c.skos__prefLabel)] AS en_ja_zh")
cy("lookup by Japanese label SGLT2阻害薬", "MATCH (c:skos__Concept) WHERE n10s.rdf.getLangValue('ja', c.skos__prefLabel) = 'SGLT2阻害薬' "
   "MATCH (s)-[:dm__inTherapeuticClass]->(c) RETURN n10s.rdf.getLangValue('ja', s.skos__prefLabel) AS ja, "
   "n10s.rdf.getLangValue('zh', s.skos__prefLabel) AS zh ORDER BY ja")

# 4. Query-time inference vs plain Cypher (the OWL property chain inTherapeuticClass/broaderTransitive)
cy("n10s.inference.nodesInCategory under BloodGlucoseLowering",
   "MATCH (cat) WHERE cat.uri = $u CALL n10s.inference.nodesInCategory(cat, "
   "{inCatRel:'dm__inTherapeuticClass', subCatRel:'skos__broader'}) YIELD node RETURN count(node) AS substances",
   {"u": PREFIXES["dmtc"] + "BloodGlucoseLowering"})
cy("plain Cypher -[:skos__broader*0..]->", "MATCH (cat {uri:$u}) MATCH (s)-[:dm__inTherapeuticClass]->()-[:skos__broader*0..]->(cat) "
   "RETURN count(DISTINCT s) AS substances", {"u": PREFIXES["dmtc"] + "BloodGlucoseLowering"})
cy("n10s.inference.nodesLabelled skos__Concept (subclasses via rdfs:subClassOf)",
   "CALL n10s.inference.nodesLabelled('skos__Concept', {catLabel:'Resource', catNameProp:'uri', subCatRel:'rdfs__subClassOf'}) "
   "YIELD node RETURN count(node) AS n")

# 5. Export back to RDF
try:
    req = urllib.request.Request("http://localhost:7474/rdf/neo4j/cypher", method="POST",
        data=json.dumps({"cypher": "MATCH (s)-[r]->(o) WHERE s.uri ENDS WITH 'substance/empagliflozin' RETURN s, r, o",
                         "format": "Turtle"}).encode(),
        headers={"Content-Type": "application/json", "Authorization": AUTH})
    out = urllib.request.urlopen(req).read().decode()
    body = [l for l in out.splitlines() if not l.startswith("@prefix")]
    print("\n## /rdf export of empagliflozin with its relationships\n" + "\n".join(body[:30]))
except urllib.error.HTTPError as e:
    print("\n## /rdf export ERROR", e.code, e.read()[:300])

# 6. SHACL, unit by unit
shapes = rdflib.Graph().parse(GLP / "shapes/diabetes-market-shapes.ttl")


def closure(g, node, out):
    for p, o in g.predicate_objects(node):
        out.add((node, p, o))
        if isinstance(o, BNode):
            closure(g, o, out)


def unit(node_shape, part=None, kind="node"):
    """Node shape header (targets + its own constraints), plus one property shape or SPARQL constraint."""
    out = rdflib.Graph()
    out.namespace_manager = shapes.namespace_manager
    for p, o in shapes.predicate_objects(node_shape):
        if p in (SH.property, SH.sparql):
            continue
        if kind != "node" and p not in (RDF.type, SH.targetClass, SH.targetSubjectsOf, SH.targetObjectsOf, SH.targetNode):
            continue
        out.add((node_shape, p, o))
        if isinstance(o, BNode):
            closure(shapes, o, out)
    if part is not None:
        out.add((node_shape, SH.property if kind == "property" else SH.sparql, part))
        closure(shapes, part, out)
    return out


units = []
for ns_ in shapes.subjects(RDF.type, SH.NodeShape):
    name = ns_.n3(shapes.namespace_manager)
    own = [p for p in shapes.predicates(ns_) if p not in (RDF.type, SH.property, SH.sparql, SH.targetClass,
           SH.targetSubjectsOf, SH.targetObjectsOf, SH.targetNode, SH.name, SH.description, SH.message, SH.severity)
           and not str(p).startswith(("http://www.w3.org/2000/01/rdf-schema#", "http://purl.org/dc/", "http://www.w3.org/2004/02/skos/"))]
    if own:
        units.append((f"{name} (node-level: {', '.join(sorted({p.n3(shapes.namespace_manager) for p in own}))})", unit(ns_)))
    for ps in shapes.objects(ns_, SH.property):
        path = shapes.value(ps, SH.path)
        label = path.n3(shapes.namespace_manager) if not isinstance(path, BNode) else "complex path"
        units.append((f"{name} property {label}", unit(ns_, ps, "property")))
    for sp in shapes.objects(ns_, SH.sparql):
        units.append((f"{name} SPARQL", unit(ns_, sp, "sparql")))

print(f"\n## SHACL units: {len(units)}")
accepted, rejected, ignored, compiled = [], [], [], []
for label, g in units:
    rows, err = run("CALL n10s.validation.shacl.import.inline($t, 'Turtle') YIELD propertyOrRelationshipPath, param, value "
                    "RETURN propertyOrRelationshipPath AS path, param, value", {"t": g.serialize(format="turtle")})
    if err:
        reason = err.split("Caused by:")[-1].strip()[:160]
        rejected.append((label, reason))
    elif not rows:
        ignored.append(label)
    else:
        accepted.append((label, g))
        compiled.append((label, sorted({f"{r['path']}.{r['param']}" for r in rows})))
print(f"   compiled {len(accepted)}, silently ignored {len(ignored)}, rejected {len(rejected)}")
for label, cs in compiled:
    print(f"   COMPILED {label}: {', '.join(cs)[:200]}")
for label in ignored:
    print(f"   IGNORED  {label}")
for label, reason in rejected:
    print(f"   REJECTED {label}: {reason}")
reasons = Counter(r.split(" for ")[0].split(":")[0][:90] for _, r in rejected)
print("   rejection reasons:", dict(reasons))

merged = rdflib.Graph()
for _, g in accepted:
    merged += g
cy("shacl import of all accepted units", "CALL n10s.validation.shacl.import.inline($t, 'Turtle') YIELD target "
   "RETURN count(*) AS constraints", {"t": merged.serialize(format="turtle")})
# Negative test: a substance with two English prefLabels, no Japanese label and no therapeutic class
cy("insert a broken substance", "CALL n10s.rdf.import.inline($t, 'Turtle') YIELD triplesLoaded RETURN triplesLoaded",
   {"t": '@prefix dm: <%s> . @prefix skos: <%s> . <%sbroken> a dm:Substance, skos:Concept ; '
         'skos:prefLabel "broken"@en, "kaputt"@en .' % (PREFIXES["dm"], PREFIXES["skos"], PREFIXES["dmsub"])})
cy("shacl validate on the imported vocab", "CALL n10s.validation.shacl.validate() YIELD focusNode, shapeId, propertyShape, "
   "resultPath, severity, resultMessage RETURN propertyShape, resultPath, count(*) AS n, collect(resultMessage)[0] AS example "
   "ORDER BY n DESC", show=20)

# 7. Cleanup
if "--keep" not in sys.argv:
    cy("cleanup", "MATCH (n) DETACH DELETE n")
    cy("drop constraint", "DROP CONSTRAINT n10s_unique_uri IF EXISTS")
    cy("final", "MATCH (n) RETURN count(n) AS nodes")
