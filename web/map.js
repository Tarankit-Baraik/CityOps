// Home-page map: OpenFreeMap vector tiles (buildings, roads, labels) recoloured per theme, a square ~1 km grid
// framing NYC (spilling slightly into NJ, Westchester and Nassau), and 311 request counts per grid cell.
// Dark = Google-Maps-style night palette; light = ArcGIS-style grey canvas, a step darker.
import { el, fmt } from "./util.js";

const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const FRAME = [-74.42, 40.40, -73.56, 41.02]; // lon/lat box the grid covers
export const BOROUGHS = {
  MANHATTAN: { center: [-73.971, 40.776], zoom: 12.1 }, BROOKLYN: { center: [-73.949, 40.648], zoom: 11.6 },
  QUEENS: { center: [-73.82, 40.705], zoom: 11.3 }, BRONX: { center: [-73.866, 40.846], zoom: 11.8 },
  "STATEN ISLAND": { center: [-74.15, 40.58], zoom: 11.6 },
};
const NYC = [[-74.26, 40.495], [-73.70, 40.915]]; // the five boroughs
const HOME_PAD = { top: 50, bottom: 50, left: 30, right: 70 };

// Tile decoding (3-D buildings at street zoom) runs in web workers; MapLibre 4 defaults to one.
// More workers = faster zoomed-in loads for a little more CPU and memory. Must run before the first map.
if (window.maplibregl) {
  maplibregl.setWorkerCount(Math.min(6, Math.max(2, (navigator.hardwareConcurrency || 4) - 2)));
  maplibregl.prewarm();
}

// Heat ramp: 5 stops at the 0/25/50/75/100th percentile of cell counts, the same in both themes.
const HEAT = ["#F5F3FF", "#C4B5FD", "#7C3AED", "#4C1D95", "#120A2A"];
const PALETTE = {
  dark: { land: "#242f3e", landuse: "#253142", park: "#263c3f", water: "#17263c", building: "#2c3747", buildingLine: "#222b38",
          building3d: "#334054", boundary: "#4b6878", rail: "#2f3948", casing: "#212a37", motorwayCasing: "#1f2835",
          motorway: "#746855", roadMajor: "#4a5262", road: "#3d4655", roadMinor: "#343c49", path: "#2e3641",
          label: "#9ca5b3", placeLabel: "#d59563", roadLabel: "#9ca5b3", majorLabel: "#f3d19c", waterLabel: "#515c6d",
          halo: "#1f2835", grid: "rgba(255,255,255,0.13)", gridClear: "rgba(255,255,255,0)", hover: "#ffffff", ramp: HEAT },
  light: { land: "#c9cac8", landuse: "#c3c4c2", park: "#b9c1b6", water: "#9daab7", building: "#b2b3b1", buildingLine: "#a4a5a3",
           building3d: "#bfc0be", boundary: "#7e7e7e", rail: "#a8a9a7", casing: "#b0b1af", motorwayCasing: "#9c9d9b",
           motorway: "#f6f6f4", roadMajor: "#efefed", road: "#e7e7e5", roadMinor: "#dfdfdd", path: "#d4d5d3",
           label: "#4f4f4e", placeLabel: "#262626", roadLabel: "#5a5a59", majorLabel: "#3a3a39", waterLabel: "#56677a",
           halo: "#d9dad8", grid: "rgba(0,0,0,0.13)", gridClear: "rgba(0,0,0,0)", hover: "#000000", ramp: HEAT },
};
// Respect the OS "reduce motion" setting: fly-ins become instant jumps.
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const DROP = /^(natural_earth|road_area_pattern|poi_|highway-shield|road_shield|road_one_way|airport)/;

function paintFor(layer, P) {
  const { id, type: t } = layer;
  if (t === "background") return { "background-color": P.land };
  if (t === "fill-extrusion") return { "fill-extrusion-color": P.building3d, "fill-extrusion-opacity": 0.92 };
  if (id === "water") return { "fill-color": P.water };
  if (id === "building") return { "fill-color": P.building, "fill-outline-color": P.buildingLine };
  if (t === "fill" && /park|grass|wood|wetland|pitch|cemetery|track/.test(id)) return { "fill-color": P.park };
  if (t === "fill") return { "fill-color": P.landuse };
  if (t === "symbol") {
    const c = /water/.test(id) ? P.waterLabel : /highway-name-major/.test(id) ? P.majorLabel
      : /highway|road/.test(id) ? P.roadLabel : /label_(city|town|state|village)/.test(id) ? P.placeLabel : P.label;
    return { "text-color": c, "text-halo-color": P.halo, "text-halo-width": 1.2 };
  }
  if (t !== "line") return {};
  if (id === "park_outline") return { "line-color": P.park };
  if (id.startsWith("waterway")) return { "line-color": P.water };
  if (id.startsWith("boundary")) return { "line-color": P.boundary };
  if (/rail/.test(id)) return { "line-color": P.rail };
  if (/aeroway/.test(id)) return { "line-color": P.roadMinor };
  if (/casing/.test(id)) return { "line-color": /motorway/.test(id) ? P.motorwayCasing : P.casing };
  if (/motorway/.test(id)) return { "line-color": P.motorway };
  if (/trunk_primary/.test(id)) return { "line-color": P.roadMajor };
  if (/secondary_tertiary/.test(id)) return { "line-color": P.road };
  if (/path_pedestrian/.test(id)) return { "line-color": P.path };
  return { "line-color": P.roadMinor };
}

let baseStyle = null;
async function themedStyle(theme) {
  baseStyle ??= await (await fetch(STYLE_URL)).json();
  const s = structuredClone(baseStyle), P = PALETTE[theme];
  s.layers = s.layers.filter((l) => !DROP.test(l.id));
  for (const l of s.layers) l.paint = { ...(l.paint || {}), ...paintFor(l, P) };
  return s;
}

// Every grid line spans the whole frame, so fading each line near both ends fades the grid out at its border.
const gridGradient = (P) => ["interpolate", ["linear"], ["line-progress"], 0, P.gridClear, 0.16, P.grid, 0.84, P.grid, 1, P.gridClear];

function gridGeo(dlat, dlon) {
  const [lo0, la0, lo1, la1] = FRAME;
  const i0 = Math.floor(la0 / dlat), i1 = Math.ceil(la1 / dlat), j0 = Math.floor(lo0 / dlon), j1 = Math.ceil(lo1 / dlon);
  const lines = [];
  for (let i = i0; i <= i1; i++) lines.push([[j0 * dlon, i * dlat], [j1 * dlon, i * dlat]]);
  for (let j = j0; j <= j1; j++) lines.push([[j * dlon, i0 * dlat], [j * dlon, i1 * dlat]]);
  return { type: "FeatureCollection", features: lines.map((c) => ({ type: "Feature", geometry: { type: "LineString", coordinates: c } })) };
}

// 0/25/50/75/100th percentiles, kept strictly increasing (a MapLibre interpolate requirement)
export function percentiles(values) {
  const v = [...values].sort((a, b) => a - b);
  if (!v.length) return [];
  const q = [0, 0.25, 0.5, 0.75, 1].map((p) => v[Math.round(p * (v.length - 1))]);
  return q.filter((x, i) => i === 0 || x > q[i - 1]);
}

export async function mountHomeMap(container, { theme, leftPad, rightPad = 0, onCellClick }) {
  if (!window.maplibregl) throw new Error("map library did not load (offline?)");
  const style = await themedStyle(theme);
  const map = new maplibregl.Map({
    container, style, center: [-73.94, 40.705], zoom: 10, minZoom: 8.5, maxZoom: 18, maxBounds: [[-75.1, 40.1], [-72.9, 41.35]],
    attributionControl: { compact: true }, dragRotate: true, pitchWithRotate: true,
    // speed: no fade-in, keep more decoded tiles in memory, skip client-side style validation and expired-tile refetches
    fadeDuration: 0, maxTileCacheSize: 1200, validateStyle: false, refreshExpiredTiles: false,
  });
  const homePad = { ...HOME_PAD, right: Math.max(HOME_PAD.right, rightPad) };
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");
  map.setPadding({ left: leftPad, top: 0, right: 0, bottom: 0 });
  map.fitBounds(NYC, { padding: homePad, duration: 0 });
  const tip = el("div", { class: "map-tip" });
  container.append(tip);
  let current = theme, data = null, stops = [], hoverId = null, heatOn = true;

  const firstSymbol = () => map.getStyle().layers.find((l) => l.type === "symbol")?.id;
  const fillColor = () => {
    const ramp = PALETTE[current].ramp;
    if (stops.length < 2) return ramp[2];
    // stops may have collapsed (ties); spread the ramp's ends over what is left
    const colors = stops.length === 5 ? ramp : stops.map((_, i) => ramp[Math.round((i * 4) / (stops.length - 1))]);
    return ["interpolate", ["linear"], ["get", "requests"], ...stops.flatMap((s, i) => [s, colors[i]])];
  };
  const visibility = () => (heatOn ? "visible" : "none");

  function addLayers() {
    if (!data) return;
    const P = PALETTE[current];
    const cells = { type: "FeatureCollection", features: data.cells.map((c, n) => ({
      type: "Feature", id: n, properties: { requests: c.requests, top: c.top_category, lat: c.lat, lon: c.lon },
      geometry: { type: "Polygon", coordinates: [[[c.j * data.dlon, c.i * data.dlat], [(c.j + 1) * data.dlon, c.i * data.dlat],
        [(c.j + 1) * data.dlon, (c.i + 1) * data.dlat], [c.j * data.dlon, (c.i + 1) * data.dlat], [c.j * data.dlon, c.i * data.dlat]]] },
    })) };
    for (const id of ["cells-hover", "cells-fill", "grid-lines"]) if (map.getLayer(id)) map.removeLayer(id);
    for (const id of ["cells", "grid"]) if (map.getSource(id)) map.removeSource(id);
    map.addSource("cells", { type: "geojson", data: cells });
    map.addSource("grid", { type: "geojson", data: gridGeo(data.dlat, data.dlon), lineMetrics: true });
    const before = map.getLayer("building") ? "building" : firstSymbol();
    map.addLayer({ id: "cells-fill", type: "fill", source: "cells", layout: { visibility: visibility() }, paint: {
      "fill-color": fillColor(), "fill-opacity": ["interpolate", ["linear"], ["zoom"], 9, 0.6, 12.5, 0.48, 14.5, 0.22, 17, 0.1] } }, before);
    map.addLayer({ id: "grid-lines", type: "line", source: "grid", paint: { "line-gradient": gridGradient(P), "line-width": 0.7 } }, firstSymbol());
    map.addLayer({ id: "cells-hover", type: "line", source: "cells", layout: { visibility: visibility() }, paint: {
      "line-color": P.hover, "line-width": ["case", ["boolean", ["feature-state", "hover"], false], 2, 0] } });
  }

  const setHover = (id) => {
    if (hoverId != null) map.setFeatureState({ source: "cells", id: hoverId }, { hover: false });
    hoverId = id;
    if (id != null) map.setFeatureState({ source: "cells", id }, { hover: true });
  };
  map.on("mousemove", "cells-fill", (e) => {
    const f = e.features[0];
    setHover(f.id);
    map.getCanvas().style.cursor = "pointer";
    tip.replaceChildren(el("b", {}, fmt.int(f.properties.requests)), el("div", { class: "muted" }, "requests in this ~1 km² cell"),
      el("div", { class: "muted" }, `Busiest category: ${fmt.title(f.properties.top)}`),
      el("div", { class: "fine" }, `${(+f.properties.lat).toFixed(3)}°N, ${Math.abs(+f.properties.lon).toFixed(3)}°W · click to zoom in`));
    tip.style.display = "block";
    // Near the right edge the card opens to the left of the cursor, clear of the map controls and theme button.
    const w = tip.offsetWidth, h = tip.offsetHeight, W = container.clientWidth, H = container.clientHeight;
    tip.style.left = `${e.point.x + 14 + w > W - 64 ? Math.max(8, e.point.x - 14 - w) : e.point.x + 14}px`;
    tip.style.top = `${Math.max(8, Math.min(e.point.y + 14, H - h - 8))}px`;
  });
  map.on("mouseleave", "cells-fill", () => { setHover(null); tip.style.display = "none"; map.getCanvas().style.cursor = ""; });
  const openCell = (p) => {
    map.flyTo({ center: [+p.lon, +p.lat], zoom: 15.4, pitch: 55, bearing: -18, speed: 0.9, curve: 1.5, essential: !REDUCED });
    onCellClick?.(p);
  };
  map.on("click", "cells-fill", (e) => openCell(e.features[0].properties));
  // Keyboard: MapLibre already pans with the arrow keys; Enter opens the cell under the centre of the view.
  map.getCanvas().addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !map.getLayer("cells-fill")) return;
    const c = map.project(map.getCenter());
    const f = map.queryRenderedFeatures([c.x, c.y], { layers: ["cells-fill"] })[0];
    if (f) openCell(f.properties);
  });
  // A / D rotate the view left / right while the map is on screen (ignored while typing in a field).
  let bearingTarget = 0; // repeated presses add up even while the previous rotation is still easing
  window.addEventListener("keydown", (e) => {
    if (!container.isConnected || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    const k = e.key.toLowerCase();
    if (k !== "a" && k !== "d") return;
    bearingTarget = (map.isMoving() ? bearingTarget : map.getBearing()) + (k === "a" ? -15 : 15);
    map.easeTo({ bearing: bearingTarget, duration: 300 });
  });
  await new Promise((r) => (map.isStyleLoaded() ? r() : map.once("style.load", r))); // layers can go in before tiles finish

  return {
    map,
    setData(grid) {
      data = grid;
      stops = percentiles(grid.cells.map((c) => c.requests));
      addLayers();
      return { stops, ramp: PALETTE[current].ramp };
    },
    async setTheme(theme) {
      current = theme;
      const P = PALETTE[theme];
      for (const l of map.getStyle().layers) {
        if (l.source === "cells" || l.source === "grid") continue;
        for (const [k, v] of Object.entries(paintFor(l, P))) try { map.setPaintProperty(l.id, k, v); } catch { /* prop n/a */ }
      }
      if (data) {
        map.setPaintProperty("cells-fill", "fill-color", fillColor());
        map.setPaintProperty("grid-lines", "line-gradient", gridGradient(P));
        map.setPaintProperty("cells-hover", "line-color", P.hover);
      }
      return P.ramp;
    },
    setHeat(on) {
      heatOn = on;
      for (const id of ["cells-fill", "cells-hover"]) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visibility());
      if (!on) { setHover(null); tip.style.display = "none"; }
    },
    flyTo(name) {
      if (!name) return map.fitBounds(NYC, { padding: homePad, pitch: 0, bearing: 0, duration: 1600 });
      map.flyTo({ ...BOROUGHS[name], pitch: 0, bearing: 0, speed: 0.8, curve: 1.4, essential: !REDUCED });
    },
    setLeftPad(px) { map.setPadding({ left: px, top: 0, right: 0, bottom: 0 }); },
    hideTip() { tip.style.display = "none"; },
  };
}
