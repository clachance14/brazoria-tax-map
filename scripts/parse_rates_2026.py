"""Extract 2026–27 (Tax Year 2026 / FY 2027) adopted tax rates for all 110 Brazoria County entities.

Primary source:
  BCAD 2026 Certified Totals (As of Supplement 3, 10/30/2026):
  https://brazoriacad.org/wp-content/uploads/2026/11/2026-Supp-3-TotalsReport.pdf

Cross-checked / supplemented against official adoption orders where external collectors
or late line-items differed on the Oct 30 Supplement 3 snapshot:
  - RDB (Special Road & Bridge): 0.042068 per Commissioners Court order (2026-09-22) and
    Brazoria County Tax Office Section 26.16 Truth in Taxation Summary (GBC 0.260463 +
    RDB 0.042068 = 0.302531 total county rate).
  - M100 (Sedona Lakes MUD #01): 1.125000 per District 2026 Tax Rate Order (slmud1.org).
  - M88 (Brazoria County MUD #88): 1.500000 (collected externally by Utility Tax Service;
    BCAD Supp-3 listed 0.000000 placeholder).

Outputs:
  output/taxing_entities_2026.csv — side-by-side 2025 & 2026–27 entity rates and deltas
  output/tax_zones_2026.csv       — all 511 tax zones with 2025 rate, 2026–27 rate, and delta
"""
import csv
import re
import urllib.request
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
OUT = ROOT / "output"

SUPP3_URL = "https://brazoriacad.org/wp-content/uploads/2026/11/2026-Supp-3-TotalsReport.pdf"
SUPP3_PDF = DATA / "2026-Supp-3-TotalsReport.pdf"

ENTITIES_2025_CSV = OUT / "taxing_entities.csv"
ZONES_2025_CSV = OUT / "tax_zones.csv"
ENTITIES_2026_CSV = OUT / "taxing_entities_2026.csv"
ZONES_2026_CSV = OUT / "tax_zones_2026.csv"

# Verified official 2026 adopted rates where BCAD's Oct 30 Supp-3 report lagged external collectors
OFFICIAL_OVERRIDES = {
    "RDB": (0.042068, "Commissioners Court 2026-09-22 & Truth-in-Taxation Summary (GBC+RDB=0.302531)"),
    "M100": (1.125000, "Sedona Lakes MUD #1 2026 Tax Rate Order (slmud1.org)"),
    "M88": (1.500000, "Utility Tax Service external collector (active Maple View district)"),
}


def ensure_pdf():
    if SUPP3_PDF.exists():
        return
    print(f"Downloading {SUPP3_URL} …")
    DATA.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(SUPP3_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        SUPP3_PDF.write_bytes(r.read())


def extract_supp3_rates() -> dict:
    ensure_pdf()
    doc = fitz.open(SUPP3_PDF)
    found = {}
    for page in doc:
        txt = page.get_text()
        hm = re.search(r"2026\s+[^\n]+\n([A-Z0-9]+)\s*-\s*([^\n]+)", txt)
        if not hm:
            continue
        code = hm.group(1).strip()
        if code in found:
            continue  # First page for each code is ARB Approved Totals (carries the rate)

        tm = re.search(r"\nTax Rate\n([\d.]+)\n", txt)
        split_m = re.findall(r"\*\s*\(([\d.]+)\s*/\s*100\)", txt)

        if tm:
            rate = round(float(tm.group(1)), 6)
        elif len(split_m) == 2 and "MNO TAX RATE" in txt and "INS TAX" in txt:
            rate = round(float(split_m[0]) + float(split_m[1]), 6)
        elif len(split_m) >= 1:
            rate = round(float(split_m[0]), 6)
        else:
            continue

        found[code] = rate
    return found


def main():
    supp3 = extract_supp3_rates()

    with open(ENTITIES_2025_CSV, encoding="utf-8") as f:
        rows_2025 = list(csv.DictReader(f))

    entity_out = []
    rates_2026_by_code = {}

    for r in rows_2025:
        code = r["code"]
        r25 = round(float(r["rate_2025"]), 6) if r["rate_2025"] else 0.0

        if code in OFFICIAL_OVERRIDES:
            r26, source = OFFICIAL_OVERRIDES[code]
        elif code in supp3:
            r26 = supp3[code]
            source = "BCAD 2026 Certified Totals (Supp 3, 2026-10-30)"
        else:
            raise KeyError(f"Missing 2026 rate for entity code {code}")

        r26 = round(r26, 6)
        delta = round(r26 - r25, 6)
        rates_2026_by_code[code] = r26

        entity_out.append(
            {
                "code": code,
                "name": r["name"],
                "rate_2025": f"{r25:.6f}" if r["rate_2025"] else "",
                "rate_2026": f"{r26:.6f}" if (r["rate_2025"] or r26 > 0) else "",
                "delta_2025_2026": f"{delta:+.6f}",
                "source_2026": source,
                "exemptions_raw": r["exemptions_raw"],
            }
        )

    with open(ENTITIES_2026_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "code",
                "name",
                "rate_2025",
                "rate_2026",
                "delta_2025_2026",
                "source_2026",
                "exemptions_raw",
            ],
        )
        w.writeheader()
        w.writerows(entity_out)

    lowered = sum(1 for e in entity_out if float(e["delta_2025_2026"]) < -1e-7)
    raised = sum(1 for e in entity_out if float(e["delta_2025_2026"]) > 1e-7)
    same = len(entity_out) - lowered - raised
    print(f"Wrote {ENTITIES_2026_CSV} ({len(entity_out)} entities)")
    print(f"  Entity changes: {lowered} lowered, {raised} raised, {same} unchanged")

    # Compute 2026–27 zone totals across all 511 zones
    with open(ZONES_2025_CSV, encoding="utf-8") as f:
        zones_in = list(csv.DictReader(f))

    zones_out = []
    for z in zones_in:
        codes = z["entity_codes"].split("|")
        r25 = round(float(z["total_rate"]), 6)
        r26 = round(sum(rates_2026_by_code.get(c, 0.0) for c in codes), 6)
        delta = round(r26 - r25, 6)
        zones_out.append(
            {
                "zone_id": z["zone_id"],
                "rate_2025": f"{r25:.6f}",
                "rate_2026": f"{r26:.6f}",
                "rate_delta": f"{delta:+.6f}",
                "entity_count": z["entity_count"],
                "entity_codes": z["entity_codes"],
                "entity_names": z["entity_names"],
                "area_acres": z["area_acres"],
            }
        )

    with open(ZONES_2026_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "zone_id",
                "rate_2025",
                "rate_2026",
                "rate_delta",
                "entity_count",
                "entity_codes",
                "entity_names",
                "area_acres",
            ],
        )
        w.writeheader()
        w.writerows(zones_out)

    r26_vals = [float(z["rate_2026"]) for z in zones_out]
    d_vals = [float(z["rate_delta"]) for z in zones_out]
    z_down = sum(1 for d in d_vals if d < -1e-7)
    z_up = sum(1 for d in d_vals if d > 1e-7)
    z_flat = len(d_vals) - z_down - z_up
    print(f"Wrote {ZONES_2026_CSV} ({len(zones_out)} zones)")
    print(f"  2026–27 zone rate range: ${min(r26_vals):.4f} – ${max(r26_vals):.4f}")
    print(f"  Zone YoY delta range:    {min(d_vals):+.4f} – {max(d_vals):+.4f} ({z_down} down, {z_up} up, {z_flat} flat)")


if __name__ == "__main__":
    main()
