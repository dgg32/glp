"""Download NDB Open Data, 12th release (monthly, FY2025 claims), prescription drugs.

  data/raw/ndb12/ndb12_prescription_<YYYYMM>.zip   one ZIP per claim month, incl. public-expense claims
  data/raw/ndb12/ndb12_monthly_overview.pdf        MHLW's two-page note on the monthly release
  data/raw/ndb12/extracted/<YYYYMM>/               the oral (内服) and injection (注射) workbooks

Each month has the 11th release's layout minus the 診療月別 tables: oral workbooks per setting (外来（院外）,
外来（院内）, 入院) and one injection workbook with three sheets, each by prefecture (都道府県別) and by sex
and age (性年齢別). MHLW: the aggregation follows the release before last (前々回), and the sum of the months
may differ from the annual figures because of late claims (月遅れ).

Release page: https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000177221_00020.html
The May 2025 file was replaced on 2026-10-16; MONTHS holds the replacement (001760216). Add new months to
MONTHS as MHLW publishes them. Files that already exist are skipped, so the script is safe to rerun.
Licence: NDB Open Data may be used without application if the source is cited (MHLW FAQ).

Usage: python3 scripts/download_ndb12.py
"""
import sys
import zipfile
from pathlib import Path

from download_ndb import fetch

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "ndb12"
BASE = "https://www.mhlw.go.jp/content/12400000/"
MONTHS = {"202504": "001758801", "202505": "001760216", "202506": "001758804"}  # 処方薬, 公費レセプトを含む
OVERVIEW = "001727731.pdf"
KEEP = ("【内服】", "【注射】")  # topical (外用) has no diabetes drugs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fetch(BASE + OVERVIEW, OUT / "ndb12_monthly_overview.pdf")
    for month, content_id in MONTHS.items():
        zip_path = OUT / f"ndb12_prescription_{month}.zip"
        fetch(f"{BASE}{content_id}.zip", zip_path)
        target = OUT / "extracted" / month
        extracted = 0
        with zipfile.ZipFile(zip_path, metadata_encoding="cp932") as z:  # Shift-JIS names without the UTF-8 flag
            for info in z.infolist():
                name = Path(info.filename).name
                if "01_処方薬" in info.filename and name.endswith(".xlsx") and name.startswith(KEEP):
                    if ".." in Path(info.filename).parts or Path(info.filename).is_absolute():
                        sys.exit(f"unsafe path in ZIP: {info.filename}")
                    target.mkdir(parents=True, exist_ok=True)
                    (target / name).write_bytes(z.read(info))
                    extracted += 1
        if extracted != 8:  # 内服 3 settings x 2 dimensions + 注射 2 dimensions
            sys.exit(f"{month}: expected 8 workbooks, found {extracted}: the ZIP layout changed")
        print(f"{month}: extracted {extracted} workbooks to {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
