"""Every check in scripts/load_ndb_monthly.py fires: each case damages one input in a temporary copy (clean CSVs,
the curated ingredient and manufacturer tables, the generated semantic files, the DuckDB file) and expects the loader to stop with that check's label. The real
data/duckdb/glp.duckdb and data/clean/ are never written.

Needs data/clean/ndb*_*.csv (clean_ndb.py) and data/duckdb/glp.duckdb (load_duckdb.py). Run with .venv-duckdb:
  .venv-duckdb/bin/python -m pytest tests/test_ndb_monthly_checks.py
"""
import csv
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import load_ndb_monthly as L  # noqa: E402

FILES = ["ndb_products.csv", "ndb_cells.csv", "ndb12_products.csv", "ndb12_slices.csv", "ndb12_cells.csv"]


def first(pred, change):
    def apply(rows):
        row = next(r for r in rows if pred(r))
        change(row)
    return apply


CASES = {
    "1. derived substances": ("ndb_ingredients.csv", first(lambda r: r["yj7"] == "3969019",  # empagliflozin
                                                          lambda r: r.update(substances="linagliptin"))),
    "2. first-release attributes": ("ndb_products.csv", first(lambda r: True, lambda r: r.update(nhi_price="999"))),
    "3. FY2024 month cells": ("ndb_cells.csv", first(lambda r: r["slice"].endswith("/month") and r["quantity"] not in ("", "0"),
                                                    lambda r: r.update(quantity="1"))),
    "4a. FY2025 slices": ("ndb12_cells.csv", lambda rows: rows.pop(0)),
    "4b. FY2025 cells": ("ndb12_cells.csv", first(lambda r: r["masked"] == "true", lambda r: r.update(quantity="5"))),
    "4c. FY2025 prefecture and sex-age": ("ndb12_slices.csv", first(lambda r: r["dimension"] == "sex-age" and r["total"],
                                                                     lambda r: r.update(total="1"))),
    # a product in both releases: its FY2025 price differs from the graph's FY2025 price listing
    "9. the graph's prices per fiscal year": ("ndb12_products.csv", first(lambda r: r["receipt_code"] == "610443002",
                                                                         lambda r: r.update(nhi_price="1.5"))),
    "6. every holder has an organization id": ("jp_manufacturers.csv", first(lambda r: r["id"] == "eli-lilly-japan",
                                                                            lambda r: r.update(manufacturer_ja="x"))),
}
# Checks 7 and 8 guard the generated semantic layer: damage a copy of its files.
TEXT_CASES = {
    "7. the trend product profile": ("japan-trend-views.sql", "sub.N_SUBSTANCES > 1 AS IS_COMBINATION",
                                     "sub.N_SUBSTANCES >= 1 AS IS_COMBINATION"),
    "8. verified query jpt_glp1_substance_trend": ("japan-trend-verified-queries.json",
                                                    "class_id = 'GLP1ReceptorAgonist'", "class_id = 'SGLT2Inhibitor'"),
}


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    if not (L.DB.exists() and all((L.CLEAN / f).exists() for f in FILES)):
        pytest.skip("needs data/clean/ndb*_*.csv and data/duckdb/glp.duckdb")
    for f in FILES:
        shutil.copy(L.CLEAN / f, tmp_path / f)
    shutil.copy(L.INGREDIENTS, tmp_path / "ndb_ingredients.csv")
    shutil.copy(L.MANUFACTURERS, tmp_path / "jp_manufacturers.csv")
    for f in ("japan-trend-views.sql", "japan-trend.sql", "japan-trend-verified-queries.json"):
        shutil.copy(L.SEMANTIC / f, tmp_path / f)
    shutil.copy(L.DB, tmp_path / "glp.duckdb")
    monkeypatch.setattr(L, "CLEAN", tmp_path)
    monkeypatch.setattr(L, "DB", tmp_path / "glp.duckdb")
    monkeypatch.setattr(L, "INGREDIENTS", tmp_path / "ndb_ingredients.csv")
    monkeypatch.setattr(L, "MANUFACTURERS", tmp_path / "jp_manufacturers.csv")
    monkeypatch.setattr(L, "SEMANTIC", tmp_path)
    return tmp_path


@pytest.mark.parametrize("label", list(CASES))
def test_check_fires(sandbox, label, capsys):
    file, damage = CASES[label]
    path = sandbox / file
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    fields = list(rows[0])
    damage(rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(SystemExit) as e:
        L.main()
    assert str(e.value).startswith(f"check failed: {label}"), str(e.value)


@pytest.mark.parametrize("label", list(TEXT_CASES))
def test_semantic_check_fires(sandbox, label):
    file, old, new = TEXT_CASES[label]
    text = (sandbox / file).read_text()
    assert text.count(old) == 1, f"{old!r} not once in {file}"
    (sandbox / file).write_text(text.replace(old, new))
    with pytest.raises(SystemExit) as e:
        L.main()
    assert str(e.value).startswith(f"check failed: {label}"), str(e.value)


def test_clean_inputs_pass(sandbox):
    L.main()  # the undamaged copies load
