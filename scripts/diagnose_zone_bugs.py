"""Find every Brazoria zone that is either:
  A) Partially or fully outside Brazoria County (per TIGER), or
  B) Missing an ISD assignment.

Reports total affected acreage and the worst offenders.
"""
import json
import requests
from pathlib import Path

import geopandas as gpd
from shapely.geometry import shape

ROOT = Path(__file__).parent.parent
WORK_CRS = "EPSG:2278"
WGS84 = "EPSG:4326"

ISD_CODES = {"SAL", "SAN", "SBR", "SCB", "SDA", "SDB", "SPL", "SSW", "S12"}


def fetch_brazoria():
    url = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
           "MapServer/1/query")
    params = {"where": "GEOID='48039'", "outFields": "GEOID,NAME",
              "returnGeometry": "true", "outSR": "4326", "f": "geojson"}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    return shape(r.json()["features"][0]["geometry"])


def main():
    print("Loading tax_zones.geojson and TIGER Brazoria boundary…")
    zones = gpd.read_file(ROOT / "output" / "tax_zones.geojson")
    if zones.crs is None:
        zones = zones.set_crs(WGS84)
    cty_geom = fetch_brazoria()
    cty = gpd.GeoDataFrame({"x":[1]}, geometry=[cty_geom], crs=WGS84)
    cty_proj = cty.to_crs(WORK_CRS)

    # Reproject zones for accurate area math
    zones_proj = zones.to_crs(WORK_CRS)
    zones_proj["geometry"] = zones_proj.geometry.buffer(0)
    zones_proj["acres"] = zones_proj.geometry.area / 43560

    # === Part A: zones extending past Brazoria boundary ===
    print("\n=== Zones extending past TIGER Brazoria boundary ===")
    cty_geom_proj = cty_proj.geometry.iloc[0]
    out_of_county_acres = []
    for idx, row in zones_proj.iterrows():
        zg = row.geometry
        if zg.is_empty or not zg.is_valid:
            continue
        outside = zg.difference(cty_geom_proj)
        if outside.is_empty:
            continue
        out_acres = outside.area / 43560
        if out_acres < 1:  # ignore tiny boundary fuzz
            continue
        in_acres = (zg.area - outside.area) / 43560
        out_of_county_acres.append({
            "zone_id": row["zone_id"],
            "total_rate": row["total_rate"],
            "entity_codes": row["entity_codes"],
            "total_acres": round(row.acres, 1),
            "in_brazoria_acres": round(in_acres, 1),
            "out_of_county_acres": round(out_acres, 1),
        })

    out_of_county_acres.sort(key=lambda r: -r["out_of_county_acres"])
    total_oc = sum(r["out_of_county_acres"] for r in out_of_county_acres)
    print(f"  {len(out_of_county_acres)} zones cross the county line, totaling "
          f"{total_oc:,.0f} acres OUTSIDE Brazoria")
    print(f"  Top 15 offenders:")
    print(f"  {'Zone':<6} {'Rate':>9} {'Total ac':>10} {'OutCty ac':>11}  Entities")
    for r in out_of_county_acres[:15]:
        print(f"  {r['zone_id']:<6} {r['total_rate']:>9.4f} "
              f"{r['total_acres']:>10.1f} {r['out_of_county_acres']:>11.1f}  {r['entity_codes']}")

    # === Part B: zones missing an ISD ===
    print("\n=== Zones with NO school district in their entity list ===")
    no_isd = []
    for idx, row in zones_proj.iterrows():
        codes = set(row["entity_codes"].split("|"))
        if codes & ISD_CODES:
            continue
        # Check how much is actually IN Brazoria
        in_brazoria = row.geometry.intersection(cty_geom_proj)
        in_acres = in_brazoria.area / 43560 if not in_brazoria.is_empty else 0
        if in_acres < 1:
            continue
        no_isd.append({
            "zone_id": row["zone_id"],
            "total_rate": row["total_rate"],
            "entity_codes": row["entity_codes"],
            "in_brazoria_acres": round(in_acres, 1),
            "total_acres": round(row.acres, 1),
        })
    no_isd.sort(key=lambda r: -r["in_brazoria_acres"])
    total_no_isd = sum(r["in_brazoria_acres"] for r in no_isd)
    print(f"  {len(no_isd)} Brazoria zones missing an ISD, totaling "
          f"{total_no_isd:,.0f} acres in Brazoria")
    if no_isd:
        print(f"  {'Zone':<6} {'Rate':>9} {'BrzAc':>10}  Entities")
        for r in no_isd[:25]:
            print(f"  {r['zone_id']:<6} {r['total_rate']:>9.4f} "
                  f"{r['in_brazoria_acres']:>10.1f}  {r['entity_codes']}")

    # Save out-of-county portions for inspection
    if out_of_county_acres:
        oc_geoms = []
        for r in out_of_county_acres:
            zg = zones_proj[zones_proj["zone_id"] == r["zone_id"]].geometry.iloc[0]
            oc_geoms.append(zg.difference(cty_geom_proj))
        gdf = gpd.GeoDataFrame(out_of_county_acres, geometry=oc_geoms, crs=WORK_CRS).to_crs(WGS84)
        out = ROOT / "data" / "gis" / "_zones_out_of_county.geojson"
        gdf.to_file(out, driver="GeoJSON")
        print(f"\nWrote out-of-county portions → {out}")


if __name__ == "__main__":
    main()
