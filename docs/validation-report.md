# SHACL validation report

*Generated 2026-12-05 by `scripts/validate.py` against Stardog database `glp` with [shapes/diabetes-market-shapes.ttl](../shapes/diabetes-market-shapes.ttl). Full report: `data/validation/report-2026-12-05.ttl`.*

**0 violations, 17 warnings, 130 info.**

| Severity | Count | Rule | Examples (focus node → value) |
|---|---:|---|---|
| Warning | 13 | H5: No NUCC specialty (prescriber not found in the NPI Registry). | `data/hcp/6a6126bedd5c71ad`; `data/hcp/38e456acca1f250e`; `data/hcp/ed467767e9a276c4` |
| Warning | 3 | C13: Zero total drug cost. | `data/rx/2024/eb93146da0790f67/glipizide` → `0.0`; `data/rx/2024/547572ece2c22116/metformin-hcl` → `0.0`; `data/rx/2024/65feccd696f1a9fd/glimepiride` → `0.0` |
| Warning | 1 | P5: Product has more than one manufacturer (application holder) on record. | `data/product/byetta` |
| Info | 130 | H7: Primary specialty is 'Student in an Organized Health Care Education/Training Program'; use the CMS prescriber type for analysis. | `data/hcp/f6fba7f1b22c979f` → `vocab/specialty/390200000X`; `data/hcp/5fa9f1fd8d833dc8` → `vocab/specialty/390200000X`; `data/hcp/66bfacc6af5cf8ef` → `vocab/specialty/390200000X` |
