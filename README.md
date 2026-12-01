# Brazoria County Property Tax Rate Map (2025 & 2026–27)

Interactive web map of all **511 property-tax jurisdiction overlay zones** in Brazoria County, Texas, comparing **2026–27 adopted tax rates** (Tax Year 2026 roll / FY 2027 bills due Jan 31, 2027) against **2025 adopted tax rates**.

**Live Web App:** <https://clachance14.github.io/brazoria-tax-map/>

## Map Layers

1. **2026–27 Adopted (Default)** — Rates adopted in Fall 2026 for FY 2027 budgets (bills due Jan 2027), sourced from BCAD's *2026 Certified Totals (Supplement 3)* and Brazoria County Truth-in-Taxation orders (`$0.3179` – `$3.7748` per $100). *(Note: Tax Year 2027 rates will not be adopted until Sept–Oct 2027.)*
2. **2025 Prior** — Original May 2026 build from BCAD's 2025 adopted rate sheet (`$0.3195` – `$3.7840` per $100).
3. **YoY Change (Δ)** — Diverging green/red choropleth showing where combined tax rates dropped (`431` zones, down to `-$0.1294`) vs increased (`80` zones, up to `+$0.1414`) per $100 valuation.

## Features

- **Address search & pin lookup** — search any Brazoria County street address with autocomplete to see its exact zone, side-by-side 2025 vs 2026–27 breakdown, and per-entity rate deltas.
- **Overlay opacity slider (`0%`–`100%`)** — fade or boost the heatmap overlay (default `72%`) to inspect street names and subdivision roads underneath while keeping zone lookups active.
- **Shareable deep links** — copy a direct link to any searched address, zone, active layer, and custom opacity (`?layer=diff&opacity=40&lat=...` or `?zone=Z0278`).
- **Fast async loading** — lightweight app shell (`docs/index.html`) + deduplicated, quantized GeoJSON bundle (`docs/zones.json`, ~461 KB gzipped).

## Rebuilding / Refreshing Data

See [`output/NOTES.md`](output/NOTES.md) for full GIS & rate methodology and caveats.

```bash
python scripts/parse_rates.py            # Parse 2025 BCAD rate PDF → output/taxing_entities.csv
python scripts/parse_rates_2026.py       # Parse 2026–27 BCAD Supp 3 PDF → output/taxing_entities_2026.csv & tax_zones_2026.csv
python scripts/build_webapp.py           # Build multi-year web bundle → docs/zones.json
```
