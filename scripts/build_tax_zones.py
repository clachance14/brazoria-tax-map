"""Stack all taxing-jurisdiction polygons → unique "tax zones".

Each output polygon represents a unique combination of overlapping entities.
For each zone we record:
  - the list of entity codes that contain it
  - the human-readable entity names
  - the sum of all entity rates → total effective rate

Countywide entities (GBC, RDB) are added to every zone since they apply to every
parcel in Brazoria County.

Inputs:
  data/gis/*.geojson           — per-layer polygons
  data/crosswalk.csv           — polygon-name → rate-code map (with rates)

Outputs:
  output/tax_zones.geojson     — WGS84 polygons with attributes
  output/tax_zones.csv         — same attributes minus geometry
"""
import csv
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import shape
from shapely.ops import unary_union

BRAZORIA_FIPS = "48039"


def fetch_brazoria_boundary(crs):
    """Fetch Brazoria County polygon from TIGERweb and return in the given CRS."""
    url = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
           "MapServer/1/query")
    params = {"where": f"GEOID='{BRAZORIA_FIPS}'", "outFields": "GEOID,NAME",
              "returnGeometry": "true", "outSR": "4326", "f": "geojson"}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    geom = shape(r.json()["features"][0]["geometry"])
    gdf = gpd.GeoDataFrame({"name": ["Brazoria"]}, geometry=[geom], crs="EPSG:4326")
    return gdf.to_crs(crs)

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

WORK_CRS = "EPSG:2278"   # Texas South Central (ft) — accurate areas in Brazoria
WGS84 = "EPSG:4326"

LAYERS = [
    "school_districts",
    "city_limits",
    "mud",
    "college_districts",
    "drainage_districts",
    "esd",
    "hospital_districts",
    "management_districts",
]


def load_crosswalk():
    cw = pd.read_csv(ROOT / "data" / "crosswalk.csv")
    cw = cw[cw["code"].notna() & (cw["code"] != "")]
    return cw


def load_rates():
    """Returns {code: (name, rate)}."""
    out = {}
    with open(OUT / "taxing_entities.csv") as f:
        for r in csv.DictReader(f):
            rate = float(r["rate_2025"]) if r["rate_2025"] else 0.0
            out[r["code"]] = (r["name"], rate)
    return out


def load_layer_dissolved(layer: str, crosswalk: pd.DataFrame) -> gpd.GeoDataFrame:
    """Load a layer's GeoJSON, attach matched code, dissolve by code."""
    path = GIS / f"{layer}.geojson"
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs(WGS84)

    # Build name → code map from crosswalk (for this layer).
    cw_layer = crosswalk[crosswalk["layer"] == layer]
    name_to_code = dict(zip(cw_layer["polygon_name"], cw_layer["code"]))

    name_field = "NAME" if layer == "drainage_districts" else "Name"
    gdf["code"] = gdf[name_field].map(name_to_code)
    gdf = gdf[gdf["code"].notna()].copy()

    # Keep only what we need; project; fix invalid geom.
    gdf = gdf[["code", "geometry"]].to_crs(WORK_CRS)
    gdf["geometry"] = gdf.geometry.buffer(0)  # fix self-intersections
    gdf = gdf.dissolve(by="code", as_index=False)

    # Prefix the code with a layer tag so a 'mud' col never collides with a 'city' col.
    short = {
        "school_districts": "isd",
        "city_limits": "city",
        "mud": "mud",
        "college_districts": "col",
        "drainage_districts": "drn",
        "esd": "esd",
        "hospital_districts": "hosp",
        "management_districts": "mgmt",
    }[layer]
    gdf = gdf.rename(columns={"code": short})
    return gdf, short


def main():
    crosswalk = load_crosswalk()
    rates = load_rates()

    # Fetch the authoritative Brazoria county boundary (TIGER) so we can clip
    # every input layer to it. BCAD's polygons routinely extend past the county
    # line (e.g. City of Pearland into Fort Bend) and their GIS doesn't always
    # tile the county; clipping here keeps the heatmap honest.
    print(f"Fetching TIGER Brazoria County boundary…")
    brazoria = fetch_brazoria_boundary(WORK_CRS)
    brazoria_geom = brazoria.geometry.iloc[0].buffer(0)
    print(f"  Brazoria area: {brazoria_geom.area / 43560:,.0f} acres")

    # Load + dissolve each layer.
    print("Loading and dissolving layers (in EPSG:2278)…")
    layer_gdfs = []
    for layer in LAYERS:
        gdf, col = load_layer_dissolved(layer, crosswalk)
        # Clip every polygon to the county boundary. Anything past the line
        # belongs to the neighboring county's CAD, not BCAD.
        before_acres = gdf.geometry.area.sum() / 43560
        gdf["geometry"] = gdf.geometry.intersection(brazoria_geom)
        gdf = gdf[~gdf.geometry.is_empty].copy()
        gdf["geometry"] = gdf.geometry.buffer(0)
        gdf = gdf[~gdf.geometry.is_empty].copy()
        after_acres = gdf.geometry.area.sum() / 43560
        clipped = before_acres - after_acres
        print(f"  {layer:<22} → {len(gdf)} dissolved features (col={col!r}); "
              f"clipped {clipped:,.0f} ac of out-of-county overhang")
        layer_gdfs.append((col, gdf))

    # Iteratively overlay (union). Start with the first layer as base.
    print("\nIteratively overlaying layers (this can be slow)…")
    base_col, base = layer_gdfs[0]
    result = base.copy()
    for col, gdf in layer_gdfs[1:]:
        print(f"  overlay union with {col} ({len(gdf)} features) — current zones: {len(result)}")
        # how='union' creates: A-only, B-only, A∩B. We want all three.
        result = gpd.overlay(result, gdf, how="union", keep_geom_type=True)
    print(f"  → {len(result)} raw zones")

    # Drop slivers (very small overlay artifacts) — anything < 1000 sq ft.
    result["area_sqft"] = result.geometry.area
    before = len(result)
    result = result[result["area_sqft"] > 1000].copy()
    print(f"  dropped {before - len(result)} slivers (<1000 sqft) → {len(result)} zones")

    # Build entity lists per zone.
    code_cols = [c for c, _ in layer_gdfs]

    def entity_codes(row):
        codes = []
        for c in code_cols:
            v = row.get(c)
            if isinstance(v, str) and v:
                codes.append(v)
        return codes

    def add_countywide(codes):
        return ["GBC", "RDB"] + codes

    result["entity_codes_layer"] = result.apply(entity_codes, axis=1)
    result["entity_codes"] = result["entity_codes_layer"].apply(add_countywide)

    def names_and_total(codes):
        names = []
        rate_breakdown = []
        total = 0.0
        for c in codes:
            nm, r = rates.get(c, (c, 0.0))
            names.append(nm)
            rate_breakdown.append({"code": c, "name": nm, "rate": r})
            total += r
        return names, rate_breakdown, round(total, 6)

    result[["entity_names", "rate_breakdown", "total_rate"]] = result["entity_codes"].apply(
        lambda c: pd.Series(names_and_total(c))
    )
    result["entity_count"] = result["entity_codes"].apply(len)
    result["entity_codes_str"] = result["entity_codes"].apply(lambda c: "|".join(c))
    result["entity_names_str"] = result["entity_names"].apply(lambda n: " + ".join(n))

    # Dissolve again on the canonical entity-code string so distinct overlay
    # fragments that share the same combination collapse into one zone.
    print("Dissolving identical-combination fragments…")
    dissolved = result.dissolve(by="entity_codes_str", as_index=False, aggfunc={
        "entity_count": "first",
        "entity_names_str": "first",
        "total_rate": "first",
        "area_sqft": "sum",
    })
    print(f"  → {len(dissolved)} unique tax zones")

    # Convert area to acres for friendlier units.
    dissolved["area_acres"] = (dissolved["area_sqft"] / 43560).round(2)

    # Assign zone IDs sorted by descending total rate.
    dissolved = dissolved.sort_values("total_rate", ascending=False).reset_index(drop=True)
    dissolved["zone_id"] = ["Z" + str(i + 1).zfill(4) for i in range(len(dissolved))]

    # Reproject to WGS84 for output.
    dissolved = dissolved.to_crs(WGS84)

    # Final column order.
    keep_cols = [
        "zone_id",
        "total_rate",
        "entity_count",
        "entity_codes_str",
        "entity_names_str",
        "area_acres",
        "geometry",
    ]
    dissolved = dissolved[keep_cols].rename(columns={
        "entity_codes_str": "entity_codes",
        "entity_names_str": "entity_names",
    })

    # Write outputs.
    geojson_path = OUT / "tax_zones.geojson"
    dissolved.to_file(geojson_path, driver="GeoJSON")
    print(f"\nWrote {geojson_path}")

    csv_path = OUT / "tax_zones.csv"
    dissolved.drop(columns="geometry").to_csv(csv_path, index=False)
    print(f"Wrote {csv_path}")

    # Print top + bottom by rate
    print("\nTop 5 zones by total rate:")
    print(dissolved.drop(columns="geometry").head(5).to_string(index=False))
    print("\nBottom 5 zones by total rate:")
    print(dissolved.drop(columns="geometry").tail(5).to_string(index=False))
    print(f"\nRate range: {dissolved['total_rate'].min()} to {dissolved['total_rate'].max()}")
    print(f"Median rate: {dissolved['total_rate'].median()}")


if __name__ == "__main__":
    main()
