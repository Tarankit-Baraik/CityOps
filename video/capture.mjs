// Captures every asset the videos use from the running site (API at $SITE, default http://127.0.0.1:8020):
//   node capture.mjs pages      page screenshots at 2x (full-page where useful)
//   node capture.mjs mapui      home page: hover a grid cell, click it, record the site's own fly-in, then orbit
//   node capture.mjs mapclean   same flight full-bleed without UI (for the promo), with an establishing move first
// Map frames are recorded under a virtual clock: performance.now() is frozen and advanced 1/30 s per frame, and
// each frame waits until its tiles have loaded, so the motion is smooth no matter how slow rendering is.
import { mkdirSync, writeFileSync } from "node:fs";
import { launch, sleep } from "./cdp.mjs";

const SITE = process.env.SITE || "http://127.0.0.1:8020";
const OUT = new URL("./assets/", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
const FPS = 30;
// Cell holding Columbus Circle / Central Park South: skyscrapers, mid-rise blocks, brownstones and the park.
const CELL = { lat: (4529 + 0.5) * 0.009, lon: (-6217 + 0.5) * 0.0119 };

const HOOKS = `(() => {
  const real = performance.now.bind(performance);
  let frozen = null;
  performance.now = () => (frozen === null ? real() : frozen);
  window.__vt = (t) => { frozen = t; };
  let lib;
  Object.defineProperty(window, "maplibregl", { configurable: true, get: () => lib, set: (v) => {
    const M = v.Map;
    v.Map = class extends M { constructor(o) { super(o); window.__map = this; } };
    lib = v;
  } });
  window.__settle = async (maxMs = 20000) => {
    const raf = () => new Promise((r) => requestAnimationFrame(() => r()));
    const m = window.__map, t0 = Date.now();
    await raf(); await raf();
    while (Date.now() - t0 < maxMs) {
      if (m.isStyleLoaded() && m.areTilesLoaded()) break;
      await new Promise((r) => setTimeout(r, 40));
    }
    m.triggerRepaint(); await raf(); await raf();
  };
})();`;

const save = (name, buf) => { writeFileSync(OUT + name, buf); console.log("wrote", name, Math.round(buf.length / 1024), "KB"); };

async function openHome(p, { clean = false, theme = "dark" } = {}) {
  await p.initScript(HOOKS + `;localStorage.setItem("cityops-theme", "${theme}");`);
  await p.goto(`${SITE}/#/`);
  await p.evaluate(`(async () => { for (let i = 0; i < 300 && !(window.__map && document.querySelector(".map-card .fine")?.textContent.includes("cells")); i++) await new Promise(r => setTimeout(r, 100)); })()`);
  if (clean) {
    await p.evaluate(`(() => {
      const s = document.createElement("style");
      s.textContent = ".rail,.home-panel,.map-card,.maplibregl-control-container,#theme-toggle{display:none!important}#view{margin-left:0!important}";
      document.head.append(s); window.__map.resize(); window.__map.setPadding({ left: 0, top: 0, right: 0, bottom: 0 });
    })()`);
  }
  await p.evaluate(`(async () => { window.__vt(1e7); await window.__settle(30000); })()`);
}

async function record(p, dir, n, step) {
  mkdirSync(OUT + dir, { recursive: true });
  for (let i = 0; i < n; i++) {
    const more = await step(i);
    writeFileSync(`${OUT}${dir}/${String(i).padStart(4, "0")}.jpg`, await p.shot({ quality: 90 }));
    if (i % 30 === 0) console.log(dir, i);
    if (more === false) return i + 1;
  }
  return n;
}

// Advance the frozen clock by one frame and wait for the map (and its tiles) to catch up.
const tick = (p, i) => p.evaluate(`(async () => { window.__vt(1e7 + ${i + 1} * ${1000 / FPS}); await window.__settle(); return window.__map.isMoving(); })()`);

async function flight(p, dir, { orbitFrames }) {
  const pt = await p.evaluate(`(() => { const r = document.getElementById("map").getBoundingClientRect(); const q = window.__map.project([${CELL.lon}, ${CELL.lat}]); return { x: r.left + q.x, y: r.top + q.y }; })()`);
  await p.mouse("mouseMoved", pt.x, pt.y);
  await p.evaluate(`window.__settle()`);
  save(`${dir}_hover.jpg`, await p.shot({ quality: 92 }));
  writeFileSync(`${OUT}${dir}_cursor.json`, JSON.stringify(pt));
  await p.mouse("mousePressed", pt.x, pt.y, "left");
  await p.mouse("mouseReleased", pt.x, pt.y, "left");
  // keep the cell outline during the fly-in but not the hover card, which would otherwise freeze on screen
  await p.evaluate(`(() => { const s = document.createElement("style"); s.textContent = ".map-tip{display:none!important}"; document.head.append(s); })()`);
  // the site's own click handler starts map.flyTo; record until the camera stops, plus a short hold
  let stopped = -1;
  const fly = await record(p, `${dir}_fly`, 400, async (i) => {
    const moving = await tick(p, i);
    if (!moving && stopped < 0) stopped = i;
    return stopped < 0 || i < stopped + 6;
  });
  const cam = await p.evaluate(`(() => { const m = window.__map; return { bearing: m.getBearing(), pitch: m.getPitch(), zoom: m.getZoom() }; })()`);
  await p.mouse("mouseMoved", 5, 5); // move off the map so no tooltip follows into the orbit
  // slow orbit around the district: bearing sweep, slight push-in and tilt
  await record(p, `${dir}_orbit`, orbitFrames, async (i) => {
    const u = i / (orbitFrames - 1), e = u * u * (3 - 2 * u);
    await p.evaluate(`(async () => { window.__map.jumpTo({ bearing: ${cam.bearing} + ${e} * 52, pitch: ${cam.pitch} + ${e} * 8, zoom: ${cam.zoom} + ${e} * 0.35 }); await window.__settle(); })()`);
  });
  console.log(dir, "fly frames", fly, cam);
}

// Rects of the cards and key elements, in page coordinates, so the stage can aim its camera at them.
const RECTS = `(() => { const out = {}; const add = (k, e) => { if (!e) return; const r = e.getBoundingClientRect();
  out[k] = { x: Math.round(r.x), y: Math.round(r.y + scrollY), w: Math.round(r.width), h: Math.round(r.height) }; };
  document.querySelectorAll("section.card").forEach((c, i) => add("card:" + (c.querySelector("h2")?.textContent || i).slice(0, 40), c));
  [".page-head", ".tiles", ".chart", ".answer", ".cite", ".triage", ".detail", ".flow", ".limits", ".filters", ".home-panel",
   ".stats", ".boroughs", ".map-card", "tbody tr", ".chips", ".legend-defs", "#tip"].forEach((s) => add(s, document.querySelector(s)));
  return { scrollY: Math.round(scrollY), out }; })()`;
const LAYOUT = {};

async function pages(p) {
  await p.viewport(1920, 1080, 2);
  const hideToggle = `document.getElementById("theme-toggle").style.display = "none";`;
  const go = async (hash, wait = 3500) => { await p.evaluate(`location.hash = "${hash}"`); await sleep(wait); };
  // wait for an answer to render instead of a fixed sleep (the API can be slow while other captures run)
  const until = (sel) => p.evaluate(`(async () => { for (let i = 0; i < 300; i++) { const e = document.querySelector("${sel}"); if (e && !/^(Thinking|Writing|Searching)/.test(e.textContent)) return true; await new Promise(r => setTimeout(r, 100)); } return false; })()`);
  await p.goto(`${SITE}/#/triage`);
  await sleep(4000);
  await p.evaluate(hideToggle);
  save("triage_top.jpg", await p.shot()); LAYOUT["triage_top"] = await p.evaluate(RECTS);
  save("triage_full.jpg", await p.shot({ full: true })); LAYOUT["triage_full"] = await p.evaluate(RECTS);
  await p.evaluate(`document.querySelector(".triage tbody tr").click()`); await sleep(2000);
  save("triage_selected_full.jpg", await p.shot({ full: true })); LAYOUT["triage_selected_full"] = await p.evaluate(RECTS);
  const sel = await p.evaluate(`(() => { const r = document.querySelector(".detail").getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, w: r.width, h: r.height }; })()`);
  writeFileSync(OUT + "triage_detail.json", JSON.stringify(sel));

  await go("#/assistant");
  save("assistant_empty.jpg", await p.shot()); LAYOUT["assistant_empty"] = await p.evaluate(RECTS);
  await p.evaluate(`[...document.querySelectorAll(".chip")].find(c => c.textContent.startsWith("Which agencies resolve")).click()`); await until(".card .table-wrap"); await sleep(800);
  save("assistant_ask_full.jpg", await p.shot({ full: true })); LAYOUT["assistant_ask_full"] = await p.evaluate(RECTS);
  await p.evaluate(`[...document.querySelectorAll(".filters .seg button")].find(b => b.textContent.startsWith("Weekly")).click()`); await sleep(500);
  await p.evaluate(`[...document.querySelectorAll(".card .btn.primary")].find(b => b.textContent.includes("briefing")).click()`); await until(".answer"); await sleep(800);
  save("assistant_brief_full.jpg", await p.shot({ full: true })); LAYOUT["assistant_brief_full"] = await p.evaluate(RECTS);
  await p.evaluate(`[...document.querySelectorAll(".filters .seg button")].find(b => b.textContent.startsWith("Policy")).click()`); await sleep(500);
  await p.evaluate(`document.querySelector(".card form button[type=submit]").click()`); await until(".cite"); await sleep(800);
  save("assistant_docs_full.jpg", await p.shot({ full: true })); LAYOUT["assistant_docs_full"] = await p.evaluate(RECTS);

  await go("#/analytics", 6000);
  save("analytics_full.jpg", await p.shot({ full: true })); LAYOUT["analytics_full"] = await p.evaluate(RECTS);
  const chart = await p.evaluate(`(() => { const b = document.querySelector(".chart svg").getBoundingClientRect(); window.scrollTo(0, b.top + scrollY - 300); return true; })()`);
  await sleep(600);
  const box = await p.evaluate(`(() => { const b = document.querySelector(".chart svg").getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; })()`);
  await p.mouse("mouseMoved", box.x + box.w * 0.62, box.y + box.h * 0.4); await sleep(400);
  save("analytics_hover.jpg", await p.shot()); LAYOUT["analytics_hover"] = await p.evaluate(RECTS);
  await p.mouse("mouseMoved", 5, 5);
  await p.evaluate(`window.scrollTo(0, 0); [...document.querySelectorAll(".filters .seg button")].find(b => b.textContent === "Year").click()`); await sleep(6000);
  save("analytics_year_full.jpg", await p.shot({ full: true })); LAYOUT["analytics_year_full"] = await p.evaluate(RECTS);
  void chart;

  await go("#/quality", 4000);
  save("quality_full.jpg", await p.shot({ full: true })); LAYOUT["quality_full"] = await p.evaluate(RECTS);
  await go("#/models", 3500);
  save("models_charts_full.jpg", await p.shot({ full: true })); LAYOUT["models_charts_full"] = await p.evaluate(RECTS);
  await p.evaluate(`[...document.querySelectorAll(".filters .seg button")].find(b => b.textContent === "Numbers").click()`); await sleep(1200);
  save("models_numbers_full.jpg", await p.shot({ full: true })); LAYOUT["models_numbers_full"] = await p.evaluate(RECTS);
  writeFileSync(OUT + "layout.json", JSON.stringify(LAYOUT, null, 1));
}

const what = process.argv[2] || "pages";
mkdirSync(OUT, { recursive: true });
const p = await launch({ port: 9333 + Math.floor(Math.random() * 500) });
try {
  if (what === "pages") {
    await pages(p);
  } else if (what === "home") {
    await p.viewport(1920, 1080, 2);
    await openHome(p);
    save("home_dark.jpg", await p.shot());
    await p.evaluate(`document.getElementById("theme-toggle").click()`);
    await p.evaluate(`window.__settle()`); await sleep(1500); await p.evaluate(`window.__settle()`);
    save("home_light.jpg", await p.shot());
  } else if (what === "targets") {
    // cursor click targets (page coordinates) for the walkthrough
    const R = (sel, txt) => `(() => { const e = [...document.querySelectorAll("${sel}")].find((x) => x.textContent.trim().startsWith("${txt}"));
      if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.x + r.width / 2), Math.round(r.y + scrollY + r.height / 2)]; })()`;
    const out = {};
    await p.goto(`${SITE}/#/assistant`); await sleep(3000);
    out.chip = await p.evaluate(R(".chip", "Which agencies resolve"));
    await p.evaluate(`location.hash = "#/analytics"`); await sleep(5000);
    out.year = await p.evaluate(R(".filters .seg button", "Year"));
    await p.evaluate(`location.hash = "#/models"`); await sleep(3000);
    out.numbers = await p.evaluate(R(".filters .seg button", "Numbers"));
    await p.evaluate(`location.hash = "#/triage"`); await sleep(3000);
    out.row = await p.evaluate(R(".triage tbody tr", ""));
    out.toggle = await p.evaluate(`(() => { const r = document.getElementById("theme-toggle").getBoundingClientRect(); return [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]; })()`);
    writeFileSync(OUT + "targets.json", JSON.stringify(out));
    console.log("targets", JSON.stringify(out));
  } else if (what === "homelight") {
    // load straight into light theme: toggling under the frozen map clock leaves MapLibre's colour transitions unfinished
    await p.viewport(1920, 1080, 2);
    await openHome(p, { theme: "light" });
    // a still needs no frozen clock: let the map run in real time until every tile is drawn
    await p.evaluate(`(async () => { window.__vt(null); await new Promise(r => setTimeout(r, 5000)); await window.__settle(30000); await new Promise(r => setTimeout(r, 1500)); })()`);
    save("home_light.jpg", await p.shot());
  } else if (what === "mapui") {
    await openHome(p);
    await flight(p, "mapui", { orbitFrames: 210 });
  } else if (what === "mapclean") {
    await openHome(p, { clean: true });
    // establishing move: the whole city, tilting and turning slightly before the dive
    const start = await p.evaluate(`(() => { const m = window.__map; m.fitBounds([[-74.26, 40.495], [-73.70, 40.915]], { padding: 60, duration: 0 }); const c = m.getCenter(); return { lng: c.lng, lat: c.lat, zoom: m.getZoom() }; })()`);
    await record(p, "mapclean_establish", 90, async (i) => {
      const u = i / 89, e = u * u * (3 - 2 * u);
      await p.evaluate(`(async () => { window.__map.jumpTo({ center: [${start.lng}, ${start.lat}], zoom: ${start.zoom} + ${e} * 0.45, pitch: ${e} * 38, bearing: ${e} * -12 }); await window.__settle(); })()`);
    });
    await flight(p, "mapclean", { orbitFrames: 270 });
  }
} finally {
  await p.close();
}
