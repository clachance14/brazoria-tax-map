# Brazoria County Tax Zone Data

Built 2026-05-12 from BCAD 2025 adopted tax rates and Brazoria County ArcGIS taxing-entity polygons.

## Files

| File | Rows | Description |
|---|---|---|
| `taxing_entities.csv` | 110 | Every taxing entity in Brazoria County, with 2025 adopted total rate per $100 valuation and raw exemption text |
| `tax_zones.geojson` | 520 | Polygons of every unique combination of overlapping taxing entities. CRS = WGS84 (EPSG:4326). Includes total effective rate. |
| `tax_zones.csv` | 520 | Same as above without geometry — for Excel / Power BI |

## Columns in `tax_zones.*`

| Column | Type | Notes |
|---|---|---|
| `zone_id` | string | `Z0001` … `Z0520`. Sorted by `total_rate` descending — Z0001 is the highest-rate zone in the county. |
| `total_rate` | decimal | Sum of all overlapping entity rates per $100 valuation |
| `entity_count` | int | Number of taxing entities in this zone (always ≥ 2: GBC + RDB countywide) |
| `entity_codes` | string | Pipe-separated entity codes, e.g. `GBC\|RDB\|SPL\|CPL\|M17\|DR4\|JAL` |
| `entity_names` | string | Human-readable, ` + ` separated |
| `area_acres` | decimal | Zone area in acres |
| `geometry` | polygon | WGS84 lat/lon (GeoJSON only) |

## Methodology

1. **Rate sheet** parsed from `2025-Tax-Rates.pdf` (BCAD, 2025-11). Each entity carries:
   `code`, `name`, `rate_2025` (total rate per $100). M&O / I&S breakdown is NOT in BCAD's published sheet — only the combined adopted rate.
2. **Jurisdiction polygons** pulled from the Brazoria County ArcGIS REST service
   `maps.brazoriacountytx.gov/.../Taxing_Entities/MapServer` (layers 1, 4, 5, 6, 7, 8, 9, 11).
3. **Name → code crosswalk** built per layer. Multi-polygon entities (e.g. annexations, MUD tracts) dissolved by code.
4. **Iterative polygon union** across all layers in Texas State Plane South Central (EPSG:2278) for accurate areas; reprojected to WGS84 for output. Slivers <1000 sqft dropped, identical-combination fragments merged.
5. **GBC (Brazoria County, 0.262548)** and **RDB (Road & Bridge, 0.042210)** are added to every zone since they apply countywide.

## County-line clipping (2026-05-13)

`build_tax_zones.py` now clips every input GIS layer to the authoritative TIGER
Brazoria County boundary before overlay. Before this fix, BCAD city / MUD
polygons that extended past the county line (most notably City of Pearland
extending into Fort Bend) were producing 48 zones with 6,566 acres of
out-of-county territory shown on the heatmap. Worst offender was old `Z0495`
(3,086 ac of "Pearland" of which only 13 ac was actually in Brazoria — the rest
was Fort Bend).

After the clip: 511 zones, 0 acres outside Brazoria. The `tax_zones.geojson`
features are renumbered (`Z0001`-`Z0511`).

Residual: 25 small zones totaling ~1,373 ac in Brazoria still have no ISD
assigned. These are sliver fragments where BCAD's ISD polygons don't reach
TIGER's county boundary. Most are coastal/marsh (Surfside, Quintana, southern
beach). The largest residential-relevant sliver is `Z0489` (~13 ac in NW
Pearland near Clear Creek; correct rate would include Pearland ISD ~$1.135).

## Border-zone audit (2026-05-13)

Audited cross-county border zones (Pearland, Friendswood, Manvel, Iowa Colony,
Alvin) for missing entities. Findings:

- **Friendswood ISD coverage in Brazoria is genuinely tiny — ~1.6 acres.** TIGER's
  authoritative FISD polygon (Census 2024 vintage, GEOID 4819950) intersects the
  TIGER Brazoria county boundary at only ~1.6 acres, centered at (29.5155°N,
  -95.2240°W). BCAD's small FISD polygon was correctly placed. Nothing to fix.
- **City of Friendswood does not extend into Brazoria.** Friendswood city limits
  are confined to Galveston and Harris counties (per Friendswood city tax page
  + Wikipedia). Brazoria-side FISD parcels are unincorporated.
- **Cross-county MUDs are properly mapped:** Brazoria/Fort Bend MUD #01 (M11)
  ~1,770 ac, Brazoria/Fort Bend MUD #03 (M12) ~565 ac, Harris-Brazoria MUD #509
  (M509) ~441 ac.
- **Community college coverage is intentionally partial.** Alvin Community College
  (JAL) follows the Alvin ISD boundary. Pearland-ISD-area parcels in Brazoria
  pay NO community college tax (confirmed via Pearland EDC tax-jurisdiction
  page). Houston Community College does not levy on Brazoria-side Pearland
  parcels.
- **ESDs do not cover incorporated cities that have their own fire departments.**
  No-ESD coverage on Pearland, Alvin, Angleton, Lake Jackson, Freeport is
  legitimate (those cities operate municipal fire departments and opted out).
  Manvel and Iowa Colony are in ESD3; rural southwest is in ESD1 / ESD2.
- **No-rate / Will-Not-Collect entities verified $0 for 2025:** MUDs #12, #13,
  #14, #15, #16, #30, #62, #79, #90, FWS Dist #1, plus #38, #49, #67, #76 (all
  marked "Will Not Collect"). Bonney and Sandy Point cities also $0 (general-law
  cities that have not adopted ad valorem).

Bottom line: every Brazoria-county zone shows the correct set of entities. The
"missing" entities for some border-city zones are real opt-outs, not data gaps.

## Caveats — read before mapping

- **Boundaries are BCAD's tax-assessment boundaries, not census blocks or USPS ZIPs.** They reflect levying jurisdictions only.
- **"Will Not Collect" entities are excluded:** Port Freeport (NAV), MUD #38, MUD #49, MUD #67, MUD #76. They have polygons or appear in the rate sheet but contribute $0 to total_rate.
- **Effective rate ≠ tax bill.** This is the rate per $100 of *assessed* value. Actual property-tax bills depend on appraised value minus exemptions (homestead, over-65, disabled, etc.) — see `taxing_entities.csv` `exemptions_raw` column for the per-entity exemption text.
- **Layer 10 (Navigation Districts) was skipped** — the ArcGIS service returned commissioner-precinct polygons instead of navigation-district polygons. Port Freeport doesn't collect via county anyway.
- **Some MUDs in the GIS have no rate in BCAD's 2025 sheet** (#12, #13, #14, #15, #16, #30, #62, #79, #90, plus a Fresh Water Supply District #1). They're treated as `rate=0` and don't add to `total_rate`. If you discover these levy via another assessor, supplement the rate table.
- **Bonney and Sandy Point** are not in BCAD's 2025 rate sheet so their city-limit polygons add $0. These small municipalities may levy separately.
- **No school-district "Will Not Collect" or split-rate scenarios** in this build — all 9 ISDs in the rate sheet matched cleanly.
- **Cross-county districts** (Friendswood ISD, Brazoria/Fort Bend MUDs, Harris-Brazoria MUD #509) are included for the portion that BCAD has mapped; their full footprints may extend outside Brazoria.

## 2026–27 (FY 2027) rate update (2026-11-30)

Added `scripts/parse_rates_2026.py` to extract the Fall 2026 adopted rates (Tax Year 2026 roll / FY 2027 bills payable Jan 31, 2027; Tax Year 2027 rates will not be adopted until Fall 2027) for all 110 entities from BCAD's *2026 Certified Totals (As of Supplement 3, 2026-10-30)* PDF, cross-checked against Brazoria County's Section 26.16 Truth-in-Taxation Summary and individual district rate orders:

- **Entity rate shifts (2025 → 2026–27):** 34 entities lowered rates, 18 raised rates, 58 unchanged.
- **Notable changes:** Brazoria County + Road & Bridge moved from `$0.304758` (`0.262548 + 0.042210`) to `$0.302531` (`0.260463 + 0.042068`); Alvin ISD `1.1500 → 1.1249`; Angleton ISD `1.0219 → 0.9969`; Columbia-Brazoria ISD `0.9530 → 0.9230`; Danbury ISD `1.1161 → 1.0771`; Brazosport ISD `0.8975 → 0.8907`; Sweeny ISD `0.8439 → 0.8371`; Pearland ISD unchanged at `1.1350`; City of Pearland `0.6300 → 0.627892`; City of West Columbia `0.656503 → 0.560000`; BC MUD #51 `0.8500 → 1.0000`.
- **Zone totals (`output/tax_zones_2026.csv`):** 431 zones decreased and 80 increased, with 2026–27 combined rates spanning `$0.3179` – `$3.7748` per $100 (`Δ` range `-$0.1294` to `+$0.1414`).

## To reproduce / refresh

```
cd brazoria-tax-map
python3 scripts/parse_rates.py            # → output/taxing_entities.csv
python3 scripts/fetch_jurisdictions.py    # → data/gis/*.geojson
python3 scripts/crosswalk.py              # → data/crosswalk.csv
python3 scripts/build_tax_zones.py        # → output/tax_zones.{geojson,csv}
```

To update for a future tax year, drop a new BCAD rate PDF at `data/<year>-Tax-Rates.pdf`, update the path in `scripts/parse_rates.py`, and rerun. The crosswalk should not need changes unless BCAD creates new entities or renames existing ones in the GIS.
