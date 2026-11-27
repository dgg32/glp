"""Ask Claude the evaluation questions of eval_claude.py through the official Neo4j MCP server, score the answers.

The Neo4j counterpart of eval_claude.py (Snowflake): same 12 questions (7 US, 5 Japan), same ground truth, same
scoring, same headless Claude Code setup (`claude -p`, no built-in tools, no other MCP servers, no settings, a
working directory outside the repo). Only the tools differ: the stock neo4j-mcp server (get-schema, read-cypher)
over the graph loaded by load_neo4j.py, in read-only mode, with write-cypher not allowed either. Unlike the
project's Stardog and Snowflake servers it has no instructions, no describe_model and no resolve_term: what the
agent knows about the graph is what get-schema reads from the database (apoc.meta), not the Ontology Graph Spec
model with its descriptions and en/ja/zh aliases.

Ground truth is the one saved with the Snowflake runs (data/validation/claude-eval-{us,jp}-native.json), so both
evaluations are scored against identical numbers and nothing connects to Snowflake. The Snowflake-only check
share.prepared_metric (a semantic view metric was used) is dropped.

Runs on the logged-in Claude Code account (a subscription works; total_cost_usd is the API-price equivalent).
Credentials: NEO4J_* in .env, passed to the server through the environment, never written to a file.

--with-model adds the second arm: mcp_server/neo4j_server.py (describe_model, resolve_term), which reads only the
Ontology Graph Spec model, next to the same stock server. Same questions, prompt and read-cypher tool.

Writes data/validation/claude-eval-neo4j-<label>.json and prints a comparison with the Snowflake runs.
Usage: .venv-snowflake/bin/python scripts/eval_claude_neo4j.py <label> [--with-model] [--runs N]
           [--only question-id] [--parallel N] [--claude-model MODEL]
"""
import argparse
import json
import re
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_claude  # noqa: E402
from eval_analyst import JP_QUESTIONS, QUESTIONS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MCP_BINARY = Path(os.environ.get("NEO4J_MCP_BINARY", Path.home() / "Documents/neo4j-mcp_Darwin_arm64/neo4j-mcp"))
TOOLS = ["mcp__neo4j__get-schema", "mcp__neo4j__read-cypher"]
MODEL_TOOLS = ["mcp__glp-neo4j__describe_model", "mcp__glp-neo4j__resolve_term"]
MODEL_SERVER = ROOT / "mcp_server" / "neo4j_server.py"
# The same prompt for both arms (run1 said "the neo4j tools"; from run2 on both arms use this one).
SYSTEM = ("Answer the user's question about the data with the available tools. The user cannot reply, so do not "
          "ask clarifying questions; state any assumption you make.")
DROPPED_CHECKS = {("share", "prepared_metric")}
LIMIT_TEXT = re.compile(r"hit your .{0,40}limit|out of (usage )?credits|usage limit", re.I)


def load_env():
    path = ROOT / ".env"
    for line in path.read_text().splitlines() if path.exists() else []:
        if line.startswith("NEO4J_") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    os.environ.update(NEO4J_READ_ONLY="true", NEO4J_TELEMETRY="false")
    if not os.environ.get("NEO4J_PASSWORD"):
        sys.exit("NEO4J_PASSWORD missing (.env)")


def snowflake_baseline(country):
    saved = json.loads((ROOT / "data" / "validation" / f"claude-eval-{country}-native.json").read_text())
    return saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--claude-model")
    ap.add_argument("--with-model", action="store_true", help="add the OGS model server (describe_model, resolve_term)")
    ap.add_argument("--retry", action="store_true",
                    help="rerun only the failed sessions (errors, usage-limit messages) of <label> and merge them in")
    ap.add_argument("--with-guide", action="store_true",
                    help="the model server plus the semantic layer of the Stardog/Snowflake servers (GLP_NEO4J_GUIDE=1)")
    args = ap.parse_args()
    args.with_model = args.with_model or args.with_guide
    load_env()
    tools = TOOLS + (MODEL_TOOLS if args.with_model else [])
    eval_claude.TOOLS, eval_claude.SYSTEM = tools, SYSTEM   # ask() builds the command from these

    base = {c: snowflake_baseline(c) for c in ("us", "jp")}
    questions = {**{q: ("us", t) for q, (t, _) in QUESTIONS.items()}, **{q: ("jp", t) for q, (t, _) in JP_QUESTIONS.items()}}
    if args.only:
        questions = {q: v for q, v in questions.items() if q == args.only}

    workdir = Path(tempfile.mkdtemp(prefix="glp-claude-eval-neo4j-"))  # outside the repo: no CLAUDE.md, no files
    servers = {"neo4j": {"command": str(MCP_BINARY), "args": []}}
    if args.with_model:
        servers["glp-neo4j"] = {"command": str(ROOT / ".venv" / "bin" / "python"), "args": [str(MODEL_SERVER)],
                                "env": {"GLP_NEO4J_GUIDE": "1" if args.with_guide else "0"}}
    (workdir / "mcp.json").write_text(json.dumps({"mcpServers": servers}))
    claude = eval_claude.claude_binary()

    def work(job):
        qid, run = job
        country, text = questions[qid]
        entry = {"question": qid, "country": country, "run": run, **eval_claude.ask(claude, workdir, text, args.claude_model)}
        if "error" not in entry and LIMIT_TEXT.search(entry.get("answer", "")[:300]):
            entry["error"] = "usage limit: " + entry["answer"][:200]   # not an answer: never scored
        cyphers = [c["input"].get("query", "") for c in entry["tool_calls"] if c["tool"] == "read-cypher"]
        entry["cypher_calls"] = len(cyphers)
        entry["schema_calls"] = sum(c["tool"] == "get-schema" for c in entry["tool_calls"])
        entry["model_calls"] = sum(c["tool"] in ("describe_model", "resolve_term") for c in entry["tool_calls"])
        if "error" not in entry:
            checks = eval_claude.score(qid, base[country]["truth"], base[country].get("extra_truth", {}),
                                       entry["answer"], cyphers)
            entry["checks"] = {k: v for k, v in checks.items() if (qid, k) not in DROPPED_CHECKS}
        mark = "ERR " + entry.get("error", "")[:200] if "error" in entry else \
            " ".join(f"{k}={'✓' if v else '✗'}" for k, v in entry["checks"].items())
        print(f"{qid:12} run {run}: {mark}  ({entry.get('turns')} turns, {entry['cypher_calls']} Cypher, "
              f"{entry.get('seconds')} s)", flush=True)
        return entry

    out = ROOT / "data" / "validation" / f"claude-eval-neo4j-{args.label}.json"
    saved = None
    if args.retry:
        saved = json.loads(out.read_text())
        assert saved["arm"] == ("with OGS model and guide" if args.with_guide else "with OGS model" if args.with_model
                                else "stock server only"), "--retry needs the same arm flags as the original run"
        bad = lambda e: "error" in e or LIMIT_TEXT.search(e.get("answer", "")[:300])  # noqa: E731
        jobs = [(e["question"], e["run"]) for e in saved["results"] if bad(e)]
        args.runs = saved["runs"]
        print(f"retrying {len(jobs)} failed sessions: {jobs}")
    else:
        jobs = [(qid, run) for qid in questions for run in range(args.runs)]
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        results = list(pool.map(work, jobs))
    shutil.rmtree(workdir, ignore_errors=True)
    if saved:
        fresh = {(e["question"], e["run"]): e for e in results}
        results = [fresh.get((e["question"], e["run"]), e) for e in saved["results"]]
        for e in results:
            if (e["question"], e["run"]) in fresh:
                e["retried"] = True

    arm = "with OGS model and guide" if args.with_guide else "with OGS model" if args.with_model else "stock server only"
    out.write_text(json.dumps({"label": args.label, "arm": arm,
                               "server": "neo4j-mcp (official, read-only)" + (" + glp-neo4j" if args.with_model else ""),
                               "tools": tools, "system": SYSTEM,
                               "ground_truth": "claude-eval-{us,jp}-native.json", "runs": args.runs,
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "results": results},
                              indent=1, ensure_ascii=False, default=str))
    summary(questions, results, base, out)


def summary(questions, results, base, out):
    print(f"\n{'question':12} {'check':18} {'Neo4j':>7} {'Snowflake':>10}")
    for qid, (country, _) in questions.items():
        es = [e for e in results if e["question"] == qid]
        sf = [e for e in base[country]["results"] if e["question"] == qid]
        checks = next((list(e["checks"]) for e in es if "checks" in e), [])
        for check in checks:
            n = sum(bool(e.get("checks", {}).get(check)) for e in es)
            m = sum(bool(e.get("checks", {}).get(check)) for e in sf)
            print(f"{qid:12} {check:18} {f'{n}/{len(es)}':>7} {f'{m}/{len(sf)}':>10}")
        errors = sum("error" in e for e in es)
        if errors:
            print(f"{qid:12} {'errors':18} {f'{errors}/{len(es)}':>7}")
    done = [e for e in results if "error" not in e]
    if done:
        print(f"\nmean {sum(e['turns'] or 0 for e in done) / len(done):.1f} turns, "
              f"{sum(e['cypher_calls'] for e in done) / len(done):.1f} Cypher queries, "
              f"{sum(e['seconds'] or 0 for e in done) / len(done):.0f} s, "
              f"${sum(e['cost_usd'] or 0 for e in done) / len(done):.2f} API-equivalent per answer; "
              f"model {done[0]['model']}")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
