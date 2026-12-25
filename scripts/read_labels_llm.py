"""Reader B of article 5: indication statements by a language model (labels/prompts/).

One call per label through Claude Code (`claude -p`), with the prompt as the whole system prompt and the label text as the
whole message: no tools, no MCP servers, no settings, no memory, and a working directory outside the repo, so the model
cannot see the reference set. The answer has to follow a JSON schema.

Reader C is the same output after the gate (labels/shapes.ttl); score_labels.py shows both ("raw" is B, "gated" is C), so
the difference between them is the gate alone. Nothing is repaired or asked again. Only a failed call is repeated.

Output: <set>/runs/<name>-<run>.json (statements, as for reader A) and <set>/runs/meta/<name>-<run>.json (model, SHA-256 of
the prompt, cost, time). A held-out set needs a finished annotation first.

Usage: .venv/bin/python scripts/read_labels_llm.py <name> --model MODEL [--prompt extract-v2]
       [--set first|heldout|heldout2] [--runs 3] [--parallel 4]
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import label_sets

PROMPTS = {p.stem: p for p in sorted((label_sets.LABELS / "prompts").glob("extract-*.md"))}
CONDITIONS = "T2DM T1DM HeartFailure CKD CVD CVRisk DiabeticNephropathy Obesity Overweight MASH OTHER".split()
AIMS = ["glycemic control", "risk reduction", "weight reduction", "treatment"]
optional = lambda kind: {"type": [kind, "null"]}
FIELDS = {"conditions": {"type": "array", "items": {"type": "string", "enum": CONDITIONS}, "minItems": 1},
          "aim": {"type": "string", "enum": AIMS}, "min_age": optional("integer"), "component": optional("string"),
          "product": optional("string"), "quote": {"type": "string"}, "remark": optional("string")}
SCHEMA = {"type": "object", "required": ["statements"], "additionalProperties": False, "properties": {"statements": {
    "type": "array", "items": {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}}}}


def claude_binary():
    version = lambda p: [int(n) for n in re.findall(r"\d+", p.parts[-4])]
    found = shutil.which("claude") or max(
        Path.home().glob(".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"), key=version, default=None)
    if not found:
        raise SystemExit("claude CLI not found (PATH or the VS Code extension)")
    return str(found)


def ask(claude, model, prompt, text, folder, tries=3):
    cmd = [claude, "-p", "--model", model, "--system-prompt", prompt.read_text(), "--json-schema", json.dumps(SCHEMA),
           "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
           "--no-session-persistence", "--output-format", "json"]
    for attempt in range(1, tries + 1):
        proc = subprocess.run(cmd, input=text, cwd=folder, capture_output=True, text=True, timeout=600)
        try:
            body = json.loads(proc.stdout)
            return body["structured_output"]["statements"], {
                "cost_usd": body.get("total_cost_usd"), "seconds": round((body.get("duration_ms") or 0) / 1000, 1),
                "models": sorted(body.get("modelUsage") or {}), "attempts": attempt}
        except (ValueError, KeyError, TypeError):
            error = (proc.stderr or proc.stdout)[-300:]
    raise SystemExit(f"no structured answer after {tries} tries: {error}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt", choices=PROMPTS, required=True)
    ap.add_argument("--set", choices=label_sets.SETS, default="first")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--parallel", type=int, default=4)
    args = ap.parse_args()
    prompt = PROMPTS[args.prompt]
    data, claude = label_sets.load(args.set), claude_binary()
    data.require_finished_annotation()
    (data.runs / "meta").mkdir(parents=True, exist_ok=True)
    targets = [data.runs / f"{args.name}-{n}.json" for n in range(1, args.runs + 1)]
    if done := [t.name for t in targets if t.exists()]:
        raise SystemExit(f"already there, not overwritten: {done}")
    labels = sorted(data.texts)
    for target in targets:
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(args.parallel) as pool:
            answers = list(pool.map(lambda l: ask(claude, args.model, prompt, data.texts[l], folder), labels))
        target.write_text(json.dumps([{"label": l, **s} for l, (found, _) in zip(labels, answers) for s in found],
                                     ensure_ascii=False, indent=1) + "\n")
        meta = {"model": args.model, "prompt": prompt.name, "prompt_sha256": hashlib.sha256(prompt.read_bytes()).hexdigest(),
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "cost_usd": round(sum(m["cost_usd"] or 0 for _, m in answers), 4), "labels": {l: m for l, (_, m) in zip(labels, answers)}}
        (data.runs / "meta" / target.name).write_text(json.dumps(meta, indent=1) + "\n")
        print(f"{target.relative_to(label_sets.ROOT)}: {sum(len(f) for f, _ in answers)} statements, ${meta['cost_usd']:.2f}")


if __name__ == "__main__":
    main()
