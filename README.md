# Brazoria County 2025 Property Tax Rate Map

Interactive web map of all **511 property-tax jurisdiction overlay zones** in Brazoria County, Texas, built from BCAD's 2025 adopted tax rates and Brazoria County ArcGIS taxing-entity boundaries.

**Live Web App:** <https://clachance14.github.io/brazoria-tax-map/>

## Features

- **Heat map across all 511 tax zones** — colored by combined 2025 adopted rate per $100 valuation (`$0.3195` – `$3.7840`).
- **Address search & pin lookup** — search any Brazoria County street address with autocomplete to find its exact tax zone and itemized entity breakdown (plus clear detection when a cross-county Pearland / Friendswood / Manvel address falls outside Brazoria County).
- **Shareable deep links** — copy a direct link to any searched address (`?lat=...&lng=...&addr=...`) or zone (`?zone=Z0001`).
- **Fast async loading** — lightweight shell (`docs/index.html`) loads immediately and fetches a deduplicated, coordinate-quantized GeoJSON bundle (`docs/zones.json`, ~458 KB gzipped).

## Refreshing Data for a New Tax Year

See [`output/NOTES.md`](output/NOTES.md) for full GIS & rate methodology and caveats.

```bash
python scripts/parse_rates.py            # Parse BCAD rate PDF → output/taxing_entities.csv
python scripts/fetch_jurisdictions.py    # Pull ArcGIS layers  → data/gis/*.geojson
python scripts/crosswalk.py              # Entity crosswalk    → data/crosswalk.csv
python scripts/build_tax_zones.py        # Overlay polygons    → output/tax_zones.{geojson,csv}
python scripts/build_webapp.py           # Build web bundle    → docs/zones.json
```
