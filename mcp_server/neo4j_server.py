"""MCP server that gives an agent the Neo4j Ontology Graph Spec model of the diabetes market graph.

Runs next to the official Neo4j MCP server (which runs the Cypher: get-schema, read-cypher) and adds what that
server cannot see, read from semantic/ogs/diabetes-market.ogs.json and nothing else:

  describe_model  the model rendered as text: node labels (identifier, implied, optional), descriptions, aliases,
                  properties with types and rules, relationships with their ends and counts, and the extensions
                  build_ogs.py wrote (the OWL defined classes as Cypher, the SHACL rules the spec cannot express)
  resolve_term    a user's word, in any language or spelling, -> the nodes it names, searched in the label
                  properties the model declares (prefLabel, prefLabel_ja/_zh, altLabels_*, hiddenLabels, name*)

By default no hand-written caveats and no example queries: every sentence comes from the model, which
build_ogs.py compiled from the OWL ontology and the SHACL shapes. That way an evaluation measures what the
Ontology Graph Spec carries, not prose added for the agent.

GLP_NEO4J_GUIDE=1 adds the semantic layer the Stardog and Snowflake servers give their agents, so the three can
be compared fairly: the same caveats (word for word), the Stardog conventions translated to Cypher, and the
parity-checked Cypher twins of the business queries (queries/cypher/) as example queries, in the role of
Snowflake's verified queries and Stardog's example SPARQL.

Read-only: resolve_term runs one fixed, parameterized query in a READ transaction. Credentials: NEO4J_* in .env.
Run: .venv/bin/python mcp_server/neo4j_server.py   (stdio transport)
"""
import json
import os
import unicodedata
from functools import lru_cache
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from neo4j import GraphDatabase, READ_ACCESS

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "semantic" / "ogs" / "diabetes-market.ogs.json"
NAME_PROPS = ("prefLabel", "prefLabel_ja", "prefLabel_zh", "name", "name_ja", "name_zh", "cmsGenericName")
LIST_PROPS = ("altLabels_en", "altLabels_ja", "altLabels_zh", "hiddenLabels", "altNames")
GUIDE = os.environ.get("GLP_NEO4J_GUIDE") == "1"

# The semantic layer (GLP_NEO4J_GUIDE=1): the scope and caveats of the Stardog and Snowflake servers, word for word.
GUIDE_SCOPE = """\
The graph holds two countries, sharing one substance and drug class vocabulary (ATC-based tree, names in English,
Japanese and Chinese):
- US: Medicare Part D prescribing in Connecticut, data year 2024: 3,896 prescribers (pseudonymized),
  22,034 prescriber x product claim aggregates, 51 brand-level products, NUCC specialties, manufacturers.
- Japan: NDB Open Data, FY2024 (April 2024 - March 2025), all of Japan: 519 strength-level products (9 first listed in
  FY2025, so without FY2024 quantities) with NHI prices per fiscal year, dispensed quantities by prefecture, month or sex-age band, in three care settings.
  No prescribers or specialties exist for Japan.

Caveats to mention when relevant: Medicare Part D only (mostly people 65+); counts are claims
(fills and refills), not patients; CMS omits prescriber/drug rows with fewer than 11 claims;
costs are gross, before rebates; the data cannot say why a drug was prescribed.
Japan: quantities are tablets, pens or kits, not patients or prescriptions, and cannot be added across
products; compare in yen (quantity x nhiPrice, FY2024 prices). Cells below 1,000 (oral) or
400 (injection) are masked, so prefecture and age figures are lower bounds; national totals are mostly
unmasked. The prefecture is where the claim was issued. Country comparisons: use shares, not amounts.
Privacy: prescribers are pseudonyms. Report aggregates; never try to identify an individual."""

# The Stardog server's conventions (mcp_server/server.py), translated from SPARQL to this graph's Cypher.
GUIDE_CONVENTIONS = """\
- Prescription aggregate: (rx:Prescription)-[:PRESCRIBED_BY]->(doc), (rx)-[:FOR_PRODUCT]->(prod); measures
  rx.totalClaims, rx.totalDrugCost (USD), rx.total30DayFills. Cost per 30-day fill is the fairer cost comparison:
  a 90-day fill is one claim but three 30-day fills.
- Drug class roll-up: (sub)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls). The labels
  SGLT2Product, GLP1Product, SGLT2Prescriber, GLP1Prescriber are this roll-up, stored at load time.
- Specialty: (doc)-[:HAS_SPECIALTY]->(sp) lists every NPI Registry specialty of a prescriber (NUCC concept);
  HAS_PRIMARY_SPECIALTY is the one flagged primary. Use HAS_SPECIALTY to find prescribers of a specialty and
  HAS_PRIMARY_SPECIALTY for shares or tables by specialty, so that no prescriber counts twice. The tree is
  grouping > classification > specialization; roll up with -[:BROADER*0..]->. cmsPrescriberType is CMS's own
  free-text specialty.
- Labels: prefLabel / prefLabel_ja / prefLabel_zh on concepts, name / name_ja on products and companies.
- Combination products link to every substance they contain; avoid double counting cost across classes.
- 13 prescribers have no NPI Registry record, hence no specialty. 130 have the primary specialty
  'Student in an Organized Health Care Education/Training Program'.
- Japan (NDB): (slice:QuantitySlice)-[:ABOUT_PRODUCT]->(prod), (slice)-[:CARE_SETTING]->(setting),
  slice.breakdown ('prefecture', 'month' or 'sex-age'), slice.totalQuantity, (slice)-[:OBSERVATION]->(obs) with
  obs.quantity and (obs)-[:PREFECTURE]->(pref) or obs.month or (obs)-[:SEX_AGE_GROUP]->(band). Each product x
  setting has one slice per breakdown, so for national totals use the prefecture slices only (else every total
  counts three times).
- Japan: a masked cell or total has masked = true and no value. Value in yen = quantity * prod.nhiPrice (the
  FY2024 price; per year: -[:HAS_NHI_PRICE_LISTING]->(:NhiPriceListing {fiscalYear, listedPrice})). Products:
  yjCode, receiptCode, isGeneric, isOriginator, dispensingUnit, routeOfAdministration,
  -[:IN_JAPANESE_DRUG_CLASS]-> (249 or 396; GLP-1 drugs are mostly 249). Holders: -[:MANUFACTURED_BY]->, then
  -[:PART_OF_CORPORATE_GROUP]-> for the global group shared with the US data.
- Ages: band.minAge; (band)-[:BROADER]->(sex) with sex.id 'M' or 'F'."""


@lru_cache(maxsize=1)
def model():
    return json.loads(MODEL_PATH.read_text(encoding="utf-8"))


def _instructions():
    m = model()
    text = (f"{m['name']} (model {m['id']} {m['version']}, Neo4j Ontology Graph Specification). {m['description']}\n\n"
            "Before writing Cypher, call describe_model once, and resolve_term for every drug, drug class, "
            "specialty, company or place the user mentions, in the language they used. Run Cypher with the "
            "neo4j server's read-cypher tool. Answer in the user's language.")
    return text + ("\n\n" + GUIDE_SCOPE if GUIDE else "")


server = MCPServer("glp-neo4j", instructions=_instructions())


def _driver():
    vals = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    get = lambda k, d=None: os.environ.get(k) or vals.get(k) or d  # noqa: E731
    return GraphDatabase.driver(get("NEO4J_URI", "bolt://localhost:7687"),
                                auth=(get("NEO4J_USERNAME", "neo4j"), get("NEO4J_PASSWORD"))), get("NEO4J_DATABASE", "neo4j")


# ------------------------------------------------------------------ describe_model

def _labels(n):
    labels = n.get("labels", {})
    out = f":{n['label']}" + "".join(f":{l}" for l in labels.get("implied", []))
    if labels.get("optional"):
        out += f" (optional labels: {', '.join(labels['optional'])})"
    return out


def _prop_line(pid, p):
    rules = []
    if p.get("key"):
        rules.append("key")
    if p.get("unique"):
        rules.append("unique")
    if p.get("must_exist"):
        rules.append("required")
    if p.get("pattern"):
        rules.append(f"pattern {p['pattern']}")
    if p.get("one_of"):
        rules.append("one of " + ", ".join(p["one_of"]))
    line = f"  - {p.get('name', pid)}: {p.get('type', 'ANY')}" + (f" [{'; '.join(rules)}]" if rules else "")
    if p.get("description"):
        line += f". {p['description']}"
    if p.get("aliases"):
        line += f" (also: {', '.join(p['aliases'])})"
    return line


def _end(e):
    counts = []
    if "count" in e:
        counts.append(f"exactly {e['count']}")
    if "min_count" in e:
        counts.append(f"at least {e['min_count']}")
    if "max_count" in e:
        counts.append(f"at most {e['max_count']}")
    return f"{e['label']}" + (f" ({', '.join(counts)} per node)" if counts else "")


@lru_cache(maxsize=1)
def _model_text():
    m = model()
    out = [f"# {m['name']}", f"Model {m['id']} version {m['version']} ({m['schema']})", "", m["description"], "",
           "## Nodes"]
    for nid, n in m["nodes"].items():
        out.append(f"\n### {_labels(n)}")
        if n.get("description"):
            out.append(n["description"])
        if n.get("aliases"):
            out.append(f"Also called: {', '.join(n['aliases'])}")
        glp = n.get("extensions", {}).get("custom", {}).get("glp", {})
        if glp.get("comment"):
            out.append(f"Note: {glp['comment']}")
        out.append("Properties:")
        out += [_prop_line(pid, p) for pid, p in n["properties"].items()]
        notes = [f"  - {p.get('name', pid)}: {r['message']}" for pid, p in n["properties"].items()
                 for r in p.get("extensions", {}).get("custom", {}).get("glp", {}).get("shacl", []) if r.get("message")]
        notes += [f"  - {r['message']}" for r in glp.get("shacl", []) if r.get("message")]
        if notes:
            out.append("Data rules not enforced by the database:")
            out += notes
        for name, d in glp.get("definedClasses", {}).items():
            out.append(f"Optional label :{name}: {d.get('definition', '')} Set at load time by: {d['materialize']}")
    out += ["", "## Relationships"]
    for rid, r in m["relationships"].items():
        line = f"- (:{r['from']['label']})-[:{r['type']}]->(:{r['to']['label']}): from {_end(r['from'])}, to {_end(r['to'])}."
        if r.get("description"):
            line += f" {r['description']}"
        glp = r.get("extensions", {}).get("custom", {}).get("glp", {})
        for chain in glp.get("propertyChainAxiom", []):
            line += f" (OWL property chain: {chain}; not inferred, follow it in the query)"
        if glp.get("subPropertyOf"):
            line += f" (sub-property of {glp['subPropertyOf']})"
        for rule in glp.get("shacl", []):
            if rule.get("message"):
                line += f" Rule not enforced: {rule['message']}"
        out.append(line)
    if GUIDE:
        out += ["", "## Scope and caveats", GUIDE_SCOPE, "", "## Conventions", GUIDE_CONVENTIONS, "", "## Example queries"]
        for path in sorted((ROOT / "queries" / "cypher").glob("*.cypher")):
            out += [f"### {path.stem}", "```cypher", path.read_text(encoding="utf-8").strip(), "```"]
    return "\n".join(out)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def describe_model() -> str:
    """Describe the graph from its Ontology Graph Spec model: what every node label, property and relationship
    means, its aliases, types and rules. Call this once before writing Cypher."""
    return _model_text()


# ------------------------------------------------------------------ resolve_term

def _searchable():
    """Node labels and the name properties the model declares for each."""
    out = {}
    for n in model()["nodes"].values():
        names = [p for p in NAME_PROPS if p in n["properties"]]
        lists = [p for p in LIST_PROPS if p in n["properties"]]
        if names or lists:
            key = next(pid for pid, p in n["properties"].items() if p.get("key"))
            out[n["label"]] = (key, names, lists)
    return out


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def resolve_term(text: str, label: str = "any") -> str:
    """Find the nodes a user's word refers to, in any language or spelling (English, Japanese, Chinese names,
    synonyms and source-data spellings). Width- and case-insensitive; falls back to a substring match.

    Args:
        text: the term as the user wrote it, e.g. "Jardiance", "SGLT2阻害薬", "恩格列净", "cardiology", "東京都"
        label: any, or one node label such as TherapeuticClass, Substance, MedicinalProduct, Specialty,
            Organization, Prefecture
    """
    term = unicodedata.normalize("NFKC", text).strip().lower()
    if not term:
        return "Empty term."
    targets = {l: v for l, v in _searchable().items() if label in ("any", l)}
    if not targets:
        return f"Unknown label {label!r}; use any or one of {', '.join(_searchable())}"
    driver, database = _driver()
    rows = []
    try:
        for mode in ("exact", "partial"):
            for lab, (key, names, lists) in targets.items():
                values = [f"[n.{p}, '{p}']" for p in names] + [f"[x IN coalesce(n.{p}, []) | [x, '{p}']]" for p in lists]
                q = (f"MATCH (n:{lab}) UNWIND ([{', '.join(values[:len(names)])}] + "
                     f"{' + '.join(values[len(names):]) or '[]'}) AS pair WITH n, pair WHERE pair[0] IS NOT NULL "
                     f"WITH n, pair, toLower(normalize(pair[0], NFKC)) AS v "
                     f"WHERE {'v = $t' if mode == 'exact' else 'v CONTAINS $t'} "
                     f"RETURN n.{key} AS key, labels(n) AS labels, collect(DISTINCT pair[0] + ' (' + pair[1] + ')') AS matched, "
                     f"[p IN ['prefLabel','name','prefLabel_ja','name_ja','prefLabel_zh','name_zh'] WHERE n[p] IS NOT NULL | n[p]] AS names "
                     f"LIMIT 15")
                recs, _, _ = driver.execute_query(q, t=term, database_=database, routing_="r")
                rows += [(lab, key, r) for r in recs]
            if rows:
                break
    finally:
        driver.close()
    if not rows:
        return f"No node matches {text!r}. Try another spelling, a broader term, or label='any'."
    out = [f"{mode} matches for {text!r}:"]
    for lab, key, r in rows[:20]:
        out.append(f"- (:{lab} {{{key}: {json.dumps(r['key'], ensure_ascii=False)}}})  labels {':'.join(r['labels'])}  "
                   f"names: {' / '.join(dict.fromkeys(r['names']))}")
        out.append(f"    matched: {', '.join(r['matched'])[:200]}")
    return "\n".join(out)


if __name__ == "__main__":
    server.run()
