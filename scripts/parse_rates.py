"""Parse the 2025 Brazoria CAD tax-rates PDF into taxing_entities.csv."""
import csv
import re
from pathlib import Path

import pdfplumber

PDF = Path(__file__).parent.parent / "data" / "2025-Tax-Rates.pdf"
OUT = Path(__file__).parent.parent / "output" / "taxing_entities.csv"

# Anything matching one of these means "tax assessor + phone" block — strip it.
ASSESSOR_PATTERNS = [
    r"Kristin Bulanek\s+979-864-1320",
    r"David Patterson\s+281-482-0216",
    r"Utility Tax Service\s+713-688-3855",
    r"Tax Tech Inc\.\s+281-499-1223",
    r"B & A LLC\s+713-900-2680",
    r"Bob Leared Interest\s+713-932-9011",
    r"Robyn Tilitzki\s+281-482-1267",
    r'"',  # ditto-mark
]
ASSESSOR_RE = re.compile("|".join(ASSESSOR_PATTERNS))

# Rate is a decimal with 4–6 digits after the point, OR the phrase "Will (N|n)ot Collect".
RATE_RE = re.compile(r"(\d+\.\d{4,6})|(Will [Nn]ot Collect)")

# "OLD code" candidates after the code token: a single token of digits or 1-3 chars like "A", "FD1".
OLD_CODE_RE = re.compile(r"^(?:[A-Z]{1,3}\d*|\d{1,2})$")

HEADER_KEYWORDS = ("BRAZORIA COUNTY", "CODE OLD", "*5,000 Minimum")


def parse_line(line: str):
    """Return (code, old_code, name, rate, raw) or None if not a data row."""
    line = line.strip()
    if not line:
        return None
    if any(line.startswith(h) for h in HEADER_KEYWORDS):
        return None

    # Split first token as code.
    parts = line.split(None, 1)
    if len(parts) < 2:
        return None
    code, rest = parts

    # Skip the page footer "*5,000 Minimum **" etc.
    if not re.match(r"^[A-Z][A-Z0-9]*$", code):
        return None

    # Find the rate.
    m = RATE_RE.search(rest)
    if not m:
        return None
    rate_str = m.group(0)
    rate = float(m.group(1)) if m.group(1) else None  # None == "Will Not Collect"

    pre_rate = rest[: m.start()].rstrip()
    post_rate = rest[m.end():].strip()

    # Strip the trailing assessor+phone (or ditto mark) from pre_rate.
    am = list(ASSESSOR_RE.finditer(pre_rate))
    if am:
        last = am[-1]
        name_and_old = pre_rate[: last.start()].rstrip()
    else:
        name_and_old = pre_rate

    # Detect an optional OLD code at the start.
    tokens = name_and_old.split()
    old_code = ""
    if tokens and OLD_CODE_RE.match(tokens[0]):
        # Avoid eating the start of a name like "Road & Bridge Fund" (R is 1 letter)
        # Heuristic: only treat as OLD if it's a digit, or a single letter A-Z, or starts with FD.
        t = tokens[0]
        if t.isdigit() or (len(t) == 1 and t.isalpha()) or t.startswith("FD"):
            old_code = t
            tokens = tokens[1:]
    name = " ".join(tokens).strip()
    # Cleanup stray dots that snuck in as OCR artifacts ("M8 8 Varner Creek Utility District " 0.364000 .")
    name = name.rstrip(" .")

    return {
        "code": code,
        "old_code": old_code,
        "name": name,
        "rate_2025": rate,
        "rate_raw": rate_str,
        "exemptions_raw": post_rate,
    }


def main():
    rows = []
    with pdfplumber.open(PDF) as pdf:
        for page in pdf.pages:
            txt = page.extract_text() or ""
            for line in txt.splitlines():
                parsed = parse_line(line)
                if parsed:
                    rows.append(parsed)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["code", "old_code", "name", "rate_2025", "rate_raw", "exemptions_raw"],
        )
        w.writeheader()
        w.writerows(rows)

    print(f"Parsed {len(rows)} taxing entities → {OUT}")
    # Show a sample
    for r in rows[:5] + rows[-5:]:
        print(f"  {r['code']:<6} {r['name']:<50} rate={r['rate_2025']}")
    # Sanity: count by type prefix
    from collections import Counter
    prefixes = Counter(r["code"][0] for r in rows)
    print("Code-prefix counts:", dict(prefixes))


if __name__ == "__main__":
    main()
