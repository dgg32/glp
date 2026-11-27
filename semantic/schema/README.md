# Vendored schemas

Copied unchanged so that the generators validate offline against a pinned version. Ossie files from https://github.com/apache/ossie (Apache License 2.0, `scripts/build_osi.py`); the Ontology Graph Spec file from https://github.com/neo4j/ontology-graph-spec (Apache License 2.0, `scripts/build_ogs.py`).

| File | Source |
|---|---|
| `osi-0.1.1.schema.json` | `core-spec/osi-schema.json` at tag `osi-0.1.1-rc1`, the only version Snowflake's `SYSTEM$CREATE_SEMANTIC_VIEW_FROM_OSSIE_YAML` accepts (2026-10-31) |
| `ossie-ontology-0.2.0.dev0-2fd19c7.schema.json` | `ontology/ontology.json` at commit `2fd19c7` (2026-10-31), the draft Layer 4 ontology schema |
| `ogs-1.1.0-d3b4ec6.schema.json` | Neo4j Ontology Graph Specification 1.1.0: `ontology-graph-spec.schema.json` at commit `d3b4ec6` (2026-11-26) |
