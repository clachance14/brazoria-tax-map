"""Replace the stub Friendswood ISD polygon in school_districts.geojson with the
authoritative TIGER boundary, clipped to Brazoria County, and subtract the
FISD area from any other ISD polygons that over-claim it (Pearland ISD, Alvin
ISD).

Inputs:
  data/gis/_fisd_tiger.geojson   — full FISD from TIGERweb (already fetched)
  data/gis/school_districts.geojson — current BCAD layer (FISD is a stub dot)

Output:
  data/gis/school_districts.geojson — overwritten with corrected FISD + clipped neighbors
  data/gis/school_districts.geojson.pre_fisd_fix.bak — backup
"""
import json
import shutil
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"

WORK_CRS = "EPSG:2278"
WGS84 = "EPSG:4326"
BRAZORIA_FIPS = "48039"


def fetch_brazoria():
    url = (
        "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
        "MapServer/1/query"
    )
    params = {
        "where": f"GEOID='{BRAZORIA_FIPS}'",
        "outFields": "GEOID,NAME",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
    }
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    fc = r.json()
    return shape(fc["features"][0]["geometry"])


def main():
    sd_path = GIS / "school_districts.geojson"
    bak_path = GIS / "school_districts.geojson.pre_fisd_fix.bak"
    if not bak_path.exists():
        shutil.copy(sd_path, bak_path)
        print(f"Backup → {bak_path}")
    else:
        print(f"Backup already exists: {bak_path}")

    # Load TIGER FISD (full district, mostly Galveston/Harris)
    with open(GIS / "_fisd_tiger.geojson") as f:
        fisd_fc = json.load(f)
    fisd_full_geom = shape(fisd_fc["features"][0]["geometry"])
    print(f"FISD (full): valid={fisd_full_geom.is_valid}, bounds={fisd_full_geom.bounds}")

    # Brazoria County boundary
    brazoria_geom = fetch_brazoria()
    print(f"Brazoria boundary fetched: valid={brazoria_geom.is_valid}")

    # Clip FISD to Brazoria
    fisd_in_brazoria = fisd_full_geom.intersection(brazoria_geom.buffer(0))
    if fisd_in_brazoria.is_empty:
        raise RuntimeError("FISD-in-Brazoria intersection is empty!")
    # Compute area for sanity check
    fisd_gdf = gpd.GeoDataFrame({"name": ["FISD"]}, geometry=[fisd_in_brazoria], crs=WGS84)
    fisd_acres = fisd_gdf.to_crs(WORK_CRS).geometry.area.iloc[0] / 43560
    print(f"FISD ∩ Brazoria area: {fisd_acres:,.0f} acres ({fisd_acres/640:.2f} sq mi)")

    # Now load current school_districts
    with open(sd_path) as f:
        sd_fc = json.load(f)
    print(f"School districts loaded: {len(sd_fc['features'])} features")

    # 1) Replace the FISD stub with the real polygon
    fisd_replaced = False
    new_features = []
    for feat in sd_fc["features"]:
        if feat["properties"].get("Name") == "Friendswood ISD":
            old_pts = sum(len(r) for r in feat["geometry"]["coordinates"]) \
                if feat["geometry"]["type"] == "Polygon" else 0
            new_geom = mapping(fisd_in_brazoria)
            new_pts = (sum(len(r) for r in new_geom["coordinates"]) if new_geom["type"] == "Polygon"
                       else sum(len(r) for poly in new_geom["coordinates"] for r in poly))
            print(f"  Replacing FISD stub ({old_pts} pts) with TIGER polygon ({new_pts} pts)")
            new_feat = dict(feat)
            new_feat["geometry"] = new_geom
            # Update area field for convenience
            new_feat["properties"] = dict(feat["properties"])
            new_features.append(new_feat)
            fisd_replaced = True
        else:
            new_features.append(feat)
    if not fisd_replaced:
        raise RuntimeError("Could not find Friendswood ISD feature to replace!")

    # 2) Subtract FISD area from any overlapping ISD polygons (likely PISD, AISD)
    print("\nChecking for ISD polygons that overlap the FISD-in-Brazoria area …")
    overlap_targets = ["Pearland ISD", "Alvin ISD"]
    fisd_geom_for_diff = fisd_in_brazoria.buffer(0)
    for i, feat in enumerate(new_features):
        nm = feat["properties"].get("Name")
        if nm not in overlap_targets:
            continue
        old_geom = shape(feat["geometry"]).buffer(0)
        if not old_geom.intersects(fisd_geom_for_diff):
            continue
        overlap_geom = old_geom.intersection(fisd_geom_for_diff)
        if overlap_geom.is_empty:
            continue
        ov_acres = gpd.GeoSeries([overlap_geom], crs=WGS84).to_crs(WORK_CRS).area.iloc[0] / 43560
        if ov_acres < 1:
            continue
        print(f"  {nm}: overlaps FISD by {ov_acres:,.0f} acres → subtracting")
        new_geom = old_geom.difference(fisd_geom_for_diff)
        if new_geom.is_empty:
            print(f"    WARNING: {nm} would be empty after subtraction; skipping diff.")
            continue
        feat["geometry"] = mapping(new_geom)
        new_features[i] = feat

    sd_fc["features"] = new_features

    # Write back
    with open(sd_path, "w") as f:
        json.dump(sd_fc, f)
    print(f"\nWrote updated → {sd_path}")
    print(f"Features: {len(new_features)}")


if __name__ == "__main__":
    main()
