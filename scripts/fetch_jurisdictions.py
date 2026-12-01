"""Fetch each taxing-jurisdiction layer from the Brazoria County ArcGIS REST service.

Saves one GeoJSON per layer to data/gis/. Handles paging via objectId offsets,
since the service has resultRecordCount=2000 but some layers (MUDs, Cities)
may exceed that.
"""
import json
from pathlib import Path
import time

import requests

BASE = "https://maps.brazoriacountytx.gov/arcgis/rest/services/general/Taxing_Entities/MapServer"
OUT_DIR = Path(__file__).parent.parent / "data" / "gis"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Sublayer IDs we care about for tax-rate computation. Skip city ETJ, wards,
# limited-purpose annex, service center, and ETJ overlap (none are tax-bearing).
LAYERS = {
    1: "city_limits",
    4: "college_districts",
    5: "drainage_districts",
    6: "esd",
    7: "management_districts",
    8: "hospital_districts",
    9: "mud",
    10: "navigation_districts",
    11: "school_districts",
}


def fetch_layer(layer_id: int, name: str) -> dict:
    """Fetch all features from one layer as a GeoJSON FeatureCollection."""
    all_features = []
    object_id_field = "OBJECTID"
    offset = 0
    page = 1
    while True:
        params = {
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": "4326",  # WGS84
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": 2000,
            "orderByFields": object_id_field,
        }
        url = f"{BASE}/{layer_id}/query"
        r = requests.get(url, params=params, timeout=120)
        r.raise_for_status()
        gj = r.json()
        feats = gj.get("features", [])
        print(f"  layer {layer_id} ({name}) page {page}: {len(feats)} features")
        if not feats:
            break
        all_features.extend(feats)
        # If service returned < page size, we're done.
        if len(feats) < 2000:
            break
        offset += len(feats)
        page += 1
        time.sleep(0.2)  # be polite
    return {"type": "FeatureCollection", "features": all_features}


def main():
    summary = {}
    for layer_id, name in LAYERS.items():
        print(f"Fetching layer {layer_id}: {name}")
        fc = fetch_layer(layer_id, name)
        out_path = OUT_DIR / f"{name}.geojson"
        with open(out_path, "w") as f:
            json.dump(fc, f)
        # Sample the first feature's properties.
        sample_props = {}
        if fc["features"]:
            sample_props = fc["features"][0]["properties"]
        summary[name] = {
            "count": len(fc["features"]),
            "sample_props": sample_props,
            "path": str(out_path),
        }
        print(f"  → wrote {len(fc['features'])} features to {out_path}")
        print(f"  sample props: {list(sample_props.keys())}")

    with open(OUT_DIR / "_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print("\nDone. Summary at", OUT_DIR / "_summary.json")


if __name__ == "__main__":
    main()
