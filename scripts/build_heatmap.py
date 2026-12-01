"""Build a single-file interactive HTML heat map from tax_zones.geojson.

Steps:
  1. Simplify geometry in projected CRS for faster browser render.
  2. Embed the simplified GeoJSON inline in an HTML file with Leaflet.
  3. Color polygons by total_rate; click for entity breakdown popup.
"""
import csv
import json
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).parent.parent
OUT = ROOT / "output"

GJ_IN = OUT / "tax_zones.geojson"
HTML_OUT = OUT / "heatmap.html"

# Simplify tolerance in feet (we project to EPSG:2278 for accurate simplify).
SIMPLIFY_FT = 20


def load_rates():
    out = {}
    with open(OUT / "taxing_entities.csv") as f:
        for r in csv.DictReader(f):
            rate = float(r["rate_2025"]) if r["rate_2025"] else 0.0
            out[r["code"]] = {"name": r["name"], "rate": rate}
    return out


def main():
    print("Reading and simplifying…")
    gdf = gpd.read_file(GJ_IN).to_crs("EPSG:2278")
    gdf["geometry"] = gdf.geometry.simplify(SIMPLIFY_FT, preserve_topology=True)
    gdf = gdf.to_crs("EPSG:4326")

    rates = load_rates()

    def breakdown(codes_str):
        rows = []
        for c in codes_str.split("|"):
            info = rates.get(c, {"name": c, "rate": 0})
            rows.append({"code": c, "name": info["name"], "rate": info["rate"]})
        return rows

    gdf["breakdown"] = gdf["entity_codes"].apply(breakdown)
    gdf["total_rate"] = gdf["total_rate"].round(6)

    geojson_data = json.loads(gdf.to_json())
    payload = json.dumps(geojson_data, separators=(",", ":"))
    print(f"  Embedded GeoJSON size: {len(payload)/1024:.1f} KB ({len(gdf)} features)")

    rate_min = float(gdf["total_rate"].min())
    rate_max = float(gdf["total_rate"].max())
    print(f"  Rate range: {rate_min:.4f} – {rate_max:.4f}")

    html = (HTML_TEMPLATE
            .replace("{{GEOJSON}}", payload)
            .replace("{{RATE_MIN}}", f"{rate_min:.4f}")
            .replace("{{RATE_MAX}}", f"{rate_max:.4f}"))

    HTML_OUT.write_text(html, encoding="utf-8")
    size_kb = HTML_OUT.stat().st_size / 1024
    print(f"Wrote {HTML_OUT}  ({size_kb:.0f} KB)")


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Brazoria County 2025 Property Tax Rate Heat Map</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
      integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<style>
  html, body { margin: 0; padding: 0; height: 100%; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  #map { position: absolute; top: 0; left: 0; right: 0; bottom: 0; }
  .title-bar {
    position: absolute; top: 12px; left: 50%; transform: translateX(-50%);
    z-index: 1000; background: rgba(255,255,255,0.94); padding: 8px 16px;
    border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,0.2);
    font-weight: 600; font-size: 14px; max-width: 92vw; text-align: center;
  }
  .title-bar .sub {
    display: block; font-weight: 400; font-size: 11px; color: #555; margin-top: 3px;
  }
  .legend {
    background: rgba(255,255,255,0.95); padding: 10px 14px; border-radius: 6px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.2); font-size: 12px; line-height: 1.5;
  }
  .legend h4 { margin: 0 0 6px 0; font-size: 13px; }
  .legend .row { display: flex; align-items: center; }
  .legend .swatch { width: 18px; height: 14px; margin-right: 8px; border: 1px solid #888; }
  .leaflet-popup-content { max-width: 340px; font-size: 12px; line-height: 1.35; }
  .leaflet-popup-content h3 { margin: 0 0 4px 0; font-size: 14px; }
  .leaflet-popup-content .subtitle { color: #555; margin-bottom: 8px; font-size: 11px; }
  .leaflet-popup-content table { border-collapse: collapse; width: 100%; }
  .leaflet-popup-content td { padding: 2px 6px; border-bottom: 1px solid #eee; vertical-align: top; }
  .leaflet-popup-content td.rate { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .leaflet-popup-content tr.total td {
    font-weight: 700; border-top: 2px solid #333; border-bottom: none; padding-top: 4px;
  }
  .leaflet-popup-content .code { color: #888; font-family: monospace; font-size: 10.5px; }
  .hover-info {
    background: rgba(255,255,255,0.95); padding: 6px 10px; border-radius: 4px;
    box-shadow: 0 1px 4px rgba(0,0,0,0.15); font-size: 12px; min-width: 200px;
  }
  .hover-info .rate { font-size: 16px; font-weight: 700; }
</style>
</head>
<body>
<div id="map"></div>
<div class="title-bar">
  Brazoria County — 2025 Property Tax Rate by Jurisdiction Overlay
  <span class="sub">Brazoria County parcels only. Polygons for cross-county cities (Pearland, Friendswood, Manvel) are clipped at the county line — Harris / Galveston / Fort Bend parcels pay a different total rate and are not shown.</span>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
        integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<script>
const RATE_MIN = {{RATE_MIN}};
const RATE_MAX = {{RATE_MAX}};
const ZONES = {{GEOJSON}};

// Escape all data-derived values before they touch innerHTML.
function esc(v) {
  return String(v == null ? "" : v)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
const fmt = (n) => Number(n).toLocaleString();

const BREAKS = [0.50, 1.00, 1.50, 2.00, 2.50, 3.00, 3.50];
const COLORS = ["#ffffcc","#ffeda0","#fed976","#feb24c","#fd8d3c","#fc4e2a","#e31a1c","#b10026"];
function colorForRate(r) {
  for (let i = 0; i < BREAKS.length; i++) if (r < BREAKS[i]) return COLORS[i];
  return COLORS[COLORS.length - 1];
}
function styleZone(feature) {
  return {
    fillColor: colorForRate(feature.properties.total_rate),
    weight: 0.4, color: "#666", fillOpacity: 0.72,
  };
}

const map = L.map("map", { preferCanvas: true }).setView([29.18, -95.55], 10);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 18,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);

const info = L.control({ position: "bottomleft" });
info.onAdd = function () {
  this._div = L.DomUtil.create("div", "hover-info");
  this.update();
  return this._div;
};
info.update = function (p) {
  if (!p) {
    this._div.innerHTML = '<div style="color:#666">Hover for rate · click for breakdown</div>';
    return;
  }
  this._div.innerHTML =
    '<div class="rate">$' + Number(p.total_rate).toFixed(4) + ' / $100</div>' +
    '<div style="color:#555">' + esc(p.entity_count) + ' entities · ' +
    esc(fmt(p.area_acres)) + ' acres</div>' +
    '<div style="font-size:11px;color:#777;margin-top:4px">' + esc(p.entity_names) + '</div>';
};
info.addTo(map);

function buildPopup(p) {
  const rows = p.breakdown.map(function (b) {
    return '<tr><td>' + esc(b.name) +
      '<div class="code">' + esc(b.code) + '</div></td>' +
      '<td class="rate">$' + Number(b.rate).toFixed(6) + '</td></tr>';
  }).join("");
  return '<h3>Zone ' + esc(p.zone_id) + '</h3>' +
    '<div class="subtitle">' + esc(p.entity_count) + ' taxing entities · ' +
    esc(fmt(p.area_acres)) + ' acres</div>' +
    '<table><thead><tr><td><strong>Entity</strong></td>' +
    '<td class="rate"><strong>Rate /$100</strong></td></tr></thead><tbody>' +
    rows +
    '<tr class="total"><td>TOTAL EFFECTIVE RATE</td>' +
    '<td class="rate">$' + Number(p.total_rate).toFixed(6) + '</td></tr>' +
    '</tbody></table>';
}

const layer = L.geoJSON(ZONES, {
  style: styleZone,
  onEachFeature: function (feature, lyr) {
    lyr.bindPopup(buildPopup(feature.properties), { maxWidth: 360 });
    lyr.on({
      mouseover: function (e) {
        const l = e.target;
        l.setStyle({ weight: 2, color: "#222", fillOpacity: 0.85 });
        l.bringToFront();
        info.update(l.feature.properties);
      },
      mouseout: function (e) {
        layer.resetStyle(e.target);
        info.update();
      },
    });
  },
}).addTo(map);
map.fitBounds(layer.getBounds(), { padding: [20, 20] });

const legend = L.control({ position: "bottomright" });
legend.onAdd = function () {
  const div = L.DomUtil.create("div", "legend");
  const labels = [
    ["< $0.50", COLORS[0]],
    ["$0.50 – $1.00", COLORS[1]],
    ["$1.00 – $1.50", COLORS[2]],
    ["$1.50 – $2.00", COLORS[3]],
    ["$2.00 – $2.50", COLORS[4]],
    ["$2.50 – $3.00", COLORS[5]],
    ["$3.00 – $3.50", COLORS[6]],
    ["≥ $3.50", COLORS[7]],
  ];
  let html = "<h4>Total tax rate per $100</h4>";
  for (const [lbl, c] of labels) {
    html += '<div class="row"><div class="swatch" style="background:' +
      esc(c) + '"></div>' + esc(lbl) + '</div>';
  }
  html += '<div style="margin-top:6px;color:#666;font-size:11px">Source: BCAD 2025 adopted rates<br>' +
    'Data range: $' + esc(RATE_MIN) + ' – $' + esc(RATE_MAX) + '</div>';
  div.innerHTML = html;
  return div;
};
legend.addTo(map);
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
