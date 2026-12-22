// Rebuilds every image the README uses, so its pictures and numbers stay tied to the project's own data.
//   node docs/readme/build.mjs            (API running on :8000 for the banner; ffmpeg and Chrome installed)
//   node docs/readme/build.mjs results    one part only: banner | results | strips | icons | shots | videos | poster
// shots, videos and poster read video/assets and video/out, which are git-ignored: make them first with video/*.mjs.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { launch } from "../../video/cdp.mjs";

const OUT = fileURLToPath(new URL(".", import.meta.url)), ROOT = join(OUT, "../..");
const TMP = mkdtempSync(join(tmpdir(), "cityops-readme-"));
const API = process.env.API || "http://127.0.0.1:8000";
const only = process.argv[2];
const json = (p) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const ffmpeg = (...a) => execFileSync("ffmpeg", ["-v", "error", "-y", ...a], { stdio: "inherit" });

// ---------- HTML to WebP through headless Chrome ----------
const HEAD = `<!doctype html><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=block" rel="stylesheet">
<style>* { box-sizing: border-box; margin: 0 } body { background: #0a0a0a; color: #f2f2f0; overflow: hidden;
  font: 400 17px/1.45 Inter, sans-serif; -webkit-font-smoothing: antialiased; font-feature-settings: "ss01", "cv11"; }</style>`;
async function render(name, width, height, html, quality = 88) {
  const page = await launch({ width, height, scale: 2, port: 9900 + Math.floor(Math.random() * 90) });
  try {
    writeFileSync(join(TMP, name + ".html"), HEAD + html);
    await page.goto(pathToFileURL(join(TMP, name + ".html")).href);
    await page.evaluate("document.fonts.ready.then(() => window.draw?.())");
    writeFileSync(join(TMP, name + ".png"), await page.shot({ format: "png" }));
  } finally { await page.close(); }
  ffmpeg("-i", join(TMP, name + ".png"), "-c:v", "libwebp", "-quality", String(quality), join(OUT, name + ".webp"));
}
const MARK = `<svg width="34" height="34" viewBox="3 3 26 26"><path d="M4 4h24v24H4zM12 4v24M20 4v24M4 12h24M4 20h24" fill="none" stroke="#fff" stroke-width="1.5" stroke-linejoin="round"/><rect x="12" y="12" width="8" height="8" fill="#a78bfa"/></svg>`;

// ---------- Banner: one column per ~1 km² map cell, height = 311 requests in the last six months ----------
async function banner() {
  const { cells } = await fetch(`${API}/api/v1/analytics/grid?start=2026-05-01&end=2026-11-01`).then((r) => r.json());
  await render("banner", 1280, 560, `<style>
    canvas { position: absolute; inset: 0; width: 1280px; height: 560px }
    .name { position: absolute; left: 56px; top: 48px; display: flex; gap: 14px; align-items: center; font-size: 24px; font-weight: 600; letter-spacing: -.02em }
    h1 { position: absolute; left: 53px; top: 118px; font-size: 64px; line-height: 1.02; font-weight: 500; letter-spacing: -.045em }
    p { position: absolute; left: 56px; bottom: 42px; width: 420px; color: #a8a8a4; font-size: 15px }</style>
    <canvas width="2560" height="1120"></canvas>
    <div class="name">${MARK}CityOps AI</div><h1>Every complaint,<br>routed, ranked<br>and measured.</h1>
    <p>Each column is about 1 km² of New York. Its height is the number of 311 requests, May to October 2026.</p>
    <script>
    const cells = ${JSON.stringify(cells.map((c) => [c.i, c.j, c.requests]))};
    window.draw = () => {
      const g = document.querySelector("canvas").getContext("2d"); g.scale(2, 2);
      const max = Math.max(...cells.map((c) => c[2]));
      const A = -24 * Math.PI / 180, cos = Math.cos(A), sin = Math.sin(A), S = 18.2, PITCH = .56, H = 150, CX = 788, CY = 334;
      const i0 = 4522, j0 = -6217;                                   // grid centre: lower Manhattan
      const P = (x, y, z = 0) => { const a = x * cos - y * sin, b = x * sin + y * cos; return [CX + a * S, CY - b * S * PITCH - z]; };
      const RAMP = [[0, 40, 26, 78], [.12, 76, 29, 149], [.38, 124, 58, 237], [.7, 196, 181, 253], [1, 245, 243, 255]];
      const color = (t, k = 1) => { let n = 1; while (RAMP[n][0] < t) n++; const [p, q] = [RAMP[n - 1], RAMP[n]], u = (t - p[0]) / (q[0] - p[0]);
        return "rgb(" + [1, 2, 3].map((c) => Math.round((p[c] + (q[c] - p[c]) * u) * k)).join() + ")"; };
      const face = (pts, fill) => { g.beginPath(); pts.forEach((p, n) => n ? g.lineTo(...p) : g.moveTo(...p)); g.closePath(); g.fillStyle = fill; g.fill(); };
      const depth = ([i, j]) => (j - j0) * sin + (i - i0) * cos;
      const e = .06;                                                 // gap between columns
      for (const [i, j, n] of cells.sort((a, b) => depth(b) - depth(a))) {
        const x0 = j - j0 + e, x1 = j - j0 + 1 - e, y0 = i - i0 + e, y1 = i - i0 + 1 - e, t = n / max, h = 1.5 + t * H;
        const side = (a, b, k) => { const p = P(...a, h), q = P(...a), s = g.createLinearGradient(0, p[1], 0, q[1]);
          s.addColorStop(0, color(t * .62, k)); s.addColorStop(1, color(t * .15, k * .7)); face([p, P(...b, h), P(...b), q], s); };
        side([x0, y0], [x1, y0], .8);                               // south face
        side([x0, y0], [x0, y1], .5);                               // west face
        face([P(x0, y0, h), P(x1, y0, h), P(x1, y1, h), P(x0, y1, h)], color(t));
      }
    };</script>`, 90);
}

// ---------- Results: model against the baseline it has to beat (numbers read from reports/*.json) ----------
async function results() {
  const d = json("reports/duration_eval.json").test.sla_risk.auc, a = json("reports/anomaly_eval.json").spike_injection.recall["k=8"];
  const t = json("reports/textclf_ablation.json").variants, q = json("reports/sim_eval.json").runs;
  const router = (m) => json(`reports/assistant_split_${m}.json`).added.tool_and_args_accuracy;
  const f2 = (v) => v.toFixed(2), pct = (v) => (v * 100).toFixed(1) + "%";
  const bar = (v, max, text, who, model) => `<div class="b"><i style="width:${(v / max) * 100}%" class="${model ? "m" : ""}"></i><b>${text}</b><span>${who}</span></div>`;
  const row = (title, sub, bars) => `<div class="r"><div><h3>${title}</h3><small>${sub}</small></div><div>${bars.join("")}</div></div>`;
  const score = (title, sub, m, mw, b, bw) => row(title, sub, [bar(m, 1.5, f2(m), mw, 1), bar(b, 1.5, f2(b), bw)]);
  const queue = (title, sub, k) => row(title, sub, [bar(q[k].tiered.breach_rate, .74, pct(q[k].tiered.breach_rate), "CityOps tiers", 1),
    bar(q[k].deadline.breach_rate, .74, pct(q[k].deadline.breach_rate), "earliest deadline"), bar(q[k].fifo.breach_rate, .74, pct(q[k].fifo.breach_rate), "arrival order")]);
  await render("results", 1280, 450, `<style>
    body { display: grid; grid-template-columns: 1fr 1fr; gap: 64px; padding: 44px 52px 0 }
    h2 { font-size: 25px; font-weight: 500; letter-spacing: -.025em } h2 + p { color: #a8a8a4; margin: 2px 0 26px }
    .r { display: grid; grid-template-columns: 196px 1fr; gap: 20px; margin-bottom: 26px; align-items: center }
    h3 { font-size: 17px; font-weight: 500; line-height: 1.25 } small { display: block; margin-top: 3px; font-size: 14px; line-height: 1.35; color: #a8a8a4 }
    .b { display: flex; align-items: center; gap: 9px; height: 26px; white-space: nowrap; font-size: 15px }
    .b i { height: 16px; background: #6b6b66; border-radius: 0 4px 4px 0; flex: none } .b i.m { background: #8b5cf6 }
    .b b { font-weight: 600; font-variant-numeric: tabular-nums } .b span { color: #a8a8a4 }
    .key { display: flex; gap: 22px; font-size: 15px; color: #a8a8a4; margin-top: 34px } .key i { display: inline-block; width: 14px; height: 14px; border-radius: 3px; margin-right: 8px; vertical-align: -2px }</style>
    <section><h2>Scores from 0 to 1</h2><p>Higher is better</p>
    ${score("Deadline-breach risk", "AUC on 2025 requests", d.model, "model", d.baseline, "segment history")}
    ${score("Unusual spikes caught", "Recall at 1% false alarms", a.z_ewma, "EWMA", a.z_simple, "trailing z-score")}
    ${score("Problem type from text", "Right one in the top 3", t["template+gemini (production)"].handwritten_type_top3_accuracy, "with Gemini text", t.template.handwritten_type_top3_accuracy, "templates only")}
    ${score("Question to query", "The keyword rules win", router("gemini"), "Gemini router", router("keyword"), "keyword rules")}
    </section><section><h2>Tickets that miss their simulated deadline</h2><p>Lower is better, replay of March 2025</p>
    ${queue("5% less capacity", "Our tiers do best", "capacity_x0.95")}
    ${queue("Normal capacity", "The deadline rule wins", "capacity_x1")}
    <div class="key"><span><i style="background:#8b5cf6"></i>CityOps</span><span><i style="background:#6b6b66"></i>Baseline</span></div></section>`, 92);
}

// ---------- Section strips: 58 months of one complaint category, darker cell = more requests ----------
function strips() {
  const monthly = json("demo/data.json").monthly, months = [...new Set(monthly.map((r) => r.month))].sort();
  for (const cat of ["heat_hot_water", "noise", "snow_ice", "water_sewer", "trees", "parking"]) {
    const by = Object.fromEntries(monthly.filter((r) => r.category === cat).map((r) => [r.month, r.requests]));
    const max = Math.max(...Object.values(by));
    const rects = months.map((m, n) => `<rect x="${n * 20 + 1}" y="1" width="18" height="18" rx="2" fill-opacity="${(0.1 + 0.9 * (by[m] ?? 0) / max).toFixed(2)}"/>`);
    writeFileSync(join(OUT, `strip-${cat}.svg`), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${months.length * 20} 20" fill="#7c3aed">${rects.join("")}</svg>\n`);
  }
}

// ---------- Icons: same 24 px grid and stroke as the web app's icon set ----------
function icons() {
  const set = {
    closed: `<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2M4 4l16 16"/>`,
    duplicate: `<rect x="4" y="4" width="11" height="11" rx="2"/><path d="M19 9v8a2 2 0 0 1-2 2H9"/>`,
    text: `<path d="M4 5h16v11H9l-5 4z"/><path d="m9.5 8.5 5 5M14.5 8.5l-5 5"/>`,
    route: `<circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="5.5" r="2.5"/><path d="M8 18.5h7a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h7"/>`,
    risk: `<circle cx="12" cy="13" r="8"/><path d="M12 8.5V13l3 2M9.5 2.5h5"/>`,
    triage: `<path d="M4 5h16M4 12h10M4 19h6"/><circle cx="18" cy="17" r="3"/>`,
    approve: `<circle cx="9.5" cy="8" r="4"/><path d="M2.5 20.5c0-4 3-6.5 7-6.5 1.6 0 3 .4 4.2 1.1M15 18.5l2.5 2.5 4.5-5"/>`,
    hotspot: `<path d="M3 20h18"/><path d="m3.5 15 4-2 3 1.5L14 4l3 9.5 3.5-1"/>`,
    assistant: `<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12.5h5"/>`,
  };
  for (const [name, body] of Object.entries(set)) writeFileSync(join(OUT, "icons", name + ".svg"),
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#8b5cf6" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${body}</svg>\n`);
}

// ---------- Screenshots: 16:10 crops of the 4K captures ----------
function shots() {
  for (const [name, src, crop] of [["triage", "triage_selected_full", "3150:1969:420:1150"], ["assistant", "assistant_docs_full", "2656:1660:668:865"],
    ["analytics", "analytics_hover", "2656:1660:668:270"], ["quality", "quality_full", "2656:1660:668:645"]])
    ffmpeg("-i", join(ROOT, `video/assets/${src}.jpg`), "-vf", `crop=${crop},scale=1600:-2:flags=lanczos`, "-c:v", "libwebp", "-quality", "86", join(OUT, `shot-${name}.webp`));
}

// ---------- Videos: under 10 MB each (GitHub's free attachment limit), a silent preview loop and a still for reduced motion ----------
function videos() {
  const src = (n) => join(ROOT, "video/out", n);
  for (const [name, file, rate] of [["promo", "CityOps_Promo_45s_1080p.mp4", "1550k"], ["walkthrough", "CityOps_Walkthrough_112s_1080p.mp4", "570k"]]) {
    const v = ["-i", src(file), "-vf", "hqdn3d=1.5:1.5:4:4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-b:v", rate, "-passlogfile", join(TMP, name)];
    ffmpeg(...v, "-preset", "medium", "-pass", "1", "-an", "-f", "null", "-");
    ffmpeg(...v, "-preset", "slow", "-pass", "2", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", join(OUT, name + ".mp4"));
  }
  const cuts = [[15.1, 23.6], [25, 25.9], [30.6, 31.6], [43.7, 45]];
  const f = cuts.map(([a, b], n) => `[0]trim=${a}:${b},setpts=PTS-STARTPTS[v${n}]`).join(";") + ";" + cuts.map((_, n) => `[v${n}]`).join("") + `concat=n=${cuts.length},fps=12,scale=960:-2:flags=lanczos`;
  ffmpeg("-i", src("CityOps_Promo_45s_1080p.mp4"), "-filter_complex", f, "-c:v", "libwebp_anim", "-quality", "52", "-compression_level", "6", "-loop", "0", "-an", join(OUT, "promo-preview.webp"));
  ffmpeg("-ss", "17.6", "-i", src("CityOps_Promo_45s_1080p.mp4"), "-frames:v", "1", "-vf", "scale=1280:-2", "-c:v", "libwebp", "-quality", "82", join(OUT, "promo-still.webp"));
}

// GitHub serves repository MP4s as downloads, so the poster shows a download arrow, not a play button.
async function poster() {
  await render("walkthrough-poster", 1280, 480, `<style>
    img { position: absolute; left: 520px; top: 54px; width: 900px; border-radius: 12px; outline: 1px solid rgba(255,255,255,.12) }
    h1 { position: absolute; left: 56px; top: 52px; font-size: 56px; line-height: 1.04; font-weight: 500; letter-spacing: -.045em }
    .play { position: absolute; left: 56px; bottom: 56px; display: flex; align-items: center; gap: 20px; font-size: 20px; color: #a8a8a4 }
    .play svg { width: 84px; height: 84px }</style>
    <img src="${pathToFileURL(join(ROOT, "video/assets/home_dark.jpg")).href}"><h1>Walk through<br>every screen</h1>
    <div class="play"><svg viewBox="0 0 84 84"><circle cx="42" cy="42" r="42" fill="#7c3aed"/><path d="M42 26v29M30 44l12 12 12-12" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>1 min 52 s, 9 MB</div>`);
}

const parts = { banner, results, strips, icons, shots, videos, poster };
if (only && !parts[only]) throw new Error(`unknown part "${only}": use ${Object.keys(parts).join(" | ")}`);
for (const [name, run] of Object.entries(parts)) if (!only || only === name) { await run(); console.log("built", name); }
