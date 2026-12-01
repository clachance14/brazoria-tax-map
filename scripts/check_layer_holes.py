"""For each tax-bearing layer, compute what fraction of Brazoria County is NOT
covered by that layer. Helps find systemic coverage holes that would cause some
zones to be missing entities they should have.

Skips layers where it's expected to NOT cover the whole county (city_limits =
only incorporated areas, mud = only district-served areas, hospital_districts =
only the two districts' areas, management_districts = only PMMD2's footprint).

Reports holes for layers that should cover (essentially) the whole county:
  - school_districts: every parcel is in some ISD
  - drainage_districts: most of Brazoria is in a drainage district
  - esd: by Texas law, ESDs can be tiled across unincorporated + opted-in areas
  - college_districts: Alvin + Brazosport should cover all of Brazoria
"""
import json
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"
WORK_CRS = "EPSG:2278"
WGS84 = "EPSG:4326"
BRAZORIA_FIPS = "48039"


def fetch_brazoria():
    url = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
           "MapServer/1/query")
    params = {"where": f"GEOID='{BRAZORIA_FIPS}'", "outFields": "GEOID,NAME",
              "returnGeometry": "true", "outSR": "4326", "f": "geojson"}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    return shape(r.json()["features"][0]["geometry"])


def main():
    cty = gpd.GeoDataFrame({"name": ["Brazoria"]}, geometry=[fetch_brazoria()], crs=WGS84).to_crs(WORK_CRS)
    cty_acres = cty.geometry.area.iloc[0] / 43560
    print(f"Brazoria County (TIGER): {cty_acres:,.0f} acres\n")

    layers_should_cover_all = ["school_districts", "esd", "college_districts", "drainage_districts"]
    layers_partial_ok = ["city_limits", "mud", "hospital_districts", "management_districts"]
    summary = []
    for layer in layers_should_cover_all + layers_partial_ok:
        gdf = gpd.read_file(GIS / f"{layer}.geojson")
        if gdf.crs is None:
            gdf = gdf.set_crs(WGS84)
        gdf = gdf.to_crs(WORK_CRS)
        gdf["geometry"] = gdf.geometry.buffer(0)
        dis = gdf.dissolve()
        cov_acres = dis.geometry.area.iloc[0] / 43560
        # Difference = county - layer (clipped to county)
        gap = cty.overlay(dis, how="difference")
        gap_acres = gap.geometry.area.sum() / 43560 if not gap.empty else 0
        summary.append((layer, len(gdf), cov_acres, gap_acres, layer in layers_should_cover_all))
        flag = "  ⚠ HOLES" if (layer in layers_should_cover_all and gap_acres > 200) else ""
        print(f"  {layer:<22}  features={len(gdf):>4}  covered={cov_acres:>11,.0f} ac  "
              f"gap_in_county={gap_acres:>10,.0f} ac{flag}")

    # Save the "should-cover-all" gaps for visual inspection
    print("\nSaving gap polygons for layers that should cover all of Brazoria…")
    for layer, _, _, gap_acres, _ in summary:
        if layer not in layers_should_cover_all or gap_acres < 200:
            continue
        gdf = gpd.read_file(GIS / f"{layer}.geojson")
        if gdf.crs is None:
            gdf = gdf.set_crs(WGS84)
        gdf = gdf.to_crs(WORK_CRS)
        gdf["geometry"] = gdf.geometry.buffer(0)
        dis = gdf.dissolve()
        gap = cty.overlay(dis, how="difference")
        gap_wgs = gap.to_crs(WGS84)
        gap_path = GIS / f"_gap_{layer}.geojson"
        gap_wgs.to_file(gap_path, driver="GeoJSON")
        # Quick centroid for sanity
        cen = gap_wgs.geometry.union_all().centroid
        print(f"  {layer}: {gap_acres:,.0f} ac gap, centroid ({cen.y:.4f}°N, {cen.x:.4f}°W) → {gap_path.name}")


if __name__ == "__main__":
    main()
