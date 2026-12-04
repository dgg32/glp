"""Add NDB Open Data's 12th release (monthly FY2025) to data/duckdb/glp.duckdb, next to the graph's FY2024.

Run after load_duckdb.py, with .venv-duckdb. The graph stays the source of meaning (products, substances,
classes, labels); the monthly numbers go straight from data/clean/ndb12_*.csv (clean_ndb.py) into DuckDB,
because a year of them (~1.4M cells) does not belong in a triple store on Stardog Cloud Free.

Tables (schema JP):
  PRODUCT_RELEASE    product x fiscal year: name, YJ code, NHI price, generic flag as each release prints
                     them. Each release carries its own fiscal year's prices (measured 2026-12-04), so price
                     and generic flag belong to the year, not the product. FY2024 = the graph's JP.PRODUCT.
  MONTHLY_TOTAL      FY2025 national total per product, month and care setting (総計)
  MONTHLY_QUANTITY   FY2025 cells: by prefecture or by sex and age band, per month (same keys as JP.QUANTITY)
Views (schema JP):
  PRODUCT_SUBSTANCE_ALL, PRODUCT_CLASS_ALL   the graph's rows plus derived rows for products the graph does
                     not hold yet (new in FY2025), by the graph's own rule: YJ ingredient -> substances
                     (vocab/src/ndb_ingredients.csv) -> class and all broader classes. The derivation must
                     reproduce the graph's rows for every product the graph holds, or nothing is loaded.
  NATIONAL_MONTH     one national monthly series, April 2024 on: FY2024 from the graph (JP.QUANTITY,
                     breakdown month), FY2025 from MONTHLY_TOTAL; value in yen at that fiscal year's price
  NATIONAL_MONTH_YJ  the same, summed per YJ code: a long-listed original under 選定療養 has a second receipt
                     code (（選）) from October 2024 to its exit from the scheme, so trends per receipt code
                     show false steps. Trend by YJ code, substance or class, never by receipt code.

Checks (any failure stops the load and rolls it back):
  1. the derived substances and classes equal the graph's for all 510 FY2024 products
  2. FY2024 attributes in PRODUCT_RELEASE equal the graph's JP.PRODUCT (YJ code, price, generic flag)
  3. FY2024 month cells in the graph equal data/clean/ndb_cells.csv
  4. FY2025: 47 prefecture or 42 sex-age cells per slice; a quantity XOR the masked flag; no negative
     quantity; the prefecture and sex-age slices of a product, month and setting carry the same total
  5. every FY2025 product has a substance and sits under DrugsUsedInDiabetes

Usage: .venv-duckdb/bin/python scripts/load_ndb_monthly.py
"""
import csv
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "duckdb" / "glp.duckdb"
CLEAN = ROOT / "data" / "clean"
INGREDIENTS = ROOT / "vocab" / "src" / "ndb_ingredients.csv"
FY = {"ndb": 2024, "ndb12": 2025}


def fail_if(con, label, sql):
    rows = con.execute(sql).fetchall()
    if rows:
        raise SystemExit(f"check failed: {label}: {len(rows)} rows, e.g. {rows[:3]}")
    print(f"ok: {label}")


def main():
    con = duckdb.connect(str(DB))
    if not con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'JP' "
                       "AND table_name = 'PRODUCT'").fetchone()[0]:
        raise SystemExit("glp.duckdb has no JP.PRODUCT: run load_duckdb.py first")
    con.execute("BEGIN")
    for t in ("NATIONAL_MONTH_YJ", "NATIONAL_MONTH", "PRODUCT_CLASS_ALL", "PRODUCT_SUBSTANCE_ALL"):
        con.execute(f"DROP VIEW IF EXISTS JP.{t}")
    for t in ("MONTHLY_QUANTITY", "MONTHLY_TOTAL", "PRODUCT_RELEASE", "DERIVED_SUBSTANCE_ID", "DERIVED_CLASS_ID"):
        con.execute(f"DROP TABLE IF EXISTS JP.{t}")

    con.execute("""CREATE TABLE JP.PRODUCT_RELEASE (PRODUCT_ID VARCHAR NOT NULL, FISCAL_YEAR INTEGER NOT NULL,
        PRODUCT_NAME_JA VARCHAR NOT NULL, YJ_CODE VARCHAR NOT NULL, JP_CLASS_CODE VARCHAR NOT NULL,
        NHI_PRICE DECIMAL(12,2) NOT NULL, IS_GENERIC BOOLEAN NOT NULL, DISPENSING_UNIT VARCHAR NOT NULL,
        ROUTE VARCHAR NOT NULL, IN_GRAPH BOOLEAN NOT NULL, PRIMARY KEY (PRODUCT_ID, FISCAL_YEAR))""")
    for stem, year in FY.items():
        con.execute("""INSERT INTO JP.PRODUCT_RELEASE
            SELECT receipt_code, ?, name_ja, yj_code, ndb_class, CAST(nhi_price AS DECIMAL(12,2)), ndb_generic = '1',
                   unit_ja, route, receipt_code IN (SELECT PRODUCT_ID FROM JP.PRODUCT)
            FROM read_csv(?, header=true, all_varchar=true)""", [year, str(CLEAN / f"{stem}_products.csv")])

    con.execute("""CREATE TABLE JP.MONTHLY_TOTAL (PRODUCT_ID VARCHAR NOT NULL, MONTH DATE NOT NULL,
        CARE_SETTING_ID VARCHAR NOT NULL, TOTAL_QUANTITY DECIMAL(18,5), IS_MASKED BOOLEAN NOT NULL,
        PRIMARY KEY (PRODUCT_ID, MONTH, CARE_SETTING_ID))""")
    slices = f"read_csv('{CLEAN / 'ndb12_slices.csv'}', header=true, all_varchar=true)"
    con.execute(f"""INSERT INTO JP.MONTHLY_TOTAL
        SELECT receipt_code, CAST(month || '-01' AS DATE), setting, CAST(NULLIF(total, '') AS DECIMAL(18,5)),
               total_masked = 'true'
        FROM {slices} WHERE dimension = 'prefecture'""")

    con.execute("""CREATE TABLE JP.MONTHLY_QUANTITY (PRODUCT_ID VARCHAR NOT NULL, MONTH DATE NOT NULL,
        CARE_SETTING_ID VARCHAR NOT NULL, BREAKDOWN VARCHAR NOT NULL, CELL VARCHAR NOT NULL,
        PREFECTURE_CODE VARCHAR, SEX_AGE_CODE VARCHAR, QUANTITY DECIMAL(18,5), IS_MASKED BOOLEAN NOT NULL,
        PRIMARY KEY (PRODUCT_ID, MONTH, CARE_SETTING_ID, BREAKDOWN, CELL))""")
    con.execute(f"""INSERT INTO JP.MONTHLY_QUANTITY
        SELECT s.receipt_code, CAST(s.month || '-01' AS DATE), s.setting, s.dimension, c.key,
               CASE WHEN s.dimension = 'prefecture' THEN c.key END, CASE WHEN s.dimension = 'sex-age' THEN c.key END,
               CAST(NULLIF(c.quantity, '') AS DECIMAL(18,5)), c.masked = 'true'
        FROM read_csv('{CLEAN / 'ndb12_cells.csv'}', header=true, all_varchar=true) c JOIN {slices} s USING (slice)""")

    # Substances and classes for products the graph does not hold yet, by the graph's rule.
    con.execute(f"""CREATE TEMP TABLE derived_substance AS
        SELECT DISTINCT r.PRODUCT_ID, trim(unnest(string_split(i.substances, '|'))) AS SUBSTANCE_ID
        FROM JP.PRODUCT_RELEASE r
        JOIN read_csv('{INGREDIENTS}', header=true, all_varchar=true) i ON i.yj7 = left(r.YJ_CODE, 7)""")
    con.execute("""CREATE TEMP TABLE derived_class AS
        SELECT DISTINCT d.PRODUCT_ID, a.ANCESTOR_CLASS_ID AS CLASS_ID FROM derived_substance d
        JOIN VOCAB.SUBSTANCE s USING (SUBSTANCE_ID) JOIN VOCAB.CLASS_ANCESTOR a ON a.CLASS_ID = s.CLASS_ID""")
    for what, graph, derived, col in (("substances", "JP.PRODUCT_SUBSTANCE", "derived_substance", "SUBSTANCE_ID"),
                                      ("classes", "JP.PRODUCT_CLASS", "derived_class", "CLASS_ID")):
        fail_if(con, f"1. derived {what} equal the graph's for every product it holds", f"""
            (SELECT PRODUCT_ID, {col} FROM {graph}
             EXCEPT SELECT PRODUCT_ID, {col} FROM {derived} WHERE PRODUCT_ID IN (SELECT PRODUCT_ID FROM JP.PRODUCT))
            UNION ALL
            (SELECT PRODUCT_ID, {col} FROM {derived} WHERE PRODUCT_ID IN (SELECT PRODUCT_ID FROM JP.PRODUCT)
             EXCEPT SELECT PRODUCT_ID, {col} FROM {graph})""")
        # Temp tables vanish with the connection, so the derived rows the view needs are kept as a table.
        con.execute(f"CREATE TABLE JP.DERIVED_{col} AS SELECT * FROM {derived} "
                    f"WHERE PRODUCT_ID NOT IN (SELECT PRODUCT_ID FROM JP.PRODUCT)")
        con.execute(f"""CREATE VIEW JP.{graph.split('.')[1]}_ALL AS
            SELECT PRODUCT_ID, {col}, TRUE AS FROM_GRAPH FROM {graph}
            UNION ALL SELECT PRODUCT_ID, {col}, FALSE FROM JP.DERIVED_{col}""")

    fail_if(con, "2. FY2024 release attributes equal the graph's JP.PRODUCT", """
        SELECT p.PRODUCT_ID FROM JP.PRODUCT p FULL JOIN (SELECT * FROM JP.PRODUCT_RELEASE WHERE FISCAL_YEAR = 2024) r
          USING (PRODUCT_ID)
        WHERE r.PRODUCT_ID IS NULL OR p.PRODUCT_ID IS NULL OR p.YJ_CODE <> r.YJ_CODE
           OR p.NHI_PRICE <> r.NHI_PRICE OR p.IS_GENERIC <> r.IS_GENERIC OR p.JP_CLASS_CODE <> r.JP_CLASS_CODE""")
    fail_if(con, "3. FY2024 month cells in the graph equal data/clean/ndb_cells.csv", f"""
        WITH raw AS (
            SELECT split_part(slice, '/', 1) AS PRODUCT_ID, split_part(slice, '/', 3) AS CARE_SETTING_ID,
                   CAST(key || '-01' AS DATE) AS MONTH, CAST(NULLIF(quantity, '') AS DECIMAL(18,5)) AS QUANTITY,
                   masked = 'true' AS IS_MASKED
            FROM read_csv('{CLEAN / 'ndb_cells.csv'}', header=true, all_varchar=true) WHERE slice LIKE '%/month')
        (SELECT * FROM raw EXCEPT SELECT PRODUCT_ID, CARE_SETTING_ID, MONTH, QUANTITY, IS_MASKED
                                  FROM JP.QUANTITY WHERE BREAKDOWN = 'month')
        UNION ALL
        (SELECT PRODUCT_ID, CARE_SETTING_ID, MONTH, QUANTITY, IS_MASKED FROM JP.QUANTITY WHERE BREAKDOWN = 'month'
         EXCEPT SELECT * FROM raw)""")
    fail_if(con, "4a. FY2025 slices have 47 prefecture or 42 sex-age cells", """
        SELECT PRODUCT_ID, MONTH, CARE_SETTING_ID, BREAKDOWN, COUNT(*) FROM JP.MONTHLY_QUANTITY
        GROUP BY ALL HAVING COUNT(*) <> CASE BREAKDOWN WHEN 'prefecture' THEN 47 ELSE 42 END""")
    fail_if(con, "4b. FY2025 cells hold a non-negative quantity XOR the masked flag", """
        SELECT * FROM JP.MONTHLY_QUANTITY WHERE (QUANTITY IS NULL) <> IS_MASKED OR QUANTITY < 0
        UNION ALL SELECT PRODUCT_ID, MONTH, CARE_SETTING_ID, NULL, NULL, NULL, NULL, TOTAL_QUANTITY, IS_MASKED
        FROM JP.MONTHLY_TOTAL WHERE (TOTAL_QUANTITY IS NULL) <> IS_MASKED OR TOTAL_QUANTITY < 0""")
    fail_if(con, "4c. FY2025 prefecture and sex-age slices carry the same national total", f"""
        SELECT p.receipt_code, p.month, p.setting, p.total, a.total FROM {slices} p JOIN {slices} a
          ON a.receipt_code = p.receipt_code AND a.month = p.month AND a.setting = p.setting
        WHERE p.dimension = 'prefecture' AND a.dimension = 'sex-age'
          AND (p.total_masked <> a.total_masked OR p.total IS DISTINCT FROM a.total)
        UNION ALL
        SELECT receipt_code, month, setting, NULL, NULL FROM {slices} GROUP BY ALL HAVING COUNT(*) <> 2""")
    fail_if(con, "5. every FY2025 product has a substance and sits under DrugsUsedInDiabetes", """
        SELECT PRODUCT_ID FROM JP.PRODUCT_RELEASE WHERE FISCAL_YEAR = 2025 AND (
            PRODUCT_ID NOT IN (SELECT PRODUCT_ID FROM JP.PRODUCT_SUBSTANCE_ALL)
            OR PRODUCT_ID NOT IN (SELECT PRODUCT_ID FROM JP.PRODUCT_CLASS_ALL WHERE CLASS_ID = 'DrugsUsedInDiabetes'))""")

    con.execute("""CREATE VIEW JP.NATIONAL_MONTH AS
        WITH series AS (
            SELECT PRODUCT_ID, MONTH, CARE_SETTING_ID, QUANTITY, IS_MASKED, 2024 AS FISCAL_YEAR
            FROM JP.QUANTITY WHERE BREAKDOWN = 'month'
            UNION ALL
            SELECT PRODUCT_ID, MONTH, CARE_SETTING_ID, TOTAL_QUANTITY, IS_MASKED, 2025 FROM JP.MONTHLY_TOTAL)
        SELECT s.PRODUCT_ID, s.MONTH, s.FISCAL_YEAR, s.CARE_SETTING_ID, r.YJ_CODE, r.PRODUCT_NAME_JA, r.IS_GENERIC,
               r.NHI_PRICE, s.QUANTITY, s.QUANTITY * r.NHI_PRICE AS VALUE_YEN, s.IS_MASKED
        FROM series s JOIN JP.PRODUCT_RELEASE r ON r.PRODUCT_ID = s.PRODUCT_ID AND r.FISCAL_YEAR = s.FISCAL_YEAR""")
    con.execute("""CREATE VIEW JP.NATIONAL_MONTH_YJ AS
        SELECT YJ_CODE, MONTH, FISCAL_YEAR, CARE_SETTING_ID, COUNT(DISTINCT PRODUCT_ID) FILTER (WHERE QUANTITY > 0 OR IS_MASKED) AS RECEIPT_CODES,
               SUM(QUANTITY) AS QUANTITY, SUM(VALUE_YEN) AS VALUE_YEN, BOOL_OR(IS_MASKED) AS ANY_MASKED
        FROM JP.NATIONAL_MONTH GROUP BY ALL""")
    con.execute("COMMIT")

    for t in ("PRODUCT_RELEASE", "MONTHLY_TOTAL", "MONTHLY_QUANTITY", "NATIONAL_MONTH", "NATIONAL_MONTH_YJ"):
        print(f"JP.{t}: {con.execute(f'SELECT COUNT(*) FROM JP.{t}').fetchone()[0]:,} rows")
    print("new products (classes derived, not yet in the graph):",
          con.execute("SELECT COUNT(*) FROM JP.PRODUCT_RELEASE WHERE NOT IN_GRAPH").fetchone()[0])
    con.close()


if __name__ == "__main__":
    main()
