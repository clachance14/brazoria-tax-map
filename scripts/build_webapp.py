"""Build the web app data bundle (docs/zones.json) for GitHub Pages / static hosting.

Optimizations vs inline heatmap.html:
  - Deduplicates entity names & rates into a single lookup dictionary (110 entities
    instead of repeating strings across 511 features).
  - Rounds WGS84 coordinates to 5 decimal places (~1.1 m precision, 5x finer than the
    20 ft geometry simplification tolerance).
  - Cuts payload from ~4.3 MB inline HTML to ~2.1 MB JSON (~458 KB gzipped over CDN),
    allowing index.html (~15 KB) to render immediately and fetch zones asynchronously.

Works either with geopandas (reading output/tax_zones.geojson) or pure Python stdlib
(extracting the already-simplified 20 ft geometry from output/heatmap.html).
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
ENTITIES_CSV = OUT / "taxing_entities.csv"
ZONES_OUT = DOCS / "zones.json"

SIMPLIFY_FT = 20
COORD_DECIMALS = 5


def load_rates() -> dict:
    out = {}
    with open(ENTITIES_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rate = float(r["rate_2025"]) if r["rate_2025"] else 0.0
            out[r["code"]] = {"name": r["name"], "rate": round(rate, 6)}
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

    raise RuntimeError(
        "Could not load simplified zones: install geopandas or ensure output/heatmap.html exists."
    )


def main():
    DOCS.mkdir(exist_ok=True)
    rates = load_rates()
    gj = load_simplified_geojson()

    entities_used = {}
    slim_features = []
    rate_min = float("inf")
    rate_max = float("-inf")

    for f in gj["features"]:
        p = f["properties"]
        total_rate = round(float(p["total_rate"]), 6)
        rate_min = min(rate_min, total_rate)
        rate_max = max(rate_max, total_rate)

        codes_str = p["entity_codes"]
        for c in codes_str.split("|"):
            if c not in entities_used:
                if c in rates:
                    entities_used[c] = rates[c]
                else:
                    entities_used[c] = {"name": c, "rate": 0.0}

        slim_features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": p["zone_id"],
                    "r": total_rate,
                    "a": round(float(p["area_acres"]), 2),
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
            "tax_year": 2025,
            "zone_count": len(slim_features),
            "rate_min": round(rate_min, 4),
            "rate_max": round(rate_max, 4),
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
    print(f"  Rate range: ${rate_min:.4f} – ${rate_max:.4f}")


if __name__ == "__main__":
    main()
