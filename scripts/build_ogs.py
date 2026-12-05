"""Compile the OWL ontology and the SHACL shapes into a Neo4j Ontology Graph Specification (OGS) model.

  semantic/ogs/diabetes-market.ogs.json   the property graph model (OGS 1.1.0): nodes, relationships, properties,
                                          constraints, descriptions and en/ja/zh aliases, plus data source tables
                                          and mappings for the Neo4j import (data/neo4j/, written by step 2)
  semantic/ogs/loss-report.json           one verdict per OWL axiom and per SHACL constraint: what survives
  semantic/ogs/loss-report.md             the same, for reading

Like build_osi.py, nothing about meaning is written here. The ontology supplies the classes, the datatype and
object properties (from rdfs:domain/rdfs:range), types (xsd -> Neo4j), descriptions (skos:definition), aliases
(rdfs:label and skos:altLabel in every language), implied labels (rdfs:subClassOf) and optional labels (the OWL
defined classes). The shapes supply the rules. CONFIG below only adds what OWL does not say: the key of each
node, the SKOS annotation properties each kind of concept carries, and how the RDF Data Cube becomes a graph.

Verdicts (following the spec's interoperability page, docs/modules/format/pages/interoperability.adoc):
  enforced    Neo4j enforces it (KEY, UNIQUE, EXISTS, PROPERTY_TYPE constraints, identifier labels)
  descriptive in the model, but not enforced (relationship ends and counts, pattern, one_of, implied labels)
  mechanism   met another way (an inverse property becomes the direction of one relationship type)
  carried     no native field: kept as custom data under extensions.custom.glp, which no tool reads
  excluded    deliberately not in the model (privacy, or no carrier at all)

Gate: the JSON Schema (vendored, semantic/schema/ogs-1.1.0-*.schema.json) and the official library's core,
labelled, consistentSchema and mappable validators (scripts/ogs/ogs_validate.mjs; `cd scripts/ogs && npm install`).

Usage: .venv/bin/python scripts/build_ogs.py
"""
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import jsonschema
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SH, SKOS, XSD
from shacl_message import english  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "semantic" / "ogs"
SCHEMA = next((ROOT / "semantic" / "schema").glob("ogs-1.1.0-*.schema.json"))
VALIDATOR = ROOT / "scripts" / "ogs" / "ogs_validate.mjs"
DM = Namespace("https://dgg32.github.io/glp/ontology#")
DMTC = Namespace("https://dgg32.github.io/glp/vocab/therapeutic-class/")
QB = Namespace("http://purl.org/linked-data/cube#")
SDMXA = Namespace("http://purl.org/linked-data/sdmx/2009/attribute#")
DCT = Namespace("http://purl.org/dc/terms/")
PROV = Namespace("http://www.w3.org/ns/prov#")
OGS_SCHEMA_URL = "https://neo4j.com/docs/ontology-graph-spec/1.1.0/schema.json"
LANGS = ("en", "ja", "zh")
TABLE_DIR = "data/neo4j"

XSD_TO_NEO4J = {
    XSD.string: "STRING", XSD.integer: "INTEGER", XSD.nonNegativeInteger: "INTEGER", XSD.decimal: "FLOAT",
    XSD.boolean: "BOOLEAN", XSD.date: "DATE",
    XSD.gYear: "INTEGER",        # lossy: a year number, no calendar type
    XSD.gYearMonth: "DATE",      # lossy: the first day of the month
}
LOSSY_XSD = {XSD.gYear: "xsd:gYear stored as an INTEGER year", XSD.gYearMonth: "xsd:gYearMonth stored as the DATE of the 1st",
             XSD.nonNegativeInteger: "xsd:nonNegativeInteger stored as INTEGER (sign not typed)",
             XSD.decimal: "xsd:decimal stored as FLOAT (binary, not exact decimal)"}


def P(pid, term=None, type="STRING", desc=None, lang=None, key=False, unique=False, note=None):
    """A property that OWL does not declare for the class: a key, an IRI, a SKOS label or code."""
    return dict(id=pid, term=term, type=type, desc=desc, lang=lang, key=key, unique=unique, note=note)


def skos_labels(definition=False, notation=False, hidden=False):
    """The SKOS annotations of a concept, one property per language (OGS values carry no language tag)."""
    props = [P("prefLabel", SKOS.prefLabel, lang="en", desc="Preferred name in English (skos:prefLabel@en).")]
    props += [P(f"prefLabel_{l}", SKOS.prefLabel, lang=l, desc=f"Preferred name in {name} (skos:prefLabel@{l}).")
              for l, name in (("ja", "Japanese"), ("zh", "Chinese"))]
    props += [P(f"altLabels_{l}", SKOS.altLabel, type="LIST<STRING>", lang=l,
                desc=f"Synonyms in {name} (skos:altLabel@{l}), for term normalization.")
              for l, name in (("en", "English"), ("ja", "Japanese"), ("zh", "Chinese"))]
    if hidden:
        props.append(P("hiddenLabels", SKOS.hiddenLabel, type="LIST<STRING>",
                       desc="Spellings found in the source data (skos:hiddenLabel, all languages), e.g. CMS and NDB names."))
    if definition:
        props.append(P("definition", SKOS.definition, lang="en", desc="Definition in English (skos:definition@en)."))
    if notation:
        props.append(P("notation", SKOS.notation, desc="Code of the concept in its classification (skos:notation)."))
    props.append(P("inScheme", SKOS.inScheme, desc="IRI of the SKOS concept scheme the concept belongs to (skos:inScheme)."))
    return props


ID = lambda desc: P("id", None, desc=desc, key=True)
IRI = P("iri", None, unique=True, desc="The IRI of the resource in the RDF graph (the master copy).")
EXACT = lambda pid, desc: P(pid, SKOS.exactMatch, desc=desc)

# Node classes: the 14 asserted classes of the ontology, plus qb:Observation (the Data Cube cells).
# concept=True: the vocabulary types its members skos:Concept, so the node implies the label Concept.
CONFIG = {
    DM.HealthcareProfessional: dict(props=[P("pseudonymousId", DM.pseudonymousId, key=True), IRI]),
    DM.Prescription: dict(props=[ID("CMS data year, prescriber and product, e.g. 2024/<pseudonym>/jardiance.")]),
    DM.MedicinalProduct: dict(props=[
        ID("US: brand slug (jardiance); Japan: the 9-digit receipt code."), IRI,
        P("name", RDFS.label, lang="en", desc="English product name (rdfs:label@en): the CMS brand name. Japanese products have none."),
        P("name_ja", RDFS.label, lang="ja", desc="Japanese product name (rdfs:label@ja) as in the NHI price list, full-width (Japan only)."),
        P("hiddenLabels", SKOS.hiddenLabel, type="LIST<STRING>",
          desc="Other spellings for term normalization (skos:hiddenLabel), e.g. the half-width NDB name."),
        P("receiptCode", DM.receiptCode)]),
    DM.Substance: dict(concept=True, props=[
        ID("Substance slug, e.g. empagliflozin."), IRI, *skos_labels(hidden=True),
        P("atcCodes", SKOS.exactMatch, type="LIST<STRING>", desc="WHO ATC codes (skos:exactMatch to ATC); insulins have one per formulation."),
        EXACT("rxcui", "RxNorm concept id (skos:exactMatch to RxNorm)."),
        EXACT("meshId", "MeSH id (skos:exactMatch to MeSH).")]),
    DM.TherapeuticClass: dict(concept=True, props=[ID("Class key, e.g. SGLT2Inhibitor."), IRI,
                                                   *skos_labels(definition=True, notation=True)]),
    DM.Specialty: dict(concept=True, props=[ID("NUCC taxonomy code, e.g. 207RE0101X, or a grouping slug."), IRI,
                                            *skos_labels(definition=True)]),
    DM.Indication: dict(concept=True, props=[ID("Indication key, e.g. T2DM."), IRI, *skos_labels(),
                                             EXACT("meshId", "MeSH descriptor id (skos:exactMatch to MeSH).")]),
    DM.Organization: dict(props=[
        ID("US: the LEI of the GLEIF ultimate parent; Japan: a slug of the marketing authorization holder."), IRI,
        P("name", RDFS.label, lang="en", desc="Company name in English."),
        P("name_ja", RDFS.label, lang="ja", desc="Company name in Japanese."),
        P("name_zh", RDFS.label, lang="zh", desc="Company name in Chinese."),
        P("lei", DCT.identifier, desc="Legal Entity Identifier of the corporate group (GLEIF), US companies only."),
        P("altNames", SKOS.altLabel, type="LIST<STRING>", desc="Other names, e.g. the Drugs@FDA application holders of the group.")]),
    DM.QuantitySlice: dict(props=[
        ID("Product, care setting and breakdown, e.g. 622224301/outpatient-external/prefecture."),
        P("breakdown", QB.sliceStructure,
          desc="The dimension the slice is broken down by (qb:sliceStructure): prefecture, month or sex-age."),
        P("masked", SDMXA.confStatus, type="BOOLEAN",
          desc="True when NDB masked the national total (sdmx-attribute:confStatus sdmx-code:confStatus-C).")]),
    QB.Observation: dict(props=[
        ID("Slice id and cell, e.g. 622224301/outpatient-external/prefecture/13."),
        P("masked", SDMXA.confStatus, type="BOOLEAN",
          desc="True when NDB masked the cell (sdmx-attribute:confStatus sdmx-code:confStatus-C); quantity is then absent.")],
        datatype_props=[DM.month, DM.quantity]),
    DM.Prefecture: dict(concept=True, props=[ID("JIS X 0401 code, 01-47."), IRI, *skos_labels(notation=True),
                                             EXACT("isoCode", "ISO 3166-2 code, e.g. JP-13."),
                                             EXACT("wikidataId", "Wikidata item, e.g. Q1490.")]),
    DM.SexAgeGroup: dict(concept=True, props=[ID("Sex and band, e.g. M65; F and M are the top concepts."), IRI, *skos_labels()]),
    DM.CareSetting: dict(concept=True, props=[ID("Care setting key, e.g. outpatient-external."), IRI,
                                              *skos_labels(definition=True)]),
    DM.JapaneseDrugClass: dict(concept=True, props=[ID("Three-digit category code, e.g. 396."), IRI, *skos_labels(notation=True)]),
    DM.NhiPriceListing: dict(props=[ID("Receipt code and fiscal year, e.g. 610443002/price/2024.")]),
}
# Datatype properties whose values are IRIs or codes of other resources in RDF but plain strings here.
BREAKDOWN_VALUES = {"https://dgg32.github.io/glp/data/ndb/key/prefecture": "prefecture",
                    "https://dgg32.github.io/glp/data/ndb/key/month": "month",
                    "https://dgg32.github.io/glp/data/ndb/key/sex-age": "sex-age"}
# Object properties whose domain the ontology leaves open (qb dimensions): the node that carries them here.
OPEN_DOMAIN = {DM.prefecture: QB.Observation, DM.sexAgeGroup: QB.Observation}
# SKOS relationships between concepts. Not in the OWL ontology: they come from the vocabularies.
SKOS_RELS = [
    (SKOS.broader, c, c, "has broader", "The broader concept in the same scheme (skos:broader).")
    for c in (DM.TherapeuticClass, DM.Specialty, DM.JapaneseDrugClass, DM.CareSetting, DM.SexAgeGroup)
] + [
    (p, DM.JapaneseDrugClass, DM.TherapeuticClass, label,
     f"Crosswalk from the Japanese category to the ATC-based class tree ({label}), computed from product counts.")
    for p, label in ((SKOS.exactMatch, "exact match"), (SKOS.narrowMatch, "narrow match"),
                     (SKOS.broadMatch, "broad match"), (SKOS.relatedMatch, "related match"))
]
PRIVACY_EXCLUDED = {DM.npi: "Privacy by design: real NPIs are never loaded (SHACL dms:PrescriberShape sh:maxCount 0)."}


# --------------------------------------------------------------------------------------------- helpers

def local(iri):
    return re.split(r"[#/]", str(iri))[-1]


def snake_upper(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).upper()


def lit(g, s, p, lang="en"):
    vals = [o for o in g.objects(s, p) if isinstance(o, Literal) and (o.language or "en") == lang]
    return str(vals[0]) if vals else None


def labels_all(g, s):
    """Aliases: every rdfs:label and skos:altLabel, all languages, deduplicated, in en/ja/zh order."""
    out = []
    for lang in LANGS:
        for p in (RDFS.label, SKOS.altLabel):
            for o in sorted(g.objects(s, p), key=str):
                if isinstance(o, Literal) and (o.language or "en") == lang and str(o) not in out:
                    out.append(str(o))
    return out


def describe(g, s):
    d = lit(g, s, SKOS.definition) or lit(g, s, RDFS.comment) or lit(g, s, RDFS.label)
    return d[:1024] if d else None


def qname(g, iri):
    try:
        return g.namespace_manager.normalizeUri(iri)
    except Exception:
        return str(iri)


# --------------------------------------------------------------------------------------------- compile

def compile_model(onto, shapes):
    report = []          # (source, item, verdict, where, note)
    R = lambda *a: report.append(dict(zip(("source", "item", "verdict", "where", "note"), a)))
    q = lambda iri: qname(onto, iri)

    node_id = {cls: local(cls) for cls in CONFIG}            # node id = identifier label = class local name
    nodes, rels = {}, {}

    # ---- defined classes -> optional labels; materialization pattern carried as Cypher
    defined = {}
    for cls in onto.subjects(OWL.equivalentClass, None):
        eq = onto.value(cls, OWL.equivalentClass)
        members = list(Collection(onto, onto.value(eq, OWL.intersectionOf)))
        defined[cls] = (members[0], members[1:])

    # ---- nodes from classes
    for cls, cfg in CONFIG.items():
        nid = node_id[cls]
        implied, alignment = [], []
        for sup in onto.objects(cls, RDFS.subClassOf):
            if local(sup) != nid:
                implied.append(local(sup))
                R("OWL", f"{q(cls)} rdfs:subClassOf {q(sup)}", "descriptive", f"nodes.{nid}.labels.implied",
                  f"Flattened into the implied label {local(sup)}; the namespace is lost and nothing infers over it.")
            else:
                R("OWL", f"{q(cls)} rdfs:subClassOf {q(sup)}", "carried", f"nodes.{nid}.extensions.custom.glp.subClassOf",
                  f"Same local name as the identifier label, so a label adds nothing: the alignment to {q(sup)} "
                  f"is custom data only (and the two classes collapse into one label).")
            alignment.append(str(sup))
        if cfg.get("concept") and "Concept" not in implied:
            implied.append("Concept")
        optional = [local(d) for d, (base, _) in defined.items() if base == cls]
        node = dict(label=nid, labels={}, properties={})
        if implied:
            node["labels"]["implied"] = implied
        if optional:
            node["labels"]["optional"] = optional
        if not node["labels"]:
            del node["labels"]
        desc = describe(onto, cls)
        if desc:
            node["description"] = desc
        aliases = [a for a in labels_all(onto, cls) if a != nid]
        if aliases:
            node["aliases"] = aliases
        node["reference"] = str(cls)
        custom = dict(iri=str(cls))
        if alignment:
            custom["subClassOf"] = alignment
        see = [str(o) for o in onto.objects(cls, RDFS.seeAlso)]
        if see:
            custom["seeAlso"] = see
            R("OWL", f"{q(cls)} rdfs:seeAlso", "carried", f"nodes.{nid}.extensions.custom.glp.seeAlso",
              "reference holds one URI and carries the class's own IRI.")
        comment = lit(onto, cls, RDFS.comment)
        if comment and comment != desc:
            custom["comment"] = comment
        node["extensions"] = {"custom": {"glp": custom}}
        nodes[nid] = node
        if cls != QB.Observation:
            R("OWL", f"{q(cls)} a owl:Class", "enforced", f"nodes.{nid}.label",
              "The identifier label; Neo4j enforces the constraints declared for it.")
            n_labels = len([o for o in onto.objects(cls, RDFS.label)])
            R("OWL", f"{q(cls)} rdfs:label (en/ja/zh) + skos:altLabel", "descriptive", f"nodes.{nid}.aliases",
              f"{n_labels} labels become plain-string aliases: the language tag is lost.")
            if lit(onto, cls, SKOS.definition):
                R("OWL", f"{q(cls)} skos:definition", "descriptive", f"nodes.{nid}.description", "")

        # configured properties
        for p in cfg["props"]:
            prop = dict(name=p["id"], type=p["type"])
            if p["desc"]:
                prop["description"] = p["desc"]
            if p["term"] in (DM.pseudonymousId, DM.receiptCode):
                prop.update(prop_from_owl(onto, p["term"]))
                prop["name"] = p["id"]
            if p["key"]:
                prop["key"] = True
            if p["unique"]:
                prop["unique"] = True
            pc = {}
            if p["term"] is not None:
                pc["rdf"] = str(p["term"])
            if p["lang"]:
                pc["lang"] = p["lang"]
            if pc:
                prop["extensions"] = {"custom": {"glp": pc}}
            if p["term"] is not None and p["term"] not in (DM.pseudonymousId, DM.receiptCode):
                prop["reference"] = str(p["term"])
            node["properties"][p["id"]] = prop

    # ---- datatype properties: from rdfs:domain (or CONFIG for the open-domain Data Cube properties)
    for dp in sorted(onto.subjects(RDF.type, OWL.DatatypeProperty), key=str):
        if not str(dp).startswith(str(DM)):
            continue
        domains = list(onto.objects(dp, RDFS.domain)) or [c for c, cfg in CONFIG.items() if dp in cfg.get("datatype_props", [])]
        if dp in PRIVACY_EXCLUDED:
            R("OWL", f"{q(dp)} a owl:DatatypeProperty", "excluded", "-", PRIVACY_EXCLUDED[dp])
            continue
        if not domains:
            R("OWL", f"{q(dp)} a owl:DatatypeProperty", "excluded", "-", "No domain and no node configured.")
            continue
        for d in domains:
            nid = node_id[d]
            pid = local(dp)
            if pid in nodes[nid]["properties"]:
                continue  # already configured (key)
            nodes[nid]["properties"][pid] = dict(name=pid, **prop_from_owl(onto, dp))
            where = f"nodes.{nid}.properties.{pid}"
            via = "rdfs:domain" if onto.value(dp, RDFS.domain) else "CONFIG (the ontology leaves the domain open)"
            R("OWL", f"{q(dp)} rdfs:domain {q(d)}", "descriptive", where, f"A property of the node, placed by {via}.")
            rng = onto.value(dp, RDFS.range)
            if rng in LOSSY_XSD:
                R("OWL", f"{q(dp)} rdfs:range {q(rng)}", "lossy", where + ".type", LOSSY_XSD[rng] + ".")
            elif rng is not None:
                R("OWL", f"{q(dp)} rdfs:range {q(rng)}", "descriptive", where + ".type",
                  f"Type {XSD_TO_NEO4J[rng]}. Enforced only where a SHACL sh:datatype asks for it (PROPERTY_TYPE).")
            if (dp, RDF.type, OWL.FunctionalProperty) in onto:
                R("OWL", f"{q(dp)} a owl:FunctionalProperty", "mechanism", where,
                  "A node property holds one value unless typed as a LIST.")

    # ---- object properties -> relationships
    sub_of = {s: o for s, o in onto.subject_objects(RDFS.subPropertyOf)}
    for op in sorted(onto.subjects(RDF.type, OWL.ObjectProperty), key=str):
        if not str(op).startswith(str(DM)):
            continue
        inv = onto.value(op, OWL.inverseOf)
        if inv is not None:
            R("OWL", f"{q(op)} owl:inverseOf {q(inv)}", "mechanism", f"relationship {snake_upper(local(inv))}",
              f"No relationship of its own: {q(op)} is {snake_upper(local(inv))} read backwards. "
              "Relationships are traversable in both directions.")
            continue
        src = op if onto.value(op, RDFS.domain) or onto.value(op, RDFS.range) else sub_of.get(op)
        domain = onto.value(src, RDFS.domain) or OPEN_DOMAIN.get(op)
        rng = onto.value(src, RDFS.range)
        rid = add_rel(rels, nodes, node_id, op, domain, rng, onto)
        R("OWL", f"{q(op)} a owl:ObjectProperty", "enforced", f"relationships.{rid}.type", "The relationship type.")
        how = "rdfs:domain/rdfs:range" if src == op else f"inherited from {q(src)}"
        if op in OPEN_DOMAIN:
            how = "rdfs:range; domain from CONFIG (a qb dimension has none)"
        R("OWL", f"{q(op)} domain/range", "descriptive", f"relationships.{rid}.from/to",
          f"The two ends ({how}); not enforced.")
        if (op, RDF.type, OWL.FunctionalProperty) in onto:
            rels[rid]["from"]["max_count"] = 1
            R("OWL", f"{q(op)} a owl:FunctionalProperty", "descriptive", f"relationships.{rid}.from.max_count",
              "At most one per start node: a count on the end, not enforced.")
        if op in sub_of:
            sup = sub_of[op]
            rels[rid]["extensions"]["custom"]["glp"]["subPropertyOf"] = str(sup)
            target = "carried"
            R("OWL", f"{q(op)} rdfs:subPropertyOf {q(sup)}", target, f"relationships.{rid}.extensions.custom.glp",
              "Property hierarchies are excluded by the spec; the loader must also write the super-relationship "
              "if queries should find it.")
        for chain in onto.objects(op, OWL.propertyChainAxiom):
            steps = " / ".join(q(x) for x in Collection(onto, chain))
            rels[rid]["extensions"]["custom"]["glp"].setdefault("propertyChainAxiom", []).append(steps)
            R("OWL", f"{q(op)} owl:propertyChainAxiom ({steps})", "carried", f"relationships.{rid}.extensions.custom.glp",
              "No inference: every query has to spell the chain out, e.g. -[:IN_THERAPEUTIC_CLASS]->()-[:BROADER*0..]->.")
    # qb:observation (slice -> cell): declared in the ontology as an external qb term
    rid = add_rel(rels, nodes, node_id, QB.observation, DM.QuantitySlice, QB.Observation, onto)
    R("OWL", "qb:observation", "enforced", f"relationships.{rid}.type",
      "Domain qb:Slice narrowed to dm:QuantitySlice, the only slice class.")
    # SKOS relationships from the vocabularies
    for p, d, r, label, desc in SKOS_RELS:
        rid = add_rel(rels, nodes, node_id, p, d, r, onto, label=label, desc=desc)
        R("SKOS", f"{q(p)} between {q(d)} and {q(r)}", "enforced", f"relationships.{rid}.type", "")
    R("OWL", "dm:inTherapeuticClass owl:propertyChainAxiom ... skos:broaderTransitive (transitivity)", "carried",
      "relationships IN_THERAPEUTIC_CLASS/BROADER", "skos:broaderTransitive is not materialized; Cypher -[:BROADER*]-> replaces it.")

    # ---- defined classes: optional labels + a Cypher pattern that materializes them
    for d, (base, restrictions) in defined.items():
        pattern = cypher_for(onto, base, restrictions)
        nid = node_id[base]
        nodes[nid]["extensions"]["custom"]["glp"].setdefault("definedClasses", {})[local(d)] = dict(
            iri=str(d), definition=lit(onto, d, SKOS.definition), labels=labels_all(onto, d), materialize=pattern)
        R("OWL", f"{q(d)} owl:equivalentClass (intersectionOf ...)", "carried",
          f"nodes.{nid}.labels.optional + extensions.custom.glp.definedClasses",
          "An optional label; nothing infers membership. The restriction is compiled to a Cypher pattern that a "
          "loader can run (SET n:" + local(d) + ").")

    # ---- disjointness
    for ax in onto.subjects(RDF.type, OWL.AllDisjointClasses):
        members = [local(m) for m in Collection(onto, onto.value(ax, OWL.members))]
        R("OWL", f"owl:AllDisjointClasses ({len(members)} classes)", "carried", "extensions.custom.glp.disjointLabels",
          "A node can carry any two identifier labels; nothing rejects it.")
        disjoint = members

    # ---- the ontology header
    ont = onto.value(None, RDF.type, OWL.Ontology)
    version = str(onto.value(ont, OWL.versionInfo))
    R("OWL", "owl:versionInfo / owl:versionIRI", "descriptive", "version", "The model's version is the ontology version.")
    R("OWL", "skos:changeNote (version history)", "carried", "extensions.custom.glp.changeNotes", "")
    model = {
        "schema": OGS_SCHEMA_URL,
        "version": version,
        "id": "diabetes-market",
        "name": lit(onto, ont, DCT.title),
        "description": lit(onto, ont, DCT.description),
        "nodes": nodes,
        "relationships": rels,
        "extensions": {"custom": {"glp": {
            "ontology": str(ont), "versionIRI": str(onto.value(ont, OWL.versionIRI)),
            "titles": {l: lit(onto, ont, DCT.title, l) for l in LANGS},
            "disjointLabels": disjoint,
            "changeNotes": sorted(str(o) for o in onto.objects(ont, SKOS.changeNote)),
            "generatedBy": "scripts/build_ogs.py",
        }}},
    }
    return model, report


def prop_from_owl(onto, dp):
    rng = onto.value(dp, RDFS.range)
    out = dict(type=XSD_TO_NEO4J.get(rng, "STRING"))
    desc = describe(onto, dp)
    if desc:
        out["description"] = desc
    aliases = labels_all(onto, dp)
    if aliases:
        out["aliases"] = aliases
    out["reference"] = str(dp)
    custom = {"rdf": str(dp)}
    if rng is not None:
        custom["xsd"] = str(rng)
    out["extensions"] = {"custom": {"glp": custom}}
    return out


def add_rel(rels, nodes, node_id, prop, domain, rng, onto, label=None, desc=None):
    rtype = snake_upper(local(prop))
    f, t = node_id[domain], node_id[rng]
    rid = rtype.lower().replace("_", "-")
    if prop == SKOS.broader:                 # one relationship entry per concept scheme
        rid += "-" + f.lower()
    assert rid not in rels, rid
    rel = dict(type=rtype, **{"from": dict(node=f, label=f), "to": dict(node=t, label=t)})
    d = desc or describe(onto, prop)
    if d:
        rel["description"] = d
    aliases = labels_all(onto, prop) or ([label] if label else [])
    if aliases:
        rel["aliases"] = aliases
    rel["reference"] = str(prop)
    rel["extensions"] = {"custom": {"glp": {"rdf": str(prop)}}}
    rels[rid] = rel
    return rid


def cypher_for(onto, base, restrictions):
    """Compile an owl:someValuesFrom chain ending in owl:hasValue into a Cypher pattern.
    owl:inverseOf flips the direction; the property chain of dm:inTherapeuticClass appends -[:BROADER*0..]->."""
    inverse = {s: o for s, o in onto.subject_objects(OWL.inverseOf)}
    chain_roll = {s for s in onto.subjects(OWL.propertyChainAxiom, None)
                  if SKOS.broaderTransitive in list(Collection(onto, onto.value(s, OWL.propertyChainAxiom)))}
    var = "n"
    out = f"MATCH (n:{local(base)}) WHERE EXISTS {{ (n)"
    r = restrictions[0]
    while r is not None:
        p = onto.value(r, OWL.onProperty)
        hv = onto.value(r, OWL.hasValue)
        nxt = onto.value(r, OWL.someValuesFrom)
        rng = onto.value(inverse.get(p, p), RDFS.domain if p in inverse else RDFS.range)
        if p in inverse:
            out += f"<-[:{snake_upper(local(inverse[p]))}]-"
        else:
            out += f"-[:{snake_upper(local(p))}]->"
        if hv is not None:
            if p in chain_roll:
                out += f"(:{local(rng)})-[:BROADER*0..]->"
            out += f"(:{local(rng)} {{id: '{local(hv)}'}})"
            break
        out += f"(:{local(rng)})"
        r = nxt
    return out + f" }} SET n:{{label}}"


# --------------------------------------------------------------------------------------------- SHACL

def apply_shapes(model, shapes, report, onto):
    R = lambda *a: report.append(dict(zip(("source", "item", "verdict", "where", "note", "unit"), a)))
    nodes, rels = model["nodes"], model["relationships"]
    q = lambda iri: qname(shapes, iri)
    prop_index = defaultdict(dict)  # node -> rdf term -> [property ids] (with lang)
    for nid, n in nodes.items():
        for pid, p in n["properties"].items():
            glp = p.get("extensions", {}).get("custom", {}).get("glp", {})
            if "rdf" in glp:
                prop_index[nid].setdefault(URIRef(glp["rdf"]), []).append((pid, glp.get("lang")))
    concept_nodes = [nid for nid, n in nodes.items() if "Concept" in n.get("labels", {}).get("implied", [])]

    def targets(shape):
        out, conditional = [], None
        for c in shapes.objects(shape, SH.targetClass):
            if c == SKOS.Concept:
                out += concept_nodes
            elif local(c) in nodes:
                out.append(local(c))
        for p in shapes.objects(shape, SH.targetSubjectsOf):
            conditional = f"only nodes that have {q(p)}"
            out += [nid for nid in nodes if p in prop_index[nid]]
        for p in shapes.objects(shape, SH.targetObjectsOf):
            if p == QB.observation:
                out.append("Observation")          # every cell is the object of qb:observation
            else:
                conditional = f"only objects of {q(p)}"
        return out, conditional

    def rel_for(nid, path):
        inverse = False
        if isinstance(path, BNode):
            path, inverse = shapes.value(path, SH.inversePath), True
        rtype = snake_upper(local(path))
        for rid, r in rels.items():
            end = "to" if inverse else "from"
            if r["type"] == rtype and r[end]["node"] == nid:
                return rid, end, ("to" if end == "from" else "from")
        return None, None, None

    def carry(target, entry):
        target.setdefault("extensions", {}).setdefault("custom", {}).setdefault("glp", {}).setdefault("shacl", []).append(entry)

    for shape in sorted(shapes.subjects(RDF.type, SH.NodeShape), key=str):
        sname = q(shape)
        tnodes, conditional = targets(shape)
        if not tnodes:
            why = ("dm:npi is not in the model (privacy)" if (shape, SH.targetSubjectsOf, DM.npi) in shapes
                   else "the provenance graph is not loaded into Neo4j")
            for k, ps in enumerate(shapes.objects(shape, SH.property)):
                R("SHACL", f"{sname} {q(shapes.value(ps, SH.path))}", "excluded", "-",
                  f"No node in the model is a target: {why}.", f"{sname} property {k}")
            for k, sp in enumerate(shapes.objects(shape, SH.sparql)):
                R("SHACL", f"{sname} sh:sparql: {english(shapes, sp, SH.message)}", "excluded", "-",
                  f"No node in the model is a target: {why}.", f"{sname} sparql {k}")
            continue
        node_msg = str(english(shapes, shape, SH.message) or "")
        # node-level boolean composition and SPARQL
        for comp in (SH.xone, SH["or"], SH["and"], SH["not"]):
            if shapes.value(shape, comp) is not None:
                for nid in tnodes:
                    carry(nodes[nid], dict(shape=str(shape), constraint=f"sh:{local(comp)}", message=node_msg))
                R("SHACL", f"{sname} sh:{local(comp)}", "excluded", "custom data (text only)",
                  "No boolean composition in the spec (constraint types are only EXISTS, UNIQUE, KEY, PROPERTY_TYPE).",
                  f"{sname} node-level")
        for k, sp in enumerate(sorted(shapes.objects(shape, SH.sparql), key=lambda b: str(english(shapes, b, SH.message)))):
            msg = str(english(shapes, sp, SH.message))
            for nid in tnodes:
                carry(nodes[nid], dict(shape=str(shape), constraint="sh:sparql", message=msg,
                                       select=" ".join(str(shapes.value(sp, SH.select)).split())))
            R("SHACL", f"{sname} sh:sparql: {msg}", "excluded", "custom data (text only)",
              "No SPARQL machinery; the query rides as text.", f"{sname} sparql {k}")
        # property shapes
        for k, ps in enumerate(sorted(shapes.objects(shape, SH.property),
                                      key=lambda b: (str(shapes.value(b, SH.path)), str(english(shapes, b, SH.message))))):
            path = shapes.value(ps, SH.path)
            msg = str(english(shapes, ps, SH.message) or "")
            sev = shapes.value(ps, SH.severity)
            fwd = path if not isinstance(path, BNode) else shapes.value(path, SH.inversePath)
            label = q(fwd) if not isinstance(path, BNode) else f"^{q(fwd)}"
            comps = [(p, o) for p, o in shapes.predicate_objects(ps)
                     if p not in (SH.path, SH.message, SH.severity, SH.name, SH.description)]
            for nid in tnodes:
                is_rel = fwd in {URIRef(r["extensions"]["custom"]["glp"]["rdf"]) for r in rels.values()}
                for p, o in comps:
                    item = f"{sname} {label} sh:{local(p)}" + (f" {shapes.value(o, SH.languageIn) and 'languageIn'}" if p == SH.qualifiedValueShape else "")
                    entry = dict(shape=str(shape), path=label, constraint=f"sh:{local(p)}", value=lit_value(shapes, o), message=msg)
                    if sev is not None:
                        entry["severity"] = local(sev)
                    v, where, note = None, None, ""
                    soft = sev in (SH.Warning, SH.Info)
                    if soft and p not in (SH.qualifiedValueShape,):
                        target = None
                        if is_rel:
                            rid, _, _ = rel_for(nid, path)
                            target = rels.get(rid)
                        else:
                            props = prop_index[nid].get(fwd, [])
                            target = nodes[nid]["properties"][props[0][0]] if props else None
                        if target is not None:
                            carry(target, entry)
                        v, where, note = "carried", "custom data", \
                            f"sh:{local(sev)} rule: a Neo4j constraint would reject data that SHACL only reports."
                    elif fwd == DM.npi:
                        v, where, note = "excluded", "-", "dm:npi is not in the model at all (privacy), which meets sh:maxCount 0."
                    elif is_rel:
                        rid, end, _ = rel_for(nid, path)
                        if rid is None:
                            v, where, note = "excluded", "-", f"No relationship from {nid}."
                        elif p in (SH.minCount, SH.maxCount):
                            if conditional:
                                carry(rels[rid], entry)
                                v, where, note = "carried", f"relationships.{rid}", f"Conditional target ({conditional}): a count on the end would apply to every {nid}."
                            else:
                                ck = "min_count" if p == SH.minCount else "max_count"
                                rels[rid][end][ck] = int(o) if ck == "min_count" else min(int(o), rels[rid][end].get(ck, int(o)))
                                v, where, note = "descriptive", f"relationships.{rid}.{end}.{ck}", "Relationship counts are not enforced yet."
                        elif p == SH["class"]:
                            other = "to" if end == "from" else "from"
                            ok = rels[rid][other]["node"] == local(o)
                            v, where, note = ("descriptive", f"relationships.{rid}.{other}.node",
                                              "The other end's node; not enforced." if ok else "MISMATCH with the ontology's range")
                        else:
                            carry(rels[rid], entry)
                            v, where, note = "carried", f"relationships.{rid}", "No native field."
                    else:
                        props = prop_index[nid].get(fwd, [])
                        if p == SH.qualifiedValueShape or p in (SH.qualifiedMinCount, SH.qualifiedMaxCount):
                            v, where, note = qualified_lang(shapes, ps, p, props, nodes[nid], nid, conditional)
                        elif not props:
                            v, where, note = "excluded", "-", f"{nid} has no property for {q(fwd)}."
                        else:
                            v, where, note = datatype_comp(p, o, props, nodes[nid], nid, conditional, entry, carry)
                    if v is None:
                        continue
                    R("SHACL", item + (f" @{nid}" if len(tnodes) > 1 else ""), v, where, note, f"{sname} property {k} ({label})")


def lit_value(g, o):
    if isinstance(o, BNode):
        if g.value(o, RDF.first) is not None:
            return [str(x) for x in Collection(g, o)]
        return {local(p): str(v) for p, v in g.predicate_objects(o)}
    return str(o)


def qualified_lang(shapes, ps, p, props, node, nid, conditional):
    """sh:qualifiedValueShape [sh:languageIn ("ja")] + qualifiedMin/MaxCount on skos:prefLabel: with one property per
    language, 'at least one Japanese label' becomes EXISTS on prefLabel_ja and 'at most one' is single-valuedness."""
    if p == SH.qualifiedValueShape:
        return None, None, None            # reported with its counts
    qvs = shapes.value(ps, SH.qualifiedValueShape)
    langs = [str(x) for x in Collection(shapes, shapes.value(qvs, SH.languageIn))]
    target = [pid for pid, lang in props if lang in langs and not pid.startswith("altLabels")]
    if not target:
        return "excluded", "-", f"No property for {langs} labels on {nid}."
    pid = target[0]
    if p == SH.qualifiedMinCount and int(shapes.value(ps, SH.qualifiedMinCount)) >= 1:
        if conditional:
            return "carried", f"nodes.{nid}.properties.{pid}", "Conditional target."
        node["properties"][pid]["must_exist"] = True
        return "enforced", f"nodes.{nid}.properties.{pid}.must_exist", \
            f"One property per language turns 'needs a {langs[0]} label' into an EXISTS constraint."
    if p == SH.qualifiedMaxCount:
        return "mechanism", f"nodes.{nid}.properties.{pid}", "A STRING property holds one value: at most one label in that language."
    return None, None, None


def datatype_comp(p, o, props, node, nid, conditional, entry, carry):
    pids = [pid for pid, lang in props]
    pid = pids[0]
    prop = node["properties"][pid]
    where = f"nodes.{nid}.properties.{pid}"
    langs = {lang for _, lang in props if lang}
    if p == SH.minCount and len(langs) > 1:
        carry(prop, entry)
        return "lossy", where, (f"'At least one {qname_any(entry)} in any language' spans {len(langs)} properties "
                                f"({', '.join(pids)}): EXISTS covers one property only, so the rule is not enforced.")
    if p == SH.minCount:
        if conditional:
            carry(prop, entry)
            return "carried", where, f"Conditional target ({conditional}): EXISTS would apply to every {nid}."
        if int(o) >= 1:
            prop["must_exist"] = True
            return "enforced", where + ".must_exist", "EXISTS constraint."
        return "mechanism", where, "sh:minCount 0 states nothing."
    if p == SH.maxCount:
        if int(o) == 1:
            return "mechanism", where, "A property holds one value unless typed as a LIST."
        carry(prop, entry)
        return "carried", where, "A maximum above 1 has no field."
    if p == SH.datatype:
        cname = f"{nid.lower()}-{pid.lower()}-type"
        node.setdefault("constraints", {})[cname] = dict(type="PROPERTY_TYPE", properties=[pid], name=cname)
        if URIRef(o) in (XSD.gYear, XSD.gYearMonth):
            return "lossy", f"nodes.{nid}.constraints.{cname}", \
                LOSSY_XSD[URIRef(o)] + f"; PROPERTY_TYPE checks {prop['type']}, not a calendar year."
        return "enforced", f"nodes.{nid}.constraints.{cname}", f"PROPERTY_TYPE {prop['type']}."
    if p == SH.pattern:
        prop["pattern"] = str(o)
        return "descriptive", where + ".pattern", "Recorded, not enforced."
    if p == SH["in"]:
        return None, None, None  # handled by the caller's graph access below
    if p == SH.uniqueLang:
        return "mechanism", where, "One property per language: at most one value per language by construction."
    if p in (SH.minInclusive, SH.minExclusive, SH.maxInclusive, SH.maxExclusive, SH.lessThanOrEquals, SH.lessThan,
             SH.hasValue, SH["not"], SH.minLength, SH.maxLength):
        carry(prop, entry)
        return "carried", where, "No native field (value ranges and property comparisons ride in custom data)."
    carry(prop, entry)
    return "carried", where, "No native field."


def qname_any(entry):
    return entry.get("path", "value")


def apply_sh_in(model, shapes, report):
    """sh:in on qb:sliceStructure -> one_of on QuantitySlice.breakdown (IRIs become their local values)."""
    for ps in shapes.subjects(SH["in"], None):
        path = shapes.value(ps, SH.path)
        vals = [BREAKDOWN_VALUES.get(str(x), str(x)) for x in Collection(shapes, shapes.value(ps, SH["in"]))]
        for nid, n in model["nodes"].items():
            for pid, p in n["properties"].items():
                if p.get("extensions", {}).get("custom", {}).get("glp", {}).get("rdf") == str(path):
                    p["one_of"] = vals
                    unit = next(r["unit"] for r in report if r.get("unit", "").endswith(f"({qname(shapes, path)})"))
                    report.append(dict(source="SHACL", item=f"{qname(shapes, path)} sh:in", verdict="descriptive",
                                       where=f"nodes.{nid}.properties.{pid}.one_of",
                                       note="IRIs of the slice keys become strings; recorded, not enforced.", unit=unit))


# --------------------------------------------------------------------------------------------- mappings

def add_mappings(model):
    """One import table per node and per relationship (written by step 2), mapped column = property id."""
    tables, mappings = {}, []
    for nid, n in model["nodes"].items():
        tid = f"node-{nid.lower()}"
        cols = [dict(name=pid, type="STRING", suggested=p["type"], supported=[p["type"]],
                     nullable=not (p.get("key") or p.get("must_exist")))
                for pid, p in n["properties"].items()]
        keys = [pid for pid, p in n["properties"].items() if p.get("key")]
        tables[tid] = dict(source=f"{TABLE_DIR}/nodes/{nid}.csv", columns=cols, primary_keys=keys)
        mappings.append(dict(type="NODE", id=f"map-{tid}", node=nid, table=tid, mode="MERGE", key=keys,
                             properties={pid: dict(column=pid) for pid in n["properties"]}))
    for rid, r in model["relationships"].items():
        tid = f"rel-{rid}"
        fk = next(pid for pid, p in model["nodes"][r["from"]["node"]]["properties"].items() if p.get("key"))
        tk = next(pid for pid, p in model["nodes"][r["to"]["node"]]["properties"].items() if p.get("key"))
        tables[tid] = dict(source=f"{TABLE_DIR}/relationships/{rid}.csv",
                           columns=[dict(name="from_" + fk, type="STRING", suggested="STRING", supported=["STRING"], nullable=False),
                                    dict(name="to_" + tk, type="STRING", suggested="STRING", supported=["STRING"], nullable=False)])
        mappings.append(dict(type="RELATIONSHIP", id=f"map-{tid}", relationship=rid, table=tid, mode="MERGE",
                             depends_on=f"map-node-{r['to']['node'].lower()}",
                             from_node=dict(label=r["from"]["label"], properties={fk: dict(column="from_" + fk)}),
                             to_node=dict(label=r["to"]["label"], properties={tk: dict(column="to_" + tk)})))
    model["extensions"]["data_source_tables"] = tables
    model["extensions"]["data_source_mappings"] = {"neo4j-import": mappings}


# --------------------------------------------------------------------------------------------- checks + report

def validate(path):
    schema = json.loads(SCHEMA.read_text())
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(json.loads(path.read_text())))
    for e in errors[:20]:
        print(f"  JSON Schema: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
    if not (VALIDATOR.parent / "node_modules").exists():
        sys.exit(f"Run `cd {VALIDATOR.parent} && npm install` first.")
    res = subprocess.run(["node", str(VALIDATOR), "--json", "--set", "core,labelled,consistentSchema,mappable", str(path)],
                         capture_output=True, text=True, cwd=VALIDATOR.parent)
    try:
        lib = json.loads(res.stdout)
    except json.JSONDecodeError:
        sys.exit(f"validator failed: {res.stderr[:2000]}")
    for r in lib:
        print(f"  library [{r['set']}]: {len(r['issues'])} issue(s)")
        for i in r["issues"][:15]:
            print(f"    {i['code']} {i['path']} {i['message'][:160]}")
    return len(errors), sum(len(r["issues"]) for r in lib), lib


def write_report(report, model, schema_errors, lib):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "loss-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    order = ["enforced", "mechanism", "descriptive", "lossy", "carried", "excluded"]
    lines = ["# What the Ontology Graph Spec keeps of the ontology", "",
             f"Generated by `scripts/build_ogs.py` from ontology {model['version']} and the SHACL shapes into "
             f"`semantic/ogs/diabetes-market.ogs.json` (OGS 1.1.0). Do not edit.", "",
             f"Model: {len(model['nodes'])} nodes, {len(model['relationships'])} relationships, "
             f"{sum(len(n['properties']) for n in model['nodes'].values())} node properties, "
             f"{sum(len(n.get('constraints', {})) + sum(1 for p in n['properties'].values() if p.get('key') or p.get('unique') or p.get('must_exist')) for n in model['nodes'].values())} constraints. "
             f"JSON Schema errors: {schema_errors}. Library issues: "
             + ", ".join(f"{r['set']} {len(r['issues'])}" for r in lib) + ".", "",
             "Verdicts: **enforced** by Neo4j; **mechanism**: met another way; **descriptive**: in the model, not "
             "enforced; **lossy**: kept with less meaning; **carried**: custom data only, no tool reads it; "
             "**excluded**: not in the model.", ""]
    units = defaultdict(set)
    for r in report:
        if r.get("unit"):
            units[r["unit"]].add(r["verdict"])
    def unit_status(vs):
        if vs <= {"enforced", "mechanism"}:
            return "fully enforced"
        if vs & {"enforced", "mechanism"}:
            return "partly enforced"
        if "descriptive" in vs or "lossy" in vs:
            return "described, not enforced"
        return "lost (custom data or nothing)"
    us = Counter(unit_status(v) for v in units.values())
    lines += [f"## SHACL rules, one per property shape, SPARQL constraint or node-level constraint: {len(units)}", "",
              "The same units as the n10s test (scripts/ogs/test_n10s.py). A rule counts once even when it "
              "applies to several node types.", "",
              "| Status | Rules |", "|---|---|"] + \
             [f"| {k} | {us[k]} |" for k in ("fully enforced", "partly enforced", "described, not enforced",
                                             "lost (custom data or nothing)")] + [""]
    for source in ("OWL", "SKOS", "SHACL"):
        rows = [r for r in report if r["source"] == source]
        if not rows:
            continue
        c = Counter(r["verdict"] for r in rows)
        lines += [f"## {source}: {len(rows)} items", "",
                  " · ".join(f"{v} {c[v]}" for v in order if c[v]), "",
                  "| Item | Verdict | Where | Note |", "|---|---|---|---|"]
        for r in sorted(rows, key=lambda r: (order.index(r["verdict"]), r["item"])):
            cell = lambda s: str(s).replace("|", "\\|")
            lines.append(f"| {cell(r['item'])} | {r['verdict']} | `{cell(r['where'])}` | {cell(r['note'])} |")
        lines.append("")
    (OUT / "loss-report.md").write_text("\n".join(lines))


def main():
    onto = Graph().parse(ROOT / "ontology" / "diabetes-market.ttl")
    shapes = Graph().parse(ROOT / "shapes" / "diabetes-market-shapes.ttl")
    for g in (onto, shapes):
        g.bind("dm", DM); g.bind("qb", QB); g.bind("skos", SKOS); g.bind("dms", "https://dgg32.github.io/glp/shapes#")
    model, report = compile_model(onto, shapes)
    apply_shapes(model, shapes, report, onto)
    apply_sh_in(model, shapes, report)
    for nid, n in model["nodes"].items():       # fill the label into the materialization patterns
        for name, d in n["extensions"]["custom"]["glp"].get("definedClasses", {}).items():
            d["materialize"] = d["materialize"].replace("{label}", name)
    add_mappings(model)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "diabetes-market.ogs.json"
    out.write_text(json.dumps(model, ensure_ascii=False, indent=1) + "\n")
    print(f"wrote {out.relative_to(ROOT)}: {len(model['nodes'])} nodes, {len(model['relationships'])} relationships")
    schema_errors, lib_issues, lib = validate(out)
    write_report(report, model, schema_errors, lib)
    c = Counter((r["source"], r["verdict"]) for r in report)
    for source in ("OWL", "SKOS", "SHACL"):
        print(f"  {source}: " + ", ".join(f"{v} {n}" for (s, v), n in sorted(c.items()) if s == source))
    print("wrote semantic/ogs/loss-report.md, loss-report.json")
    if schema_errors or lib_issues:
        sys.exit(f"FAILED: {schema_errors} JSON Schema error(s), {lib_issues} library issue(s)")


if __name__ == "__main__":
    main()
