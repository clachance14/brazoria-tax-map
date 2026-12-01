"""What's at the old Z0495 centroid in the rebuilt zones?"""
import json
from shapely.geometry import shape, Point

with open("output/tax_zones.geojson") as f:
    fc = json.load(f)

# Several probes near the original Z0495 area
probes = [
    ("OLD Z0495 centroid (NW Pearland)", -95.31168, 29.57654),
    ("Brazoria-side: lat 29.50544", -95.44468, 29.50544),
    ("Brazoria-side: lat 29.54396", -95.43416, 29.54396),
    ("Fort Bend side: lat 29.55596", -95.43277, 29.55596),
    ("Pearland city hall (downtown)", -95.286, 29.564),
    ("Pearland Shadow Creek", -95.395, 29.555),
]
for nm, lon, lat in probes:
    pt = Point(lon, lat)
    found = False
    for feat in fc["features"]:
        if shape(feat["geometry"]).contains(pt):
            p = feat["properties"]
            print(f"\n{nm} ({lat}, {lon})")
            print(f"  Zone: {p['zone_id']}")
            print(f"  Total rate: {p['total_rate']}  ({p['area_acres']} ac)")
            print(f"  Entities: {p['entity_codes']}")
            found = True
            break
    if not found:
        print(f"\n{nm} ({lat}, {lon}) → no zone (off the map / outside Brazoria)")
