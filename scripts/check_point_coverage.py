"""For a few sample points, list which polygons in each layer cover them.
Helps diagnose whether a 'missing entity' in a built zone is a data gap or
the entity legitimately doesn't apply.
"""
import json
from pathlib import Path

from shapely.geometry import shape, Point

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"

LAYERS = ["school_districts", "city_limits", "mud", "college_districts",
          "drainage_districts", "esd", "hospital_districts", "management_districts"]

# Test points: (description, lon, lat)
PROBES = [
    ("FISD-in-Brazoria centroid (S of Clear Creek, in Pearland)", -95.224, 29.5155),
    ("Pearland city center (Brazoria side)", -95.286, 29.564),
    ("Pearland Shadow Creek Ranch (FM 521 corridor)", -95.395, 29.555),
    ("Manvel city center", -95.357, 29.476),
    ("Iowa Colony center", -95.435, 29.413),
    ("Alvin city center", -95.243, 29.423),
    ("Angleton city center", -95.432, 29.169),
    ("West Columbia center", -95.652, 29.143),
    ("Damon (rural west)", -95.748, 29.290),
    ("Lake Jackson center", -95.444, 29.034),
    ("Freeport center", -95.359, 28.953),
    ("Brazoria county SW rural", -95.7, 29.05),
]

# Get the human-readable name for each polygon
NAME_FIELD = {"drainage_districts": "NAME"}


def main():
    layer_data = {}
    for layer in LAYERS:
        with open(GIS / f"{layer}.geojson") as f:
            fc = json.load(f)
        nf = NAME_FIELD.get(layer, "Name")
        feats = []
        for feat in fc["features"]:
            try:
                g = shape(feat["geometry"]).buffer(0)
            except Exception:
                continue
            feats.append((feat["properties"].get(nf), g))
        layer_data[layer] = feats
        print(f"  loaded {layer}: {len(feats)} features")

    print()
    for desc, lon, lat in PROBES:
        pt = Point(lon, lat)
        print(f"\n=== {desc}  ({lat:.4f}°N, {lon:.4f}°W) ===")
        for layer in LAYERS:
            hits = sorted({nm for nm, g in layer_data[layer] if g.contains(pt)})
            if hits:
                print(f"  {layer:<22} → {', '.join(hits)}")
            else:
                print(f"  {layer:<22} → (none)")


if __name__ == "__main__":
    main()
