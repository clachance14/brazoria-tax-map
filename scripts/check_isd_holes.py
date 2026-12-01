"""Find Brazoria-county area not covered by any ISD polygon.

Loads all ISD polygons currently in data/gis/school_districts.geojson, dissolves
them, fetches the Brazoria County boundary from Census TIGER, and reports the
uncovered area + writes a GeoJSON of the gap polygons for inspection.
"""
import json
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"

WORK_CRS = "EPSG:2278"  # Texas South Central (ft)
WGS84 = "EPSG:4326"

BRAZORIA_FIPS = "48039"  # state 48 (TX), county 039 (Brazoria)


def fetch_brazoria_boundary():
    """Pull Brazoria County boundary from Census TIGERweb REST API."""
    url = (
        "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
        "MapServer/1/query"
    )
    params = {
        "where": f"GEOID='{BRAZORIA_FIPS}'",
        "outFields": "GEOID,NAME,STATE",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
    }
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    fc = r.json()
    feats = fc.get("features", [])
    if not feats:
        raise RuntimeError(f"No feature for GEOID {BRAZORIA_FIPS}")
    print(f"Fetched Brazoria boundary: {feats[0]['properties']}")
    geom = shape(feats[0]["geometry"])
    print(f"  area (deg²): {geom.area:.4f}")
    return geom


def main():
    # Brazoria county polygon
    cty_geom_wgs = fetch_brazoria_boundary()
    cty = gpd.GeoDataFrame({"name": ["Brazoria"]}, geometry=[cty_geom_wgs], crs=WGS84)
    cty = cty.to_crs(WORK_CRS)
    cty_area_acres = cty.geometry.area.iloc[0] / 43560
    print(f"\nBrazoria County area: {cty_area_acres:,.0f} acres ({cty_area_acres/640:.1f} sq mi)")

    # Load all ISD polygons currently in our data
    isd = gpd.read_file(GIS / "school_districts.geojson")
    print(f"\nISD features loaded: {len(isd)}")
    isd = isd.to_crs(WORK_CRS)
    isd["geometry"] = isd.geometry.buffer(0)
    isd_dissolved = isd.dissolve()
    isd_area_acres = isd_dissolved.geometry.area.iloc[0] / 43560
    print(f"Total ISD-covered area: {isd_area_acres:,.0f} acres ({isd_area_acres/640:.1f} sq mi)")

    # Compute gap = county - ISDs
    print("\nComputing gap = Brazoria County - all ISD polygons …")
    gap = cty.overlay(isd_dissolved, how="difference")
    gap_area_acres = gap.geometry.area.sum() / 43560
    print(f"\nUNCOVERED AREA: {gap_area_acres:,.0f} acres ({gap_area_acres/640:.2f} sq mi)")
    print(f"   = {100*gap_area_acres/cty_area_acres:.2f}% of county")

    # Per-ISD coverage
    print("\nPer-ISD coverage (after dissolve by Name):")
    by_name = isd.dissolve(by="Name", as_index=False)
    by_name["acres"] = (by_name.geometry.area / 43560).round(0)
    print(by_name[["Name", "acres"]].sort_values("acres", ascending=False).to_string(index=False))

    # Save the gap as GeoJSON for inspection
    if not gap.empty and gap_area_acres > 1:
        gap_wgs = gap.to_crs(WGS84)
        gap_path = GIS / "_isd_gap.geojson"
        gap_wgs.to_file(gap_path, driver="GeoJSON")
        print(f"\nWrote gap polygons → {gap_path}")
        # Centroid of the gap (in WGS84) as a sanity-check location
        centroid = gap_wgs.geometry.union_all().centroid
        print(f"Gap centroid: ({centroid.y:.5f}°N, {centroid.x:.5f}°W)")


if __name__ == "__main__":
    main()
