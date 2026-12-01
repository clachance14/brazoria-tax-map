"""Inspect zone Z0495: where is it, and why does it have no ISD?"""
import json
from shapely.geometry import shape, Point

with open("output/tax_zones.geojson") as f:
    fc = json.load(f)
target = next(f for f in fc["features"] if f["properties"]["zone_id"] == "Z0495")
g = shape(target["geometry"])
print(f"Zone Z0495: type={g.geom_type}")
print(f"  bounds (W,S,E,N): {g.bounds}")
print(f"  centroid: {g.centroid.y:.5f}°N, {g.centroid.x:.5f}°W")
print(f"  area_acres: {target['properties']['area_acres']}")
print(f"  entity_codes: {target['properties']['entity_codes']}")

# Pick a few sample points inside Z0495 and check coverage in each layer
import random
random.seed(0)
pts = []
if g.geom_type == "MultiPolygon":
    parts = list(g.geoms)
else:
    parts = [g]
for part in parts[:5]:
    pts.append(part.centroid)
print(f"\n{len(pts)} sample points (centroids of largest sub-polygons):")
for p in pts:
    print(f"  ({p.y:.5f}, {p.x:.5f})")

# Now check those points against each GIS layer
LAYERS = ["school_districts", "city_limits", "mud", "college_districts",
          "drainage_districts", "esd", "hospital_districts", "management_districts"]
NAME_FIELD = {"drainage_districts": "NAME"}

layer_data = {}
for layer in LAYERS:
    with open(f"data/gis/{layer}.geojson") as f:
        lfc = json.load(f)
    nf = NAME_FIELD.get(layer, "Name")
    feats = []
    for feat in lfc["features"]:
        try:
            geom = shape(feat["geometry"]).buffer(0)
        except Exception:
            continue
        feats.append((feat["properties"].get(nf), geom))
    layer_data[layer] = feats

print("\nFor each sample point, what each layer says it's in:")
for p in pts:
    print(f"\n  point ({p.y:.5f}, {p.x:.5f}):")
    for layer in LAYERS:
        hits = sorted({nm for nm, geom in layer_data[layer] if geom.contains(p)})
        print(f"    {layer:<22} → {', '.join(hits) if hits else '(none)'}")
