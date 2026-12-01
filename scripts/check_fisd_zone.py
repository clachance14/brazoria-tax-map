"""Check which built tax-zone contains the FISD-in-Brazoria centroid."""
import json
from shapely.geometry import shape, Point

fisd_center = Point(-95.224, 29.5155)
with open("output/tax_zones.geojson") as f:
    fc = json.load(f)
hits = []
for feat in fc["features"]:
    g = shape(feat["geometry"])
    if g.contains(fisd_center) or g.intersects(fisd_center):
        hits.append(feat["properties"])
print(f"Zones at FISD-in-Brazoria centroid: {len(hits)}")
for p in hits:
    print(f"  {p['zone_id']}  rate={p['total_rate']}  acres={p['area_acres']}")
    print(f"    codes: {p['entity_codes']}")
    print(f"    names: {p['entity_names']}")
