"""Locate the remaining no-ISD zones geographically to assess if they're rural slivers or real development."""
import json
from shapely.geometry import shape

with open("output/tax_zones.geojson") as f:
    fc = json.load(f)
isds = {"SAL","SAN","SBR","SCB","SDA","SDB","SPL","SSW","S12"}
print("No-ISD zones, geographic location:")
print(f"{'Zone':<6} {'Acres':>8}  Centroid                Codes")
for feat in fc["features"]:
    p = feat["properties"]
    codes = set(p["entity_codes"].split("|"))
    if codes & isds:
        continue
    g = shape(feat["geometry"])
    c = g.centroid
    zid = p["zone_id"]
    ac = p["area_acres"]
    cs = p["entity_codes"]
    print(f"{zid:<6} {ac:>8.1f}  ({c.y:.4f}, {c.x:.4f})  {cs}")
