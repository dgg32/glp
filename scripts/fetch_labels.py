"""Freeze the "Indications and usage" text of the manufacturer's FDA label for each branded product (article 5).

resolve_products.py searches openFDA by RxNorm code and takes a majority vote over all labels it finds, which
include repackagers' labels that can be years old. Here each brand has one pinned label, the manufacturer's own
(labels/sources.csv, curated).

Responses are cached in data/raw/openfda-label-pinned/, so reruns are offline (a folder of its own:
the provenance test hashes data/raw/openfda-label/). The texts are fixed by
labels/manifest.json (version, effective date, SHA-256): if a fetched text differs from the manifest, the script
stops, because the reference annotations and the measured results belong to one exact text.

Output: data/clean/fda_label_texts.json (generated), labels/manifest.json (only created, or replaced with --update)

Usage: .venv/bin/python scripts/fetch_labels.py [--update]
"""
import argparse
import csv
import hashlib
import json
import re
import urllib.parse

from build_skos import RAW, ROOT, cached_json

API = "https://api.fda.gov/drug/label.json"
SOURCES = ROOT / "labels" / "sources.csv"
MANIFEST = ROOT / "labels" / "manifest.json"
OUT = ROOT / "data" / "clean" / "fda_label_texts.json"


def read_sources():
    """set_id -> sorted brand names (one label can cover several products)."""
    labels = {}
    with open(SOURCES, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            labels.setdefault(row["set_id"], []).append(row["brnd_name"])
    return {s: sorted(b) for s, b in sorted(labels.items(), key=lambda x: sorted(x[1]))}


def clean(section):
    return re.sub(r"\s+", " ", " ".join(section)).strip()


def label_text(set_id):
    url = f"{API}?{urllib.parse.urlencode({'search': f'set_id:{json.dumps(set_id)}', 'limit': 1})}"
    results = cached_json(RAW / "openfda-label-pinned" / f"setid_{set_id}.json", url)["results"]
    if len(results) != 1 or results[0]["set_id"] != set_id:
        raise SystemExit(f"{set_id}: expected exactly this label from openFDA")
    label = results[0]
    text = clean(label.get("indications_and_usage", []))
    if not text:
        raise SystemExit(f"{set_id}: no 'Indications and usage' section")
    return label, text


def differences(old, new):
    return sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true", help="accept changed texts and rewrite the manifest")
    args = ap.parse_args()
    texts, manifest = [], {}
    for n, (set_id, brands) in enumerate(read_sources().items(), 1):
        label, text = label_text(set_id)
        manifest[set_id] = {"label": f"L{n:02d}", "products": brands, "version": label["version"],
                            "effective_time": label["effective_time"],
                            "sha256": hashlib.sha256(text.encode()).hexdigest()}
        texts.append({**manifest[set_id], "set_id": set_id, "text": text})
    if MANIFEST.exists() and not args.update:
        if changed := differences(json.loads(MANIFEST.read_text()), manifest):
            raise SystemExit(f"label texts differ from labels/manifest.json: {changed}. Check the reference "
                             "annotations, then run again with --update")
    else:
        MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    OUT.write_text(json.dumps(texts, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(texts)} labels for {sum(len(t['products']) for t in texts)} products, "
          f"{sum(len(t['text']) for t in texts):,} characters -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
