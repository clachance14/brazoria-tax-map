"""Map polygon Name → rate-table code for every taxing-entity layer.

Outputs:
  data/crosswalk.csv          — every polygon name, its layer, matched code, rate
  data/crosswalk_unmatched.csv — names with no rate (informational; rate=0)

Strategy:
  Each layer has its own normalization (city names UPPERCASE, MUD names have
  parts/tracts, school district has prison polygon, etc.). After normalization
  we look up against a code map built from the rate-table CSV.
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
GIS = ROOT / "data" / "gis"
RATES = ROOT / "output" / "taxing_entities.csv"

# ---------- load rate table -------------------------------------------------
def load_rates():
    by_code = {}
    with open(RATES) as f:
        for row in csv.DictReader(f):
            code = row["code"]
            rate = float(row["rate_2025"]) if row["rate_2025"] else 0.0
            by_code[code] = {
                "code": code,
                "name": row["name"],
                "rate": rate,
                "rate_raw": row["rate_raw"],
            }
    return by_code


RATES_BY_CODE = load_rates()


def find_code_by_name(predicate):
    """Return code where predicate(name) is True. Raise if 0 or >1 matches."""
    matches = [code for code, r in RATES_BY_CODE.items() if predicate(r["name"])]
    if len(matches) != 1:
        raise ValueError(f"Expected 1 match, got {matches}")
    return matches[0]


# ---------- per-layer mapping ----------------------------------------------
# Each function takes a polygon's Name and returns the rate-table code (or None).

CITY_MAP = {
    "ALVIN": "CAL",
    "ANGLETON": "CAN",
    "BAILEYS PRAIRIE": "CBP",
    "BONNEY": None,                 # not in rate sheet — no levy via county
    "BRAZORIA": "CBR",
    "BRAZORIA COUNTY": None,        # boundary artifacts in the city layer
    "BROOKSIDE VILLAGE": "CBS",
    "CLUTE": "CCL",
    "DANBURY": "CDB",
    "FREEPORT": "CFP",
    "HILLCREST VILLAGE": "CHV",
    "HOLIDAY LAKES": "CHL",
    "IOWA COLONY": "CIC",
    "JONES CREEK": "CJC",
    "LAKE JACKSON": "CLJ",
    "LIVERPOOL": "CLP",
    "MANVEL": "CMV",
    "OYSTER CREEK": "COC",
    "PEARLAND": "CPL",
    "QUINTANA": "CQU",
    "RICHWOOD": "CRW",
    "SANDY POINT": None,            # not in rate sheet
    "SURFSIDE": "CSS",
    "SWEENY": "CSW",
    "WEST COLUMBIA": "CWC",
}

ESD_MAP = {f"ESD{i}": f"EM{i}" for i in range(1, 7)}

COLLEGE_MAP = {
    "Alvin Junior College District": "JAL",
    "Brazosport Junior College District": "JBR",
}

HOSPITAL_MAP = {
    "Angleton-Danbury Hospital District": "HAD",
    "Sweeny Hospital District": "HSW",
}

SCHOOL_MAP = {
    "Alvin ISD": "SAL",
    "Angleton ISD": "SAN",
    "Brazosport ISD": "SBR",
    "Brazosport ISD (Prison)": "SBR",
    "Columbia-Brazoria ISD": "SCB",
    "Damon ISD": "SDA",
    "Danbury ISD": "SDB",
    "Friendswood ISD": "S12",
    "Pearland ISD": "SPL",
    "Sweeny ISD": "SSW",
}

DRAINAGE_MAP = {
    "Angleton Drainage Dist.": "DR1",
    "Velasco Drainage Dist.": "DR2",
    "Brazoria Co. Conservation & Reclamation Dist.": "DR3",
    "Brazoria Drainage District #4": "DR4",
    "Iowa Colony Drainage Dist.": "DR5",
    "Danbury Drainage Dist.": "DR8",
    "West Brazoria County Drainage Dist.": "DR9",
    "Brazoria County": None,        # not a drainage district — artifact polygons
}

MGMT_MAP = {
    "PEARLAND MANAGEMENT DISTRICT # 2": "PMMD2",
    "Brazoria County Management District #1": None,  # not in rate sheet (no levy)
}

# Navigation layer 10 returned commissioner precincts (data error) and
# Port Freeport "Will not Collect" anyway → skip layer entirely.

# ---------- MUD normalization ----------------------------------------------
# MUD names appear as many variants:
#   "Brazoria County MUD #17", "Brazoria County MUD #28 Tract 5", etc.
# Strategy: extract a canonical MUD number, plus a special-name fallback.

MUD_SPECIAL = {
    "Commodore Cove Improvement District": "M3",
    "Oak Manor MUD Tract 1": "M5",
    "Oak Manor MUD Tract 2": "M5",
    "Treasure Island MUD": "M7",
    "Varner Creek Utility District": "M8",
    "Brazoria-Fort Bend County MUD #1": "M11",
    "Brazoria-Fort Bend County MUD #3": "M12",
    "Sedona Lakes MUD #1": "M100",
    "Freeport MUD #1": "M101",
    "Rancho Isabella MUD": "M105",
    "Preservation Creek MUD # 1": "MPC1",
    "Brazoria County Fresh Water Supply District No. 2": "W02",
    # Skipped / no rate:
    "Brazoria County Fresh Water Supply District No. 1": None,
    "Folletts Island Water Supply District": None,
    "BC MUD 63A": None,
    "BC MUD 65": None,
    "BC Water Control and Improvement District 10": None,
}


_MUD_RE = re.compile(
    r"""
    (?:^|\W)
    (?:MUD|UD|Municipal\s+Utility\s+District)
    [\s#No.]*
    (\d{1,3})
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _detect_mud_county(name: str) -> str:
    """Classify a MUD polygon name by which county scheme it belongs to."""
    n = name.lower()
    if "harris" in n and "brazoria" in n:
        return "harris_brazoria"
    if ("fort bend" in n or "fort-bend" in n or "brazoria-fort" in n
            or "brazoria/fort" in n or "brazoria / fort" in n):
        return "brazoria_fortbend"
    return "brazoria"


def _build_mud_number_to_code():
    """Derive (county_kind, mud_number) → rate-table code from the rate-sheet names.

    The rate sheet's M-codes are sequential and DO NOT equal the MUD number
    for older districts (M9 = MUD #03, M10 = MUD #06, M11 = B/FB MUD #01, etc.).
    Build the map directly from the rate-table NAMES so it stays correct.
    """
    mp = {}
    for code, info in RATES_BY_CODE.items():
        if not code.startswith("M") or code.startswith("MPC"):
            continue
        name = info["name"]
        n = name.lower()
        m = _MUD_RE.search(name)
        if not m:
            continue
        num = int(m.group(1))
        if "harris" in n:
            mp[("harris_brazoria", num)] = code
        elif "fort bend" in n or "fort-bend" in n:
            mp[("brazoria_fortbend", num)] = code
        elif "brazoria county mud" in n or "sedona lakes mud" in n or "freeport mud" in n:
            mp[("brazoria", num)] = code
    return mp


_MUD_NUMBER_TO_CODE = _build_mud_number_to_code()


def mud_code(polygon_name: str):
    """Return rate-table code (e.g. 'M17') for a MUD polygon, or None."""
    nm = polygon_name.strip().rstrip()

    # Specials first (handles non-numbered Districts and named MUDs).
    if nm in MUD_SPECIAL:
        return MUD_SPECIAL[nm]

    if "(Inactive)" in nm or "(Proposed)" in nm:
        return None  # not taxed

    m = _MUD_RE.search(nm)
    if not m:
        return None
    num = int(m.group(1))
    county = _detect_mud_county(nm)
    return _MUD_NUMBER_TO_CODE.get((county, num))


# ---------- driver ----------------------------------------------------------
LAYER_HANDLERS = {
    "city_limits": ("Name", lambda n: CITY_MAP.get(n)),
    "college_districts": ("Name", lambda n: COLLEGE_MAP.get(n)),
    "drainage_districts": ("NAME", lambda n: DRAINAGE_MAP.get(n)),
    "esd": ("Name", lambda n: ESD_MAP.get(n)),
    "management_districts": ("Name", lambda n: MGMT_MAP.get(n)),
    "hospital_districts": ("Name", lambda n: HOSPITAL_MAP.get(n)),
    "school_districts": ("Name", lambda n: SCHOOL_MAP.get(n)),
    "mud": ("Name", mud_code),
}


def main():
    out_rows = []
    unmatched = []
    for layer, (name_field, mapper) in LAYER_HANDLERS.items():
        with open(GIS / f"{layer}.geojson") as f:
            gj = json.load(f)
        for feat in gj["features"]:
            poly_name = feat["properties"].get(name_field, "")
            code = mapper(poly_name)
            rate = RATES_BY_CODE[code]["rate"] if code else 0.0
            entity_name = RATES_BY_CODE[code]["name"] if code else ""
            row = {
                "layer": layer,
                "polygon_name": poly_name,
                "code": code or "",
                "entity_name": entity_name,
                "rate": rate,
            }
            out_rows.append(row)
            if not code:
                unmatched.append(row)

    out_csv = ROOT / "data" / "crosswalk.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["layer", "polygon_name", "code", "entity_name", "rate"],
        )
        w.writeheader()
        w.writerows(out_rows)
    print(f"Wrote {len(out_rows)} crosswalk rows → {out_csv}")

    # Unmatched summary
    from collections import Counter
    unmatched_by_layer = Counter(r["layer"] for r in unmatched)
    print(f"\nUnmatched rows: {len(unmatched)}")
    for layer, ct in unmatched_by_layer.items():
        print(f"  {layer}: {ct}")

    # Show distinct unmatched polygon names per layer (informational)
    distinct = {}
    for r in unmatched:
        distinct.setdefault(r["layer"], set()).add(r["polygon_name"])
    print("\nDistinct unmatched names per layer:")
    for layer, names in distinct.items():
        print(f"  {layer}:")
        for n in sorted(names):
            print(f"    - {n}")

    # Sanity: which rate-table codes are NOT represented by any polygon?
    matched_codes = {r["code"] for r in out_rows if r["code"]}
    rate_codes = set(RATES_BY_CODE.keys()) - {"GBC", "RDB"}  # GBC/RDB countywide
    missing = sorted(rate_codes - matched_codes)
    print(f"\nRate-table codes with NO polygon ({len(missing)}):")
    for c in missing:
        print(f"  {c:<6} {RATES_BY_CODE[c]['name']}  (rate={RATES_BY_CODE[c]['rate']})")


if __name__ == "__main__":
    main()
