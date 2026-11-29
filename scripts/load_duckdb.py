"""Load the relational export (data/snowflake/*.csv, written by export_snowflake.py) into a local DuckDB file.

data/duckdb/glp.duckdb mirrors the Snowflake database GLP: same schemas (VOCAB, US, JP), table names, column
types and primary keys, so GLP.<SCHEMA>.<TABLE> resolves the same way in both and the SQL in
mapping/glp.r2rml.ttl and semantic/*.sql runs unchanged where the dialects agree. No account, no trial.

Schema SEMANTIC holds the helper views and the four semantic views, ported from the Snowflake GET_DDL snapshot
in data/snowflake/live/ (scripts/snapshot_snowflake.py, taken 2026-11-29 before the trial ended).

Rerunnable: the file is rebuilt from scratch. Refuses to load if a CSV does not match the sha256 in tables.json.
Run with .venv-duckdb (requirements-duckdb.txt: DuckDB 2.0.0, the newest release with community builds of
semantic_views 0.19.0, rdf and ossie; 2.0.1 has none yet).
"""
import hashlib, json, re
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "snowflake"
DB = ROOT / "data" / "duckdb" / "glp.duckdb"
LIVE = SRC / "live"
# Snowflake functions the view DDL uses, as DuckDB macros.
SHIMS = {"iff(c, a, b)": "CASE WHEN c THEN a ELSE b END", "boolor_agg(x)": "bool_or(x)"}


def duck_type(col):
    """Snowflake column spec -> DuckDB column spec. NUMBER(p[,s]) -> DECIMAL(p,s); the rest is shared."""
    return re.sub(r"\bNUMBER\((\d+)(?:,(\d+))?\)", lambda m: f"DECIMAL({m[1]},{m[2] or 0})", col)


def port_view(ddl, name):
    """Snowflake GET_DDL of a view -> DuckDB: drop the view COMMENT, qualify the name, LISTAGG -> string_agg."""
    ddl = re.sub(r"\)\s*COMMENT\s*=\s*'(?:[^']|'')*'\s*\n?\s*as\s", ") AS ", ddl, count=1, flags=re.I)
    ddl = re.sub(r"(?i)^create or replace view \w+", f"CREATE OR REPLACE VIEW GLP.SEMANTIC.{name}", ddl)
    return re.sub(r"(?is)LISTAGG\((.+?),\s*('[^']*')\)\s*WITHIN GROUP\s*\(ORDER BY ([^)]*)\)",
                  r"string_agg(\1, \2 ORDER BY \3)", ddl)


def create_semantic_views(con):
    """The helper views behind the semantic views (schema SEMANTIC), from the Snowflake GET_DDL snapshot
    (scripts/snapshot_snowflake.py -> data/snowflake/live/). Views read other views, so retry until all exist."""
    files = sorted(LIVE.glob("SEMANTIC.*.view.sql"))
    if not files:
        print("no view DDL in", LIVE.relative_to(ROOT), "- skipping schema SEMANTIC")
        return
    con.execute("CREATE SCHEMA SEMANTIC")
    for name, body in SHIMS.items():
        con.execute(f"CREATE MACRO {name} AS {body}")
    pending = {f.name.split(".")[1]: f.read_text() for f in files}
    while pending:
        errors = {}
        for name, ddl in list(pending.items()):
            try:
                con.execute(port_view(ddl, name))
                del pending[name]
            except duckdb.CatalogException as e:  # usually a view it reads that does not exist yet
                errors[name] = str(e).splitlines()[0]
        if len(errors) == len(pending) and pending:
            raise SystemExit("cannot create views: " + "; ".join(f"{k}: {v}" for k, v in errors.items()))
    print(f"SEMANTIC: {len(files)} views")
    create_semantic_layer(con)


ITEM = re.compile(r"(?mi)^(\s*(?:private\s+)?)(\w+)\.(\w+)(\s+as\s)")
AGGREGATE = re.compile(r"(?i)\b(sum|count|avg|min|max|stddev\w*|median|any_value)\s*\(")


def port_semantic_view(ddl):
    """Snowflake GET_DDL of a semantic view -> the semantic_views extension (v0.19.0). Three differences:
    - WITH EXTENSION (CA/OSI = '<json>') is Snowflake-only: dropped (the OSI YAML lives in semantic/ anyway);
    - metrics: GET_DDL writes aggregate metrics unqualified (TOTAL_CLAIMS as SUM(prescription.claims)), the
      extension wants table.metric: qualified with the first table the expression reads;
    - Snowflake scopes dimension and fact names per table, the extension has one namespace per view: a name on
      several tables keeps its name on the table whose primary key it is and gets the table as prefix elsewhere
      (prescription_class.CLAIMS -> PRESCRIPTION_CLASS_CLAIMS). Metric expressions read the table columns, so
      they are unchanged."""
    ddl = re.sub(r"(?is)\s*with extension\s*\(.*\)\s*;?\s*$", ";", ddl)
    i = ddl.lower().index("\tmetrics (")
    head, metrics = ddl[:i], ddl[i:]

    def qualify(m):
        tables = re.findall(r"\b([A-Za-z_]\w*)\.[A-Za-z_]\w*", m[3])
        return f"{m[1]}{tables[0]}.{m[2]}{m[3]}" if tables and AGGREGATE.search(m[3]) else m[0]
    metrics = re.sub(r"(?m)^(\s*(?:private\s+)?)(\w+)(\s+as\s.*)$", qualify, metrics)

    keys = {a.upper(): k.upper() for a, k in re.findall(r"(?mi)^\s*(\w+) as GLP\.\S+ primary key \((\w+)\)", head)}
    owners = {}
    for _, table, name, _ in ITEM.findall(head):
        owners.setdefault(name.upper(), []).append(table.upper())
    shared = {n for n, t in owners.items() if len(t) > 1}
    head = ITEM.sub(lambda m: f"{m[1]}{m[2]}.{m[2]}_{m[3]}{m[4]}"
                    if m[3].upper() in shared and keys.get(m[2].upper()) != m[3].upper() else m[0], head)
    return head + metrics


def create_semantic_layer(con):
    """The four semantic views (native and OSI, US and Japan) from the GET_DDL snapshot, through the
    community extension semantic_views (needs DuckDB 2.0.0 for v0.19.0; v0.14.2 on 1.5.6 rejects them)."""
    con.execute("INSTALL semantic_views FROM community")
    con.execute("LOAD semantic_views")
    con.execute("SET search_path = 'glp.SEMANTIC,glp.main'")
    for f in sorted(LIVE.glob("SEMANTIC.*.semantic_view.sql")):
        con.execute(port_semantic_view(f.read_text()))
        print(f"SEMANTIC: semantic view {f.name.split('.')[1]}")


def main():
    manifest = json.loads((SRC / "tables.json").read_text())
    for t in manifest["tables"]:
        digest = hashlib.sha256((SRC / t["file"]).read_bytes()).hexdigest()
        if digest != t["sha256"]:
            raise SystemExit(f"{t['file']}: sha256 differs from tables.json; rerun export_snowflake.py")
    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))  # catalog name = file stem = glp
    for schema in sorted({t["name"].split(".")[0] for t in manifest["tables"]}):
        con.execute(f"CREATE SCHEMA {schema}")
    for t in manifest["tables"]:
        cols = [duck_type(c) for c in t["columns"]]
        key = f", PRIMARY KEY ({', '.join(t['key'])})" if t.get("key") else ""
        con.execute(f"CREATE TABLE {t['name']} ({', '.join(cols)}{key})")
        names = [c.split()[0] for c in t["columns"]]
        con.execute(f"INSERT INTO {t['name']} BY NAME SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                    [str(SRC / t["file"])])
        n = con.execute(f"SELECT COUNT(*) FROM {t['name']}").fetchone()[0]
        if n != t["rows"]:
            raise SystemExit(f"{t['name']}: {n} rows loaded, tables.json says {t['rows']}")
        print(f"{t['name']}: {n} rows, {len(names)} columns")
    create_semantic_views(con)
    con.close()
    print("wrote", DB.relative_to(ROOT))


if __name__ == "__main__":
    main()
