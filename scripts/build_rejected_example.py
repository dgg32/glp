"""One real statement of a language model that the SHACL gate rejects, as RDF for rdf_workbench (Figure 2 of article 5).

Statement: Janumet, first run of Claude Haiku 5.5 on the first set (labels/runs/haiku-1.json). The label writes
"JANUMET ® is indicated", the model quoted it without the sign, so rule Q2 (word for word) rejects it.
The file belongs to labels/workbench/project.toml only. It is in no manifest and never part of the label graph.

Usage: .venv/bin/python scripts/build_rejected_example.py
"""
import json

import build_label_graph as B

RUN, LABEL = "haiku-1", "L07"


def main():
    manifest = {m["label"]: (s, m) for s, m in json.loads((B.LABELS / "manifest.json").read_text()).items()}
    set_id, label = manifest[LABEL]
    s, = [s for s in json.loads((B.LABELS / "runs" / f"{RUN}.json").read_text()) if s["label"] == LABEL]
    g = B.new_graph()
    B.add_statement(g, B.DATA[f"run/{RUN}/{LABEL}-1"], set_id, B.products_of(label, s["product"], B.base_products()),
                    s["conditions"], s["aim"], s["quote"], s["min_age"])
    g.serialize(B.LABELS / "workbench" / "rejected-example.ttl", format="turtle")
    print(f"wrote labels/workbench/rejected-example.ttl: {len(g)} triples")


if __name__ == "__main__":
    main()
