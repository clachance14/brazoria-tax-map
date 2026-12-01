"""Build the multi-year web app data bundle (docs/zones.json) for GitHub Pages / static hosting.

Includes both:
  - 2025 Adopted Tax Rates (BCAD Nov 2025 rate sheet)
  - 2026–27 Adopted Tax Rates (Tax Year 2026 / FY 2027 bills due Jan 2027; BCAD Certified
    Totals Supplement 3 + Truth-in-Taxation adoption orders)
  - Precomputed zone totals for instant (<5 ms) client-side switching across
    2026–27 Current, 2025 Prior, and YoY Rate Change (Δ) layers.
"""
import csv
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "output"
DOCS = ROOT / "docs"

GJ_IN = OUT / "tax_zones.geojson"
HTML_IN = OUT / "heatmap.html"
ZONES_JSON_EXISTING = DOCS / "zones.json"
ENTITIES_2026_CSV = OUT / "taxing_entities_2026.csv"
ZONES_OUT = DOCS / "zones.json"

SIMPLIFY_FT = 20
COORD_DECIMALS = 5


def load_entities() -> dict:
    out = {}
    with open(ENTITIES_2026_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r25 = float(r["rate_2025"]) if r["rate_2025"] else 0.0
            r26 = float(r["rate_2026"]) if r["rate_2026"] else 0.0
            out[r["code"]] = {
                "name": r["name"],
                "r25": round(r25, 6),
                "r26": round(r26, 6),
            }
    return out


def round_coords(coords):
    if not coords:
        return coords
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], COORD_DECIMALS), round(coords[1], COORD_DECIMALS)]
    return [round_coords(c) for c in coords]


def load_simplified_geojson() -> dict:
    try:
        import geopandas as gpd

        if GJ_IN.exists():
            print("Simplifying output/tax_zones.geojson with geopandas…")
            gdf = gpd.read_file(GJ_IN).to_crs("EPSG:2278")
            gdf["geometry"] = gdf.geometry.simplify(SIMPLIFY_FT, preserve_topology=True)
            gdf = gdf.to_crs("EPSG:4326")
            return json.loads(gdf.to_json())
    except ImportError:
        pass

    if HTML_IN.exists():
        print("Extracting pre-simplified geometry from output/heatmap.html…")
        html = HTML_IN.read_text(encoding="utf-8")
        m = re.search(r"const ZONES = (\{.*?\});\s*\n", html)
        if m:
            return json.loads(m.group(1))

    if ZONES_JSON_EXISTING.exists():
        print("Reusing pre-simplified geometry from docs/zones.json…")
        existing = json.loads(ZONES_JSON_EXISTING.read_text(encoding="utf-8"))
        return existing["zones"]

    raise RuntimeError("Could not load simplified zones geometry.")


def main():
    DOCS.mkdir(exist_ok=True)
    entities = load_entities()
    gj = load_simplified_geojson()

    entities_used = {}
    slim_features = []

    r25_vals = []
    r26_vals = []
    deltas = []

    for f in gj["features"]:
        p = f["properties"]
        zone_id = p.get("zone_id") or p.get("id")
        area = round(float(p.get("area_acres") if "area_acres" in p else p.get("a")), 2)
        codes_str = p.get("entity_codes") or p.get("c")
        codes = codes_str.split("|")

        for c in codes:
            if c not in entities_used:
                entities_used[c] = entities.get(c, {"name": c, "r25": 0.0, "r26": 0.0})

        r25 = round(sum(entities_used[c]["r25"] for c in codes), 6)
        r26 = round(sum(entities_used[c]["r26"] for c in codes), 6)
        delta = round(r26 - r25, 6)

        r25_vals.append(r25)
        r26_vals.append(r26)
        deltas.append(delta)

        slim_features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": zone_id,
                    "r25": r25,
                    "r26": r26,
                    "a": area,
                    "c": codes_str,
                },
                "geometry": {
                    "type": f["geometry"]["type"],
                    "coordinates": round_coords(f["geometry"]["coordinates"]),
                },
            }
        )

    bundle = {
        "meta": {
            "zone_count": len(slim_features),
            "rate_min_2025": round(min(r25_vals), 4),
            "rate_max_2025": round(max(r25_vals), 4),
            "rate_min_2026": round(min(r26_vals), 4),
            "rate_max_2026": round(max(r26_vals), 4),
            "delta_min": round(min(deltas), 4),
            "delta_max": round(max(deltas), 4),
            "zones_down": sum(1 for d in deltas if d < -1e-7),
            "zones_up": sum(1 for d in deltas if d > 1e-7),
        },
        "entities": entities_used,
        "zones": {
            "type": "FeatureCollection",
            "features": slim_features,
        },
    }

    payload = json.dumps(bundle, separators=(",", ":"))
    ZONES_OUT.write_text(payload, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")

    raw_kb = len(payload.encode("utf-8")) / 1024
    gz_kb = len(gzip.compress(payload.encode("utf-8"), compresslevel=9)) / 1024
    print(f"Wrote {ZONES_OUT} ({len(slim_features)} zones)")
    print(f"  Raw size: {raw_kb:.1f} KB  |  Gzipped transfer size: {gz_kb:.1f} KB")
    print(f"  2025 range:    ${min(r25_vals):.4f} – ${max(r25_vals):.4f}")
    print(f"  2026–27 range: ${min(r26_vals):.4f} – ${max(r26_vals):.4f}")
    print(f"  Delta range:   {min(deltas):+.4f} – {max(deltas):+.4f}")


if __name__ == "__main__":
    main()
