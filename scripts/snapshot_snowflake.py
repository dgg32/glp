"""Read-only snapshot of the live GLP Snowflake database before the trial ends.

Uses mcp_server/snowflake_server.py's checked read-only session (reader role, secondary roles off,
re-checked before every statement) and its read-only SQL guard. Writes to data/snowflake/live/.
"""
import csv, datetime, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "mcp_server"))
import snowflake_server as s  # noqa: E402

OUT = ROOT / "data" / "snowflake" / "live"
OUT.mkdir(parents=True, exist_ok=True)


def rows(sql, params=None):
    s._check_read_only(sql)
    return s._rows(sql, params)


manifest = {"taken": datetime.datetime.now(datetime.timezone.utc).isoformat(), "tables": {}, "views": {},
            "semantic_views": {}}
cols, who = rows("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_SECONDARY_ROLES(), CURRENT_VERSION()")
manifest["session"] = dict(zip(cols, map(str, who[0])))

_, objs = rows("SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM GLP.INFORMATION_SCHEMA.TABLES "
               "WHERE TABLE_SCHEMA <> 'INFORMATION_SCHEMA' ORDER BY 1, 2")
for schema, name, kind in objs:
    fq = f"GLP.{schema}.{name}"
    if kind == "VIEW":
        manifest["views"][fq] = rows("SELECT GET_DDL('VIEW', %s)", (fq,))[1][0][0]
        continue
    c, data = rows(f'SELECT * FROM {fq} ORDER BY ALL')
    with open(OUT / f"{schema}.{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(c)
        w.writerows(data)
    manifest["tables"][fq] = {"rows": len(data), "columns": c}
    print(f"{fq}: {len(data)} rows", flush=True)

c, svs = rows("SHOW SEMANTIC VIEWS IN DATABASE GLP")
for r in svs:
    d = dict(zip(c, r))
    fq = f'GLP.{d["schema_name"]}.{d["name"]}'
    ddl = rows("SELECT GET_DDL('SEMANTIC_VIEW', %s)", (fq,))[1][0][0]
    manifest["semantic_views"][fq] = ddl
    (OUT / f'{d["schema_name"]}.{d["name"]}.semantic_view.sql').write_text(ddl)
    print(f"{fq}: semantic view DDL {len(ddl)} chars", flush=True)

for fq, ddl in manifest["views"].items():
    (OUT / f"{fq[4:]}.view.sql").write_text(ddl)
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=1, default=str))
print("wrote", OUT)
