// Deterministic motion-graphics stage. render.mjs calls window.renderAt(t) for every frame and screenshots it.
// Every style is a pure function of t, so any frame can be rendered on its own. Times are absolute seconds.
"use strict";
const VIDEO = new URLSearchParams(location.search).get("v") || "promo";
const A = "assets/";
const stageEl = document.getElementById("stage");
const CUES = [];
window.CUES = CUES;
const cue = (t, type, gain = 1) => CUES.push({ t: +t.toFixed(3), type, gain });

// ---------------------------------------------------------------- math
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, u) => a + (b - a) * u;
const E = {
  lin: (t) => t,
  out3: (t) => 1 - (1 - t) ** 3, out5: (t) => 1 - (1 - t) ** 5, in3: (t) => t ** 3, in5: (t) => t ** 5,
  io3: (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2),
  io5: (t) => (t < 0.5 ? 16 * t ** 5 : 1 - (-2 * t + 2) ** 5 / 2),
  expo: (t) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t)),
  back: (t) => { const c1 = 1.3, c3 = c1 + 1; return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2; },
  spring: (t) => 1 - Math.exp(-6.5 * t) * Math.cos(9.5 * t),
};
const pr = (t, a, d, e = E.io3) => e(clamp((t - a) / d));
// keyframes [[t, props, ease?]]: each key inherits the previous key's props; ease shapes the segment ending at it
function keys(list) { let acc = {}; return list.map(([t, p, e]) => [t, (acc = { ...acc, ...p }), e]); }
function kf(t, K) {
  if (t <= K[0][0]) return K[0][1];
  for (let i = 1; i < K.length; i++) {
    const [t1, p1, e = E.io3] = K[i];
    if (t <= t1) {
      const [t0, p0] = K[i - 1], u = e(clamp((t - t0) / (t1 - t0 || 1))), o = {};
      for (const k in p1) o[k] = typeof p1[k] === "number" && typeof p0[k] === "number" ? lerp(p0[k], p1[k], u) : p1[k];
      return o;
    }
  }
  return K[K.length - 1][1];
}

// ---------------------------------------------------------------- DOM
function $(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "style") Object.assign(n.style, v); else if (k === "class") n.className = v;
    else if (k === "html") n.innerHTML = v; else n.setAttribute(k, v);
  }
  n.append(...kids.flat().filter((x) => x != null));
  return n;
}
let pending = [];
const need = (img) => { img._ready ??= img.decode().catch(() => {}); pending.push(img._ready); };
function setSrc(img, src) { if (img._src !== src) { img._src = src; img.src = src; img._ready = null; } need(img); }

const CURSOR = '<svg viewBox="0 0 24 24" width="34" height="34"><path d="M5 3l14 8.2-6.3 1.4 3.6 6.6-2.6 1.4-3.6-6.6L5 18.6z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></svg>';
const LOGO = (size) => `<svg viewBox="0 0 32 32" width="${size}" height="${size}"><path class="lg" d="M4 4h24v24H4zM12 4v24M20 4v24M4 12h24M4 20h24" fill="none" stroke="#fff" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" pathLength="100" stroke-dasharray="100 100"/><rect class="lc" x="12" y="12" width="8" height="8" fill="#a78bfa"/></svg>`;

// ---------------------------------------------------------------- components
// A floating device screen showing one or more captured pages; (fx, fy, z) aims a camera at page coordinates.
function Screen(parent, srcs, { dpr = 2 } = {}) {
  const shadow = $("div", { class: "shadow" }), root = $("div", { class: "screen" });
  // Image sequences (map flights) draw into a canvas: an <img> src swap can reach the screen a frame late
  const imgs = srcs.map((s) => {
    const o = typeof s === "string" ? { src: s } : s;
    const i = o.seq ? $("canvas", { width: 1920, height: 1080 }) : $("img", { decoding: "sync" });
    if (o.seq) { i._ctx = i.getContext("2d"); i._loader = new Image(); }
    i._dpr = o.dpr ?? dpr; i._oy = o.oy ?? 0; i._srcWanted = A + o.src;
    return i;
  });
  const sheen = $("div", { class: "sheen" }), rim = $("div", { class: "rim" }), ripple = $("div", { class: "ripple" });
  const cursor = $("div", { class: "cursor", html: CURSOR });
  root.append(...imgs, sheen, rim, ripple, cursor);
  parent.append(shadow, root);
  const api = {
    root, imgs,
    frame(src, k = 0) { imgs[k]._srcWanted = A + src; },
    set(q) {
      const p = { x: 960, y: 540, s: 1, rx: 0, ry: 0, rz: 0, tz: 0, r: 0, o: 1, fx: 960, fy: 540, z: 1, mix: 0, blur: 0, mb: false,
        sheen: -1, sh: 0, cx: null, cy: null, co: 0, click: -1, wipe: null, zi: 0, ...q };
      p.z = Math.max(1, p.z);
      p.fx = clamp(p.fx, 960 / p.z, 1920 - 960 / p.z);  // never show past the page edges
      p.fy = Math.max(p.fy, 540 / p.z);
      const vis = p.o > 0.001;
      root.style.display = shadow.style.display = vis ? "" : "none";
      root.style.zIndex = shadow.style.zIndex = p.zi;
      if (!vis) return api;
      const rot = `rotateX(${p.rx}deg) rotateY(${p.ry}deg) rotateZ(${p.rz}deg)`;
      root.style.transform = `translate3d(${p.x - 960}px, ${p.y - 540}px, ${p.tz}px) ${rot} scale(${p.s})`;
      root.style.opacity = p.o;
      root.style.borderRadius = `${p.r}px`;
      root.style.filter = p.mb ? "url(#mb)" : p.blur > 0.05 ? `blur(${p.blur}px)` : "none";
      shadow.style.transform = `translate3d(${p.x - 960}px, ${p.y - 540 + 46 * p.s}px, ${p.tz - 2}px) ${rot} scale(${p.s * 0.95})`;
      shadow.style.opacity = p.sh * p.o;
      const base = Math.floor(p.mix + 1e-6), f = p.mix - base;
      imgs.forEach((img, k) => {
        let op = k === base ? 1 : k === base + 1 ? f : 0;
        if (p.wipe && k === p.wipe.img) { op = 1; img.style.clipPath = `circle(${p.wipe.r}px at ${p.wipe.x}px ${p.wipe.y}px)`; } else img.style.clipPath = "";
        img.style.display = op > 0.001 ? "" : "none";
        if (op <= 0.001) return;
        if (img._ctx) {
          if (img._drawn !== img._srcWanted) {
            const want = img._srcWanted, ld = img._loader;
            ld.src = want;
            pending.push(ld.decode().then(() => { img._ctx.drawImage(ld, 0, 0, 1920, 1080); img._drawn = want; }).catch(() => {}));
          }
        } else setSrc(img, img._srcWanted);
        img.style.opacity = op;
        img.style.transform = `translate(${960 - p.fx * p.z}px, ${540 - (p.fy - img._oy) * p.z}px) scale(${p.z / img._dpr})`;
      });
      sheen.style.opacity = p.sheen >= 0 && p.sheen <= 1 ? Math.sin(Math.PI * p.sheen) : 0;
      sheen.style.transform = `translateX(${(p.sheen * 2 - 1) * 110}%)`;
      if (p.cx != null && p.co > 0) {
        const sx = 960 - p.fx * p.z + p.cx * p.z, sy = 540 - p.fy * p.z + p.cy * p.z;
        cursor.style.display = ""; cursor.style.opacity = p.co;
        const press = p.click >= 0 && p.click <= 0.25 ? 0.86 : 1;
        cursor.style.transform = `translate(${sx - 6}px, ${sy - 3}px) scale(${press})`;
        ripple.style.opacity = p.click >= 0 && p.click <= 1 ? (1 - p.click) * 0.9 : 0;
        ripple.style.transform = `translate(${sx}px, ${sy}px) scale(${0.2 + Math.max(0, p.click) * 1.3})`;
      } else { cursor.style.display = "none"; ripple.style.opacity = 0; }
      return api;
    },
  };
  return api;
}

// Words that rise out of a mask one by one. Markup: *accent*, _gradient_, | line break.
function Words(parent, text, cls, style = {}) {
  const root = $("div", { class: `words ${cls}`, style });
  const items = [];
  text.split("|").forEach((line, li) => {
    if (li) root.append($("br"));
    line.trim().split(" ").forEach((w, wi) => {
      let c = "";
      const m = w.match(/^([*_])(.+)\1([.,!?:]*)$/);
      if (m) { c = m[1] === "*" ? "accent" : "grad"; w = m[2]; }
      const inner = $("span", { class: `wi ${c}` }, w);
      const mask = $("span", { class: "w" }, inner, m && m[3] ? $("span", { class: "wi" }, m[3]) : null);
      if (wi) root.append(" ");
      root.append(mask);
      items.push(mask);
    });
  });
  parent.append(root);
  return {
    root,
    at(t, tIn, tOut, { st = 0.05, d = 0.6, from = 110, blur = 10, outD = 0.45 } = {}) {
      const on = t >= tIn - 0.001 && t < tOut + outD;
      root.style.display = on ? "" : "none";
      if (!on) return;
      const v = E.io3(clamp((t - tOut) / outD));
      root.style.opacity = 1 - v;
      root.style.transform = `translateY(${-v * 26}px)`;
      root.style.filter = v > 0.01 ? `blur(${v * 8}px)` : "none";
      items.forEach((m, k) => {
        const u = E.out5(clamp((t - tIn - k * st) / d));
        for (const s of m.children) {
          s.style.transform = `translateY(${(1 - u) * from}%)`;
          s.style.opacity = u;
          s.style.filter = (1 - u) * blur > 0.1 ? `blur(${(1 - u) * blur}px)` : "none";
        }
      });
    },
  };
}

// Lower-third: numbered section pill + one sentence.
function Caption(parent, num, label, text) {
  const root = $("div", { class: "cap" });
  const pill = $("div", { class: "pill" }, $("b", {}, num), label);
  root.append(pill);
  parent.append(root);
  const line = Words(root, text, "line", { position: "relative" });
  return {
    at(t, tIn, tOut) {
      const on = t >= tIn - 0.001 && t < tOut + 0.5;
      root.style.display = on ? "" : "none";
      if (!on) return;
      const u = E.out5(clamp((t - tIn) / 0.5)), v = E.io3(clamp((t - tOut) / 0.45));
      pill.style.opacity = u * (1 - v);
      pill.style.transform = `translateY(${(1 - u) * 16 - v * 12}px)`;
      line.at(t, tIn + 0.12, tOut, { st: 0.035, d: 0.55 });
    },
  };
}

function Logo(parent, size, style = {}) {
  const root = $("div", { class: "logo", style: { position: "absolute", ...style }, html: LOGO(size) });
  const glow = $("div", { style: { position: "absolute", left: "50%", top: "50%", width: `${size * 3}px`, height: `${size * 3}px`, marginLeft: `${-size * 1.5}px`, marginTop: `${-size * 1.5}px`,
    borderRadius: "50%", background: "radial-gradient(circle, rgba(124,58,237,.55), transparent 65%)", filter: "blur(10px)", zIndex: -1 } });
  root.append(glow);
  parent.append(root);
  const path = root.querySelector(".lg"), sq = root.querySelector(".lc");
  return {
    root,
    at(draw, pop, glowA = 1, o = 1, s = 1) {
      root.style.display = o > 0.001 ? "" : "none";
      root.style.opacity = o;
      root.style.transform = `scale(${s})`;
      path.setAttribute("stroke-dashoffset", String(100 - 100 * clamp(draw)));
      sq.style.transformOrigin = "16px 16px";
      sq.style.transform = `scale(${clamp(pop, 0, 1.3)})`;
      glow.style.opacity = glowA;
    },
  };
}

function Typed(parent, text, cls, style) {
  const root = $("div", { class: `words ${cls}`, style }), span = $("span"), caret = $("span", { class: "caret" });
  root.append(span, caret); parent.append(root);
  return {
    plan(t0, cps) { for (let i = 0; i < text.length; i++) if (text[i] !== " ") cue(t0 + i / cps, "key", 0.6); },
    at(t, t0, cps, tOut) {
      const on = t < tOut + 0.45; root.style.display = on ? "" : "none"; if (!on) return;
      const n = clamp(Math.floor((t - t0) * cps), 0, text.length);
      span.textContent = text.slice(0, n);
      caret.style.opacity = n < text.length || Math.floor(t * 2.2) % 2 === 0 ? 1 : 0;
      const v = E.io3(clamp((t - tOut) / 0.45));
      root.style.opacity = 1 - v; root.style.transform = `translateY(${-v * 26}px)`;
    },
  };
}

// ---------------------------------------------------------------- scenes + frame loop
const scenes = [];
function scene(from, to, build, z = 1) {
  const root = $("div", { class: "scene", style: { zIndex: z } });
  stageEl.append(root);
  scenes.push({ from, to, root, render: build(root) });
}
const bg = { g1: document.querySelector(".g1"), g2: document.querySelector(".g2"), grid: document.getElementById("bggrid") };
let BG = (t) => ({ grid: 0.55, glow: 0.5 });
let FADE = () => 0;
const grainCanvas = document.getElementById("grain");
grainCanvas.width = 960; grainCanvas.height = 540;
Object.assign(grainCanvas.style, { inset: "0", width: "1920px", height: "1080px" });
const gctx = grainCanvas.getContext("2d");
const mbx = document.getElementById("mbx");
let MB = () => 0;

window.renderAt = async (t) => {
  pending = [];
  for (const s of scenes) {
    const on = t >= s.from && t < s.to;
    s.root.style.display = on ? "" : "none";
    if (on) s.render(t);
  }
  const b = BG(t);
  bg.g1.style.transform = `translate(${360 + 320 * Math.sin(t * 0.21)}px, ${-260 + 160 * Math.cos(t * 0.17)}px)`;
  bg.g2.style.transform = `translate(${980 + 280 * Math.cos(t * 0.15)}px, ${180 + 140 * Math.sin(t * 0.23)}px)`;
  bg.g1.style.opacity = bg.g2.style.opacity = b.glow;
  bg.grid.style.opacity = b.grid;
  bg.grid.style.transform = `translate(${(t * 7) % 96}px, ${(t * 4) % 96}px) scale(${b.gridScale ?? 1})`;
  document.getElementById("fade").style.opacity = FADE(t);
  mbx.setAttribute("stdDeviation", `${MB(t)} 0`);
  await Promise.all(pending);
};

// ---------------------------------------------------------------- helpers for both timelines
const M = () => window.MANIFEST;
const seqPlay = (scr, dir, count, t, t0, speed = 1, k = 0) => {
  const i = clamp(Math.floor((t - t0) * 30 * speed + 1e-4), 0, count - 1);  // epsilon: t = n/30 must not round down
  scr.frame(`${dir}/${String(i).padStart(4, "0")}.jpg`, k);
  return i;
};
const whip = (t, t0, d, dir) => E.in3(clamp((t - t0) / d)) * dir; // 0 -> ±1, accelerating
const arrive = (t, t0, d) => 1 - E.out5(clamp((t - t0) / d)); // 1 -> 0, decelerating

function stat(parent, num, label) {
  const root = $("div", { class: "stat", style: { top: "330px" } });
  const n = $("div", { class: "num grad" }, "0");
  root.append(n); parent.append(root);
  const l = Words(root, label, "lbl", { position: "relative", left: 0, right: 0 });
  l.root.style.display = "block";
  return {
    at(t, tIn, tOut, fmtFn, target) {
      const on = t >= tIn && t < tOut + 0.45; root.style.display = on ? "" : "none"; if (!on) return;
      const u = E.out5(clamp((t - tIn) / 0.55)), c = E.out3(clamp((t - tIn) / 0.8)), v = E.io3(clamp((t - tOut) / 0.45));
      n.textContent = fmtFn(target * c);
      n.style.transform = `scale(${0.9 + 0.1 * u}) translateY(${(1 - u) * 40 - v * 30}px)`;
      n.style.opacity = u * (1 - v);
      n.style.filter = (1 - u) * 14 + v * 8 > 0.1 ? `blur(${(1 - u) * 14 + v * 8}px)` : "none";
      l.at(t, tIn + 0.25, tOut);
    },
  };
}

// ================================================================ PROMO (45 s, 128 BPM: 24 bars)
function promo() {
  const BAR = 60 / 128 * 4;
  const b = (n) => n * BAR;
  const m = M();
  const FLY = m.mapclean_fly, EST = m.mapclean_establish, ORB = m.mapclean_orbit;
  const cur = m.mapclean_cursor;

  BG = (t) => ({ grid: t < b(8) ? 0.55 : 0.4, glow: t < b(5) ? 0.35 + 0.1 * Math.sin(t) : 0.55, gridScale: 1 + 0.04 * Math.sin(t * 0.5) });
  FADE = (t) => (t < 0.25 ? 1 - t / 0.25 : pr(t, 44.55, 0.45, E.lin));

  // 1. Hook
  scene(0, b(2), (root) => {
    const l1 = Typed(root, "Every 9 seconds,", "mid center", { top: "350px" });
    l1.plan(0.35, 14);
    const l2 = Words(root, "New York files a *311* complaint.", "big center", { top: "460px" });
    return (t) => { l1.at(t, 0.35, 14, 3.4); l2.at(t, 1.75, 3.4, { st: 0.08 }); };
  });
  cue(b(1), "kick", 0.6);
  // 2. Questions, one per bar
  const Q = ["Who should *handle* it?", "How long will it *take*?", "Will it miss its *deadline*?"];
  scene(b(2), b(5), (root) => {
    const ws = Q.map((q) => Words(root, q, "big center", { top: "470px" }));
    return (t) => ws.forEach((w, k) => w.at(t, b(2 + k) + 0.05, b(3 + k) - 0.38, { st: 0.06 }));
  });
  Q.forEach((_, k) => cue(b(2 + k), "tick"));
  // 3. Meet + lockup
  scene(b(5), b(7) + 0.2, (root) => {
    const meet = Words(root, "Meet", "mid center", { top: "490px", color: "#a8a8a4" });
    const logo = Logo(root, 132, { left: "894px", top: "300px" });
    const word = Words(root, "_CityOps_ AI", "mega center", { top: "470px" });
    const tag = Words(root, "NYC 311 · Operations", "sub center", { top: "680px" });
    return (t) => {
      meet.at(t, b(5) + 0.15, b(6) - 0.5, { d: 0.9 });
      const v = pr(t, b(7) - 0.45, 0.5);
      const o = 1 - v, s = 1 - 0.08 * v;
      logo.at(pr(t, b(6), 0.45, E.out3), pr(t, b(6) + 0.25, 0.5, E.back), 0.6 + 0.4 * Math.exp(-(t - b(6)) * 2.5), t >= b(6) ? o : 0, s);
      word.at(t, b(6) + 0.08, b(7) - 0.45, { st: 0.08, d: 0.7 });
      tag.at(t, b(6) + 0.5, b(7) - 0.45);
    };
  }, 3);
  cue(b(5), "riser", BAR);
  cue(b(6), "impact");
  // 4. Hero screen rises, then the camera pushes into its map
  scene(b(7) - 0.4, b(8) + 0.6, (root) => {
    const s = Screen(root, ["home_dark.jpg"]);
    const tag = Words(root, "Decision support for *NYC* *311*.", "sub center", { top: "975px" });
    const K = keys([
      [b(7) - 0.4, { y: 1400, s: 0.6, rx: 34, ry: 0, o: 0, sh: 0, r: 26, fx: 960, fy: 540, z: 1 }],
      [b(7) + 0.5, { y: 560, s: 0.72, rx: 12, o: 1, sh: 0.8 }, E.out5],
      [b(8) - 0.05, { y: 530, s: 0.76, rx: 6, ry: -3 }, E.io3],
      [b(8) + 0.55, { y: 540, s: 1, rx: 0, ry: 0, r: 0, sh: 0, fx: 1160, fy: 430, z: 1.85 }, E.io5],
    ]);
    return (t) => { s.set({ ...kf(t, K), sheen: (t - b(7) - 0.3) / 1.2 }); tag.at(t, b(7) + 0.45, b(8) - 0.3); };
  }, 2);
  cue(b(7) - 0.4, "whoosh", 0.7);
  cue(b(8), "whoosh");
  // 5. Map: establishing move, hover, click, the site's own fly-in, orbit
  const tHover = b(8) + 0.4 + EST / 30, tClick = tHover + 0.75, tFly = tClick + 0.08, tOrbit = tFly + FLY / 30;
  scene(b(8) + 0.35, b(13) + 0.35, (root) => {
    const s = Screen(root, [{ src: "mapclean_establish/0000.jpg", dpr: 1, seq: true }]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const t1 = Words(root, "_16.8M_ requests.", "big", { left: "110px", top: "800px" });
    const t2 = Words(root, "Every block.", "big", { left: "110px", top: "800px" });
    const t3 = Words(root, "Down to the street.", "big", { left: "110px", top: "800px" });
    return (t) => {
      const o = pr(t, b(8) + 0.35, 0.35, E.lin);
      let p = { o, fx: 960, fy: 540, z: 1 };
      if (t < tHover) seqPlay(s, "mapclean_establish", EST, t, b(8) + 0.4);
      else if (t < tFly) {
        const g = pr(t, tHover, 0.6, E.io3);
        s.frame(g < 1 ? `mapclean_establish/${String(EST - 1).padStart(4, "0")}.jpg` : "mapclean_hover.jpg");
        p = { ...p, cx: lerp(cur.x + 340, cur.x, g), cy: lerp(cur.y + 220, cur.y, g), co: pr(t, tHover, 0.2, E.lin), click: (t - tClick) / 0.45 };
      } else if (t < tOrbit) seqPlay(s, "mapclean_fly", FLY, t, tFly);
      else seqPlay(s, "mapclean_orbit", ORB, t, tOrbit, 2);  // whole-frame steps: no judder
      // exit: whip the whole map off to the left
      const w = whip(t, b(13) - 0.05, 0.4, -1);
      s.set({ ...p, x: 960 + w * 2300, mb: w !== 0 });
      shade.style.opacity = 0.9;
      t1.at(t, b(8) + 0.7, tHover - 0.2, { st: 0.07 });
      t2.at(t, tFly + 0.3, tFly + 2.2);
      t3.at(t, tOrbit - 0.6, b(13) - 0.35);
    };
  }, 2);
  cue(tClick, "click");
  cue(tFly, "whoosh", 0.8);
  cue(tOrbit - 0.5, "swell", 0.7);
  // 6. Montage: one feature per bar
  const MONT = [
    ["Triage.", "Every routing approved by a person.", "triage_selected_full.jpg", 1100, 1000, 1.0],
    ["Ask.", "Plain English in. Function and rows out.", "assistant_ask_full.jpg", 960, 760, 1.05],
    ["Cite.", "Policy answers sourced to the page.", "assistant_docs_full.jpg", 960, 960, 1.15],
    ["Analyze.", "Any month, quarter or year.", { src: "analytics_hover.jpg", oy: 404 }, 960, 900, 1.12],
    ["Verify.", "Every agency's timestamps, checked.", "quality_full.jpg", 960, 720, 1.0],
    ["Prove.", "Each model against its baseline.", "models_charts_full.jpg", 960, 749, 1.0],
  ];
  const m0 = b(13);
  scene(m0 - 0.05, b(19) + 0.1, (root) => {
    const items = MONT.map(([w, sub, src, fx, fy, z], k) => {
      const left = k % 2 === 0;
      const s = Screen(root, [src]);
      const ww = Words(root, w, "mega", left ? { left: "100px", top: "360px" } : { right: "100px", top: "360px", textAlign: "right" });
      const ss = Words(root, sub, "sub", left ? { left: "106px", top: "560px", width: "560px", whiteSpace: "normal" } : { right: "106px", top: "560px", textAlign: "right", width: "560px", whiteSpace: "normal" });
      return { s, ww, ss, left, fx, fy, z };
    });
    return (t) => {
      items.forEach((it, k) => {
        const s0 = m0 + k * BAR, s1 = s0 + BAR;
        const on = t >= s0 - 0.05 && t < s1 + 0.05;
        if (!on) { it.s.set({ o: 0 }); it.ww.at(t, 1e9, 1e9); it.ss.at(t, 1e9, 1e9); return; }
        const inn = arrive(t, s0, 0.42), out = whip(t, s1 - 0.3, 0.3, 1);
        const dir = it.left ? 1 : -1;
        const x = (it.left ? 1210 : 710) + dir * (inn * 2200) - dir * out * 2600;
        const drift = (t - s0) / BAR;
        it.s.set({ x, y: 560, s: 0.6, rx: 7, ry: it.left ? -17 : 17, r: 22, sh: 0.8, fx: it.fx, fy: it.fy, z: it.z * (1 + 0.05 * drift), mb: inn > 0.02 || out > 0.02 });
        it.ww.at(t, s0 + 0.1, s1 - 0.3, { d: 0.5 });
        it.ss.at(t, s0 + 0.28, s1 - 0.3, { st: 0.03 });
      });
    };
  }, 2);
  MONT.forEach((_, k) => { cue(m0 + k * BAR, "whoosh", 0.8); cue(m0 + k * BAR, "hit", 0.7); });
  MB = (t) => {
    let v = t >= b(13) - 0.05 && t < b(13) + 0.35 ? whip(t, b(13) - 0.05, 0.4, 1) ** 2 : 0;
    MONT.forEach((_, k) => {
      const s0 = m0 + k * BAR;
      if (t >= s0 && t < s0 + 0.42) v = Math.max(v, arrive(t, s0, 0.42) ** 2);
      if (t >= s0 + BAR - 0.3 && t < s0 + BAR) v = Math.max(v, whip(t, s0 + BAR - 0.3, 0.3, 1) ** 2);
    });
    return Math.min(70, 120 * v);
  };
  // 7. Stats
  scene(b(19), b(22), (root) => {
    const S = [
      [stat(root, "0.71", "breach-risk AUC · simple baseline: 0.49"), (v) => v.toFixed(2), 0.71],
      [stat(root, "75%", "of injected spikes caught, at 1% false alarms"), (v) => `${Math.round(v)}%`, 75],
      [stat(root, "100%", "of routing decisions approved by a person"), (v) => `${Math.round(v)}%`, 100],
    ];
    return (t) => S.forEach(([s, f, v], k) => s.at(t, b(19 + k) + 0.05, b(20 + k) - 0.3, f, v));
  }, 3);
  [19, 20, 21].forEach((k) => cue(b(k), "hit"));
  // 8. Outro: screens pull back into an arc, collapse into the logo
  const OUT = ["home_dark.jpg", "triage_top.jpg", "analytics_full.jpg", "models_charts_full.jpg", "assistant_docs_full.jpg"];
  scene(b(22), 45, (root) => {
    const ss = OUT.map((src) => Screen(root, [src]));
    const logo = Logo(root, 120, { left: "900px", top: "290px" });
    const word = Words(root, "_CityOps_ AI", "mega center", { top: "440px" });
    const tag = Words(root, "NYC 311, decoded.", "mid center", { top: "640px", color: "#d6d3e0" });
    const fine = Words(root, "Decision support on NYC Open Data · Independent project", "small center", { top: "770px" });
    const tC = b(22) + 1.35;
    return (t) => {
      ss.forEach((s, i) => {
        const k = i - 2, back = pr(t, b(22), 1.3, E.out3), col = pr(t, tC, 0.5, E.in3);
        s.set({ zi: 10 - Math.abs(k), x: lerp(960 + k * 470, 960, col), y: 540, tz: lerp(500, -Math.abs(k) * 300, back) - col * 400, ry: -k * 20 * (1 - col), rx: 4,
          s: lerp(0.42, 0.34, back) * (1 - col * 0.9), r: 22, o: pr(t, b(22), 0.25, E.lin) * (1 - col), sh: 0.7, fy: 540 });
      });
      logo.at(pr(t, tC + 0.25, 0.45, E.out3), pr(t, tC + 0.45, 0.5, E.back), 0.8, t >= tC + 0.2 ? 1 : 0);
      word.at(t, tC + 0.35, 1e9, { st: 0.08, d: 0.7 });
      tag.at(t, tC + 0.8, 1e9);
      fine.at(t, tC + 1.15, 1e9, { st: 0.02 });
    };
  }, 3);
  cue(b(22), "whoosh", 0.8);
  cue(b(22) + 1.35, "impact");
  return 45;
}

// ================================================================ WALKTHROUGH (112 s, 120 BPM: 56 bars of 2 s)
function walkthrough() {
  const m = M(), T = m.targets, D = m.triage_detail;
  const FLY = m.mapui_fly, ORB = m.mapui_orbit, cur = m.mapui_cursor;
  BG = (t) => ({ grid: 0.5, glow: 0.5 });
  FADE = (t) => (t < 0.3 ? 1 - t / 0.3 : pr(t, 111.4, 0.6, E.lin));
  MB = () => 0;
  const mbs = [];  // [t0, t1, fn] motion-blur windows
  MB = (t) => { for (const [a, z, f] of mbs) if (t >= a && t < z) return f(t); return 0; };

  // Intro
  scene(0, 6.3, (root) => {
    const logo = Logo(root, 128, { left: "896px", top: "250px" });
    const word = Words(root, "_CityOps_ AI", "mega center", { top: "420px" });
    const sub = Words(root, "Product walkthrough", "mid center", { top: "610px", color: "#d6d3e0" });
    const fine = Words(root, "NYC 311 operations, end to end", "small center", { top: "730px" });
    return (t) => {
      const v = pr(t, 5.6, 0.55);
      logo.at(pr(t, 0.4, 1.0, E.io3), pr(t, 1.2, 0.5, E.back), 0.8, 1 - v, 1 - 0.1 * v);
      word.at(t, 1.3, 5.6, { st: 0.1, d: 0.8 });
      sub.at(t, 2.1, 5.6);
      fine.at(t, 2.7, 5.6, { st: 0.03 });
    };
  }, 3);
  cue(1.3, "impact", 0.7);

  // 01 Home
  scene(5.8, 16.5, (root) => {
    const s = Screen(root, ["home_dark.jpg"]);
    const c1 = Caption(root, "01", "Home", "A live map of *16.8M* service requests.");
    const c2 = Caption(root, "01", "Home", "Snapshot, boroughs and every workspace, one click away.");
    const shade = $("div", { class: "capbg" }); root.insertBefore(shade, root.firstChild.nextSibling);
    const K = keys([
      [5.8, { y: 1400, s: 0.6, rx: 34, ry: 0, o: 0, sh: 0, r: 26, fx: 960, fy: 540, z: 1, mix: 0 }],
      [6.9, { y: 560, s: 0.72, rx: 12, ry: -6, o: 1, sh: 0.8 }, E.out5],
      [8.6, { y: 535, s: 0.75, rx: 6, ry: -3 }, E.io3],
      [9.5, { y: 540, s: 1, rx: 0, ry: 0, r: 0, sh: 0 }, E.io5],
      [12.4, { z: 1.04, fx: 960, fy: 540 }, E.lin],
      [13.6, { z: 1.7, fx: 570, fy: 620 }, E.io5],
      [15.3, { z: 1.78, fx: 570, fy: 660 }, E.lin],
      [16.2, { z: 1, fx: 960, fy: 540 }, E.io5],
    ]);
    return (t) => {
      s.set({ ...kf(t, K), sheen: (t - 6.4) / 1.3 });
      shade.style.opacity = pr(t, 9.4, 0.5) * (1 - pr(t, 15.4, 0.5));
      c1.at(t, 9.7, 12.3); c2.at(t, 13.4, 15.4);
    };
  }, 2);
  cue(5.8, "whoosh", 0.7); cue(9.5, "swoosh", 0.6); cue(12.5, "whoosh", 0.5);

  // 02 Map: hover, click, fly-in, orbit
  const tClick = 19.0, tFly = 19.1, tOrbit = tFly + FLY / 30, tMapEnd = 30.6;
  scene(16.4, tMapEnd + 0.4, (root) => {
    const s = Screen(root, ["home_dark.jpg", { src: "mapui_hover.jpg", dpr: 1, seq: true }]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "02", "Map", "Hover any cell: request count and busiest category.");
    const c2 = Caption(root, "02", "Map", "Click a cell to fly down to street level, in 3-D.");
    const c3 = Caption(root, "02", "Map", "Press A or D to rotate. The map keeps your view.");
    const c4 = Caption(root, "02", "Map", "See where complaints cluster, then inspect the block behind them.");
    const keysEl = $("div", { style: { position: "absolute", right: "130px", bottom: "120px", zIndex: 31 } },
      $("span", { class: "keycap" }, "A"), $("span", { class: "keycap" }, "D"));
    root.append(keysEl);
    return (t) => {
      let p = { fx: 960, fy: 540, z: 1, mix: 1 };
      if (t < tFly) {
        const g = pr(t, 16.8, 1.4, E.io3);
        s.frame("mapui_hover.jpg", 1);
        p = { ...p, mix: g < 1 ? 0 : 1, cx: lerp(cur.x + 420, cur.x, g), cy: lerp(cur.y + 300, cur.y, g), co: pr(t, 16.6, 0.3, E.lin), click: (t - tClick) / 0.45 };
      } else if (t < tOrbit) seqPlay(s, "mapui_fly", FLY, t, tFly, 1, 1);
      else seqPlay(s, "mapui_orbit", ORB, t, tOrbit, 1, 1);  // real speed, holds the last frame
      // exit: zoom through the street into the next page
      const x = pr(t, tMapEnd - 0.3, 0.7, E.in3);
      s.set({ ...p, s: 1 + x * 0.9, blur: x * 18, o: 1 - x });
      shade.style.opacity = (1 - x) * 0.95;
      c1.at(t, 16.7, 18.8); c2.at(t, 19.5, tOrbit - 0.2); c3.at(t, tOrbit + 0.2, tOrbit + 3.6); c4.at(t, tOrbit + 4.0, tMapEnd - 0.4);
      const kOn = t >= tOrbit + 0.2 && t < tOrbit + 4.1;
      keysEl.style.display = kOn ? "" : "none";
      if (kOn) {
        const a = E.out5(clamp((t - tOrbit - 0.3) / 0.5)) * (1 - pr(t, tOrbit + 3.6, 0.4));
        keysEl.style.opacity = a; keysEl.style.transform = `translateY(${(1 - a) * 30}px)`;
        [...keysEl.children].forEach((k, i) => { const beat = Math.floor((t - tOrbit) * 2) % 2 === i; k.style.transform = beat ? "translateY(8px)" : ""; k.style.boxShadow = beat ? "0 2px 0 #0b0910, 0 10px 30px rgba(124,58,237,.5), inset 0 1px 0 rgba(255,255,255,.15)" : ""; });
      }
    };
  }, 2);
  cue(tClick, "click"); cue(tFly, "whoosh", 0.8); cue(tOrbit, "swell", 0.6); cue(tMapEnd - 0.3, "whoosh", 0.9);

  // 03 Triage
  const dX = D.x + D.w / 2;
  scene(30.2, 44.6, (root) => {
    const s = Screen(root, ["triage_full.jpg", "triage_selected_full.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "03", "Triage queue", "Suggested agency, priority tier and breach risk on every ticket.");
    const c2 = Caption(root, "03", "Triage queue", "Nothing is routed until a person approves it.");
    const c3 = Caption(root, "03", "Triage queue", "Every move lands in an append-only audit log.");
    const K = keys([
      [30.2, { s: 0.82, blur: 16, o: 0, fx: 960, fy: 540, z: 1, mix: 0, co: 0, cx: 1500, cy: 1300 }],
      [30.9, { s: 1, blur: 0, o: 1 }, E.out5],
      [33.4, { fy: 560 }, E.lin],
      [35.2, { fy: 1080 }, E.io5],
      [35.4, { co: 0 }],
      [35.8, { co: 1 }, E.lin],
      [36.7, { cx: T.row[0] - 260, cy: T.row[1] }, E.io3],
      [37.0, { mix: 0 }],
      [37.35, { mix: 1 }, E.lin],
      [37.6, { co: 1 }],
      [38.2, { co: 0 }, E.lin],
      [39.6, { fx: dX, fy: D.y + 290, z: 1.62 }, E.io5],
      [41.2, { fy: D.y + 330 }, E.lin],
      [42.6, { fy: D.y + D.h - 170, z: 1.75 }, E.io5],
      [44.1, { fy: D.y + D.h - 150 }, E.lin],
    ]);
    return (t) => {
      const w = whip(t, 44.1, 0.4, -1);
      s.set({ ...kf(t, K), click: (t - 37.0) / 0.45, x: 960 + w * 2300, mb: w !== 0 });
      shade.style.opacity = pr(t, 30.9, 0.5);
      c1.at(t, 31.2, 35.0); c2.at(t, 38.0, 41.4); c3.at(t, 41.7, 44.0);
    };
  }, 2);
  mbs.push([44.1, 44.6, (t) => 70 * whip(t, 44.1, 0.4, 1) ** 2]);
  cue(30.3, "swell", 0.5); cue(37.0, "click"); cue(38.2, "whoosh", 0.5); cue(44.1, "whoosh", 0.9);

  // 04 Assistant
  scene(44.1, 60.6, (root) => {
    const s = Screen(root, ["assistant_empty.jpg", "assistant_ask_full.jpg", "assistant_docs_full.jpg", "assistant_brief_full.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "04", "Assistant", "Ask about 311 data in plain English.");
    const c2 = Caption(root, "04", "Assistant", "Every answer shows the function and rows behind it.");
    const c3 = Caption(root, "04", "Assistant", "Policy answers cite the Mayor's Management Report.");
    const c4 = Caption(root, "04", "Assistant", "A weekly briefing, written straight from SQL.");
    const K = keys([
      [44.1, { fx: 960, fy: 540, z: 1, mix: 0, co: 0, cx: 900, cy: 1000 }],
      [45.0, {}],
      [46.4, { fy: 620, z: 1.22 }, E.io5],
      [46.6, { co: 1 }, E.lin],
      [47.5, { cx: T.chip[0], cy: T.chip[1] }, E.io3],
      [47.8, { mix: 0 }],
      [48.2, { mix: 1 }, E.lin],
      [48.6, { co: 0 }, E.lin],
      [49.4, { fy: 830, z: 1.12 }, E.io5],
      [51.4, { fy: 860 }, E.lin],
      [51.9, { mix: 1, fy: 700, z: 1.0 }, E.io3],
      [52.3, { mix: 2 }, E.lin],
      [53.3, { fy: 960, z: 1.3 }, E.io5],
      [56.0, { fy: 990 }, E.lin],
      [56.5, { fy: 640, z: 1.0 }, E.io3],
      [56.9, { mix: 3 }, E.lin],
      [57.8, { fy: 580, z: 1.32 }, E.io5],
      [60.0, { fy: 590 }, E.lin],
    ]);
    return (t) => {
      const inn = arrive(t, 44.1, 0.5), w = whip(t, 60.1, 0.4, -1);
      s.set({ ...kf(t, K), click: (t - 47.8) / 0.45, x: 960 + inn * 2300 + w * 2300, mb: inn > 0.01 || w !== 0 });
      shade.style.opacity = 1;
      c1.at(t, 44.8, 47.6); c2.at(t, 48.6, 51.6); c3.at(t, 52.5, 56.2); c4.at(t, 57.1, 59.9);
    };
  }, 2);
  mbs.push([44.1, 44.6, (t) => 70 * arrive(t, 44.1, 0.5) ** 2], [60.1, 60.6, (t) => 70 * whip(t, 60.1, 0.4, 1) ** 2]);
  cue(47.8, "click"); cue(51.9, "swoosh", 0.5); cue(56.5, "swoosh", 0.5); cue(60.1, "whoosh", 0.9);

  // 05 Analytics
  scene(60.1, 76.6, (root) => {
    const s = Screen(root, ["analytics_full.jpg", "analytics_year_full.jpg", { src: "analytics_hover.jpg", oy: 404 }, "analytics_full.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "05", "Analytics", "Pick any period: 6 months, a month, a quarter or a year.");
    const c2 = Caption(root, "05", "Analytics", "Hover any week for exact values by category.");
    const c3 = Caption(root, "05", "Analytics", "Borough demand and agency resolution times.");
    const c4 = Caption(root, "05", "Analytics", "What is still open, and this week's hotspots.");
    const K = keys([
      [60.1, { fx: 960, fy: 540, z: 1, mix: 0, co: 0, cx: 1100, cy: 700 }],
      [61.0, {}],
      [62.2, { fx: 900, fy: 470, z: 1.18 }, E.io5],
      [62.4, { co: 1 }, E.lin],
      [63.2, { cx: T.year[0], cy: T.year[1] }, E.io3],
      [63.4, { mix: 0 }],
      [63.8, { mix: 1 }, E.lin],
      [64.3, { co: 0 }, E.lin],
      [65.4, { fx: 960, fy: 500, z: 1.34 }, E.io5],
      [65.9, { mix: 1 }],
      [66.9, { fy: 860, z: 1.16, mix: 2 }, E.io5],
      [69.4, { fy: 880 }, E.lin],
      [70.4, { fy: 1420, z: 1.0, mix: 3 }, E.io5],
      [72.9, { fy: 1440 }, E.lin],
      [73.9, { fy: 2170 }, E.io5],
      [76.1, { fy: 2190 }, E.lin],
    ]);
    return (t) => {
      const inn = arrive(t, 60.1, 0.5), w = pr(t, 76.1, 0.5, E.in3);
      s.set({ ...kf(t, K), click: (t - 63.4) / 0.45, x: 960 + inn * 2300, mb: inn > 0.01, s: 1 - w * 0.3, blur: w * 16, o: 1 - w });
      shade.style.opacity = 1;
      c1.at(t, 60.8, 65.2); c2.at(t, 66.6, 69.6); c3.at(t, 70.3, 73.2); c4.at(t, 73.8, 76.0);
    };
  }, 2);
  mbs.push([60.1, 60.6, (t) => 70 * arrive(t, 60.1, 0.5) ** 2]);
  cue(63.4, "click"); cue(66.0, "swoosh", 0.5); cue(70.0, "swoosh", 0.4); cue(73.5, "swoosh", 0.4); cue(76.1, "whoosh", 0.8);

  // 06 Data quality
  scene(76.3, 86.6, (root) => {
    const q1 = Words(root, "Closed is not _resolved._", "big center", { top: "400px" });
    const q2 = Words(root, "And a timestamp is not always a time.", "sub center", { top: "560px" });
    const s = Screen(root, ["quality_full.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "06", "Data quality", "Each agency's timestamps, checked before anyone quotes a duration.");
    const c2 = Caption(root, "06", "Data quality", "Only the Valid share feeds benchmarks and models.");
    const K = keys([
      [78.9, { y: 1400, s: 0.62, rx: 30, o: 0, sh: 0, r: 24, fx: 960, fy: 640, z: 1 }],
      [79.8, { y: 560, s: 0.78, rx: 10, o: 1, sh: 0.8 }, E.out5],
      [80.6, { y: 540, s: 1, rx: 0, r: 0, sh: 0 }, E.io5],
      [83.2, { fy: 660, z: 1.05 }, E.lin],
      [84.2, { fy: 1010, z: 1.28 }, E.io5],
      [86.1, { fy: 1030 }, E.lin],
    ]);
    return (t) => {
      q1.at(t, 76.5, 78.7, { st: 0.09 }); q2.at(t, 77.2, 78.7);
      const w = whip(t, 86.1, 0.4, -1);
      s.set({ ...kf(t, K), sheen: (t - 79.2) / 1.3, x: 960 + w * 2300, mb: w !== 0 });
      shade.style.opacity = pr(t, 80.3, 0.5);
      c1.at(t, 80.7, 83.8); c2.at(t, 84.2, 86.0);
    };
  }, 2);
  mbs.push([86.1, 86.6, (t) => 70 * whip(t, 86.1, 0.4, 1) ** 2]);
  cue(76.5, "hit", 0.6); cue(78.9, "whoosh", 0.7); cue(86.1, "whoosh", 0.9);

  // 07 Model evaluation
  scene(86.1, 100.6, (root) => {
    const s = Screen(root, ["models_charts_full.jpg", "models_numbers_full.jpg", "models_charts_full.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "07", "Model evaluation", "Every model against the simple rule it has to beat.");
    const c2 = Caption(root, "07", "Model evaluation", "Or the exact numbers, the difference and the raw reports.");
    const c3 = Caption(root, "07", "Model evaluation", "Limitations, stated up front.");
    const K = keys([
      [86.1, { fx: 960, fy: 559, z: 1.12, mix: 0, co: 0, cx: 900, cy: 600 }],
      [88.6, { fy: 609 }, E.lin],
      [89.6, { fy: 909 }, E.io5],
      [90.4, { fy: 929 }, E.lin],
      [91.0, { fy: 420, z: 1.1 }, E.io5],
      [91.1, { co: 1 }, E.lin],
      [91.7, { cx: T.numbers[0], cy: T.numbers[1] }, E.io3],
      [91.9, { mix: 0 }],
      [92.3, { mix: 1 }, E.lin],
      [92.8, { co: 0 }, E.lin],
      [93.5, { fy: 649, z: 1.24 }, E.io5],
      [95.4, { fy: 669 }, E.lin],
      [96.0, { fy: 2400, z: 1.05, mix: 1 }, E.in3],
      [96.05, { mix: 2 }, E.lin],
      [96.9, { fy: 3509, z: 1.05 }, E.out5],
      [100.1, { fy: 3529 }, E.lin],
    ]);
    return (t) => {
      const inn = arrive(t, 86.1, 0.5), w = pr(t, 100.1, 0.5, E.in3);
      const k = kf(t, K);
      s.set({ ...k, click: (t - 91.9) / 0.45, x: 960 + inn * 2300, mb: inn > 0.01, blur: t > 95.6 && t < 96.6 ? 6 * Math.sin(Math.PI * (t - 95.6)) : w * 16, s: 1 - w * 0.3, o: 1 - w });
      shade.style.opacity = 1;
      c1.at(t, 86.8, 90.6); c2.at(t, 92.6, 95.6); c3.at(t, 96.8, 99.9);
    };
  }, 2);
  mbs.push([86.1, 86.6, (t) => 70 * arrive(t, 86.1, 0.5) ** 2]);
  cue(91.9, "click"); cue(95.6, "whoosh", 0.6); cue(100.1, "whoosh", 0.7);

  // 08 Themes: dark to light and back, with a circular wipe from the toggle
  scene(100.2, 106.6, (root) => {
    const s = Screen(root, ["home_dark.jpg", "home_light.jpg"]);
    const shade = $("div", { class: "capbg" }); root.append(shade);
    const c1 = Caption(root, "08", "Themes", "One click switches every page between night and day.");
    const K = keys([
      [100.2, { s: 0.8, blur: 16, o: 0, co: 0, cx: 1500, cy: 700 }],
      [100.8, { s: 1, blur: 0, o: 1 }, E.out5],
      [101.0, { co: 1 }, E.lin],
      [102.0, { cx: T.toggle[0], cy: T.toggle[1] }, E.io3],
      [102.4, { co: 1 }],
      [102.8, { co: 0 }, E.lin],
    ]);
    return (t) => {
      const r1 = 2300 * pr(t, 102.15, 0.8, E.io3), r2 = 2300 * (1 - pr(t, 105.1, 0.7, E.io3));
      const wipe = t < 105.1 ? { img: 1, r: r1, x: T.toggle[0], y: T.toggle[1] } : { img: 1, r: r2, x: T.toggle[0], y: T.toggle[1] };
      const w = pr(t, 106.0, 0.6, E.in3);
      s.set({ ...kf(t, K), wipe, click: (t - 102.1) / 0.45, s: kf(t, K).s * (1 - w * 0.4), o: kf(t, K).o * (1 - w) });
      shade.style.opacity = 0.9 * (1 - w);
      c1.at(t, 102.5, 105.2);
    };
  }, 2);
  cue(102.1, "click"); cue(102.15, "swoosh", 0.7); cue(105.1, "swoosh", 0.5);

  // Outro
  const OUT = ["home_dark.jpg", "triage_top.jpg", "assistant_docs_full.jpg", "analytics_full.jpg", "quality_full.jpg", "models_charts_full.jpg"];
  scene(106.0, 112.2, (root) => {
    const ss = OUT.map((src) => Screen(root, [src]));
    const logo = Logo(root, 116, { left: "902px", top: "268px" });
    const word = Words(root, "_CityOps_ AI", "mega center", { top: "420px" });
    const tag = Words(root, "NYC 311, decoded.", "mid center", { top: "618px", color: "#d6d3e0" });
    const fine = Words(root, "Built on NYC Open Data · Independent project, not affiliated with the City of New York", "small center", { top: "760px" });
    const tC = 108.4;
    return (t) => {
      ss.forEach((s, i) => {
        const k = i - 2.5, back = pr(t, 106.0, 2.2, E.out3), col = pr(t, tC, 0.55, E.in3);
        s.set({ zi: Math.round(10 - Math.abs(k) * 2), x: lerp(960 + k * 400, 960, col), y: 540 + Math.abs(k) * 20, tz: lerp(600, -Math.abs(k) * 260, back) - col * 400,
          ry: -k * 16 * (1 - col), rx: 5, s: lerp(0.4, 0.3, back) * (1 - col * 0.9), r: 22, o: pr(t, 106.0, 0.35, E.lin) * (1 - col), sh: 0.7, fy: 540 });
      });
      logo.at(pr(t, tC + 0.3, 0.6, E.out3), pr(t, tC + 0.6, 0.5, E.back), 0.8, t >= tC + 0.25 ? 1 : 0);
      word.at(t, tC + 0.45, 1e9, { st: 0.1, d: 0.8 });
      tag.at(t, tC + 1.0, 1e9);
      fine.at(t, tC + 1.5, 1e9, { st: 0.015 });
    };
  }, 3);
  cue(106.0, "whoosh", 0.7); cue(108.45, "impact", 0.8);
  return 112;
}

window.start = async (manifest) => {
  window.MANIFEST = manifest;
  window.DURATION = VIDEO === "walk" ? walkthrough() : promo();
  CUES.sort((a, b) => a.t - b.t);
  await document.fonts.ready;
  return { duration: window.DURATION, cues: CUES };
};
