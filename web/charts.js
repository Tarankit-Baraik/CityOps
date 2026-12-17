// Hand-rolled, dependency-free charts: line (crosshair + legend toggles), horizontal bars, grouped bars, 100% stacks.
// Colors are passed in as CSS variables (var(--s1)...) so the theme swaps them without re-rendering.
import { el, fmt, hideTip, observeResize, showTip } from "./util.js";

const NS = "http://www.w3.org/2000/svg";
const svgEl = (tag, attrs = {}) => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
};

function niceMax(v) {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((m) => m * p).find((m) => m >= v);
}

// series: [{key, label, color, values: number[]}], x: label strings (same length)
export function lineChart(root, { x, series, yFmt = fmt.compact, xFmt = (s) => s, height = 300 }) {
  const hidden = new Set();
  const legend = el("div", { class: "legend", role: "group", "aria-label": "Series (click to hide or show)" });
  series.forEach((s) => legend.append(el("button", {
    type: "button", "aria-pressed": "true",
    onclick: (e) => { hidden.has(s.key) ? hidden.delete(s.key) : hidden.add(s.key);
                      e.currentTarget.setAttribute("aria-pressed", String(!hidden.has(s.key))); draw(); },
  }, el("span", { class: "key", style: { "--c": s.color } }), s.label)));
  const box = el("div", { class: "chart" });
  root.replaceChildren(legend, box);
  let idx = null;

  function draw() {
    const W = Math.max(320, box.clientWidth), H = height, m = { l: 52, r: 14, t: 10, b: 28 };
    const vis = series.filter((s) => !hidden.has(s.key));
    const max = niceMax(Math.max(1, ...vis.flatMap((s) => s.values)) / 4) * 4; // 4 even, round ticks
    const X = (i) => m.l + (x.length < 2 ? 0 : (i * (W - m.l - m.r)) / (x.length - 1));
    const Y = (v) => H - m.b - (v / max) * (H - m.t - m.b);
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, height: H, tabindex: "0", role: "img",
                               "aria-label": `Line chart, ${vis.length} series, ${x.length} points. Use arrow keys to read values.` });
    const g = svgEl("g", { class: "axis" });
    for (let k = 0; k <= 4; k++) {
      const v = (max * k) / 4, y = Y(v);
      g.append(svgEl("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: k ? "var(--grid)" : "var(--axis)", "stroke-width": 1 }));
      const t = svgEl("text", { x: m.l - 8, y: y + 4, "text-anchor": "end" }); t.textContent = yFmt(v); g.append(t);
    }
    const step = Math.max(1, Math.ceil(x.length / Math.max(2, Math.floor((W - m.l) / 90))));
    x.forEach((lab, i) => {
      if (i % step && i !== x.length - 1) return;
      if (i !== x.length - 1 && x.length - 1 - i < step * 0.6 && i % step === 0 && i !== 0) return;
      const t = svgEl("text", { x: X(i), y: H - 8, "text-anchor": i === 0 ? "start" : i === x.length - 1 ? "end" : "middle" });
      t.textContent = xFmt(lab); g.append(t);
    });
    svg.append(g);
    vis.forEach((s) => svg.append(svgEl("path", {
      d: s.values.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(""),
      fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" })));
    const cross = svgEl("g", { visibility: "hidden" });
    svg.append(cross);
    const hit = svgEl("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" });
    svg.append(hit);

    const show = (i, cx, cy) => {
      idx = i;
      cross.replaceChildren(svgEl("line", { x1: X(i), x2: X(i), y1: m.t, y2: H - m.b, stroke: "var(--text-2)", "stroke-width": 1, "stroke-dasharray": "3 3" }),
        ...vis.map((s) => svgEl("circle", { cx: X(i), cy: Y(s.values[i]), r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2 })));
      cross.setAttribute("visibility", "visible");
      const rows = vis.map((s) => ({ value: fmt.int(s.values[i]), label: s.label, color: s.color, v: s.values[i] }))
        .sort((a, b) => b.v - a.v);
      const total = vis.reduce((a, s) => a + s.values[i], 0);
      showTip(cx, cy, `${xFmt(x[i])} · total ${fmt.int(total)}`, rows);
    };
    const near = (clientX) => {
      const r = svg.getBoundingClientRect(), px = ((clientX - r.left) / r.width) * W;
      return Math.max(0, Math.min(x.length - 1, Math.round(((px - m.l) / (W - m.l - m.r)) * (x.length - 1))));
    };
    hit.addEventListener("pointermove", (e) => show(near(e.clientX), e.clientX, e.clientY));
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    svg.addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const i = Math.max(0, Math.min(x.length - 1, (idx ?? -1) + (e.key === "ArrowRight" ? 1 : -1)));
      const r = svg.getBoundingClientRect();
      show(i, r.left + (X(i) / W) * r.width, r.top + 20);
    });
    svg.addEventListener("blur", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    box.replaceChildren(svg);
  }
  observeResize(box, draw);
  draw();
}

// items: [{label, value, color?, note?}]
export function barChart(root, { items, valueFmt = fmt.int, max }) {
  const top = max ?? Math.max(1, ...items.map((d) => d.value || 0));
  root.replaceChildren(el("div", { class: "bars" }, items.map((d) => {
    const fill = el("div", { class: "fill", style: { width: `${((d.value || 0) / top) * 100}%`, "--c": d.color || "var(--s1)" } });
    const tipFn = (e) => showTip(e.clientX, e.clientY, d.label, [{ value: valueFmt(d.value), label: d.note || "", color: d.color || "var(--s1)" }]);
    const row = el("div", { class: "bar-row", tabindex: "0", onpointermove: tipFn, onpointerleave: hideTip,
                            onfocus: (e) => { const r = e.target.getBoundingClientRect(); tipFn({ clientX: r.right - 120, clientY: r.top }); }, onblur: hideTip },
      el("span", { class: "lbl", title: d.label }, d.label), el("div", { class: "track" }, fill), el("span", { class: "val" }, valueFmt(d.value)));
    return row;
  })));
}

// groups: [{label, values: [{key, label, value, color}]}]; legend built from the first group's keys
export function groupedBars(root, { groups, valueFmt = (v) => fmt.num(v, 3), max, note, legend: showLegend = true }) {
  const keys = groups[0]?.values ?? [];
  const top = max ?? Math.max(1e-9, ...groups.flatMap((g) => g.values.map((v) => v.value ?? 0)));
  const legend = el("div", { class: "legend" }, keys.map((k) => el("span", { class: "item" },
    el("span", { class: "key box", style: { "--c": k.color } }), k.label)));
  const rowsFor = (g) => g.values.map((x) => ({ value: valueFmt(x.value), label: x.label, color: x.color }));
  const focusTip = (g) => (e) => { const r = e.currentTarget.getBoundingClientRect(); showTip(r.right - 160, r.top, g.label, rowsFor(g)); };
  const body = el("div", { class: "bars gbars" }, groups.map((g) => el("div", { class: "group" },
    el("div", { class: "bar-row", tabindex: "0", "aria-label": `${g.label}: ${g.values.map((x) => `${x.label} ${valueFmt(x.value)}`).join(", ")}`,
                onfocus: focusTip(g), onblur: hideTip }, el("span", { class: "lbl", title: g.label }, g.label),
      el("div", { class: "track" }, g.values.map((v) => {
        const tipFn = (e) => showTip(e.clientX, e.clientY, g.label, g.values.map((x) => ({ value: valueFmt(x.value), label: x.label, color: x.color })));
        return el("div", { onpointermove: tipFn, onpointerleave: hideTip },
          el("div", { class: "fill", style: { width: `${((v.value ?? 0) / top) * 100}%`, "--c": v.color } }));
      })),
      el("span", { class: "val" }, g.values.map((v) => el("span", {}, valueFmt(v.value))))))));
  root.replaceChildren(showLegend ? legend : "", body, note ? el("p", { class: "fine", style: { margin: "10px 0 0" } }, note) : "");
}

// rows: [{label, parts: [{key, label, value, color}]}] — each row sums to ~1
export function stackChart(root, { rows, parts }) {
  const legend = el("div", { class: "legend" }, parts.map((p) => el("span", { class: "item" },
    el("span", { class: "key box", style: { "--c": p.color } }), p.label)));
  const shares = (r) => r.parts.filter((x) => x.value > 0).map((x) => ({ value: fmt.pct(x.value), label: x.label, color: x.color }));
  const body = el("div", { class: "bars" }, rows.map((r) => el("div", { class: "bar-row", tabindex: "0",
    "aria-label": `${r.label}: ${shares(r).map((x) => `${x.label} ${x.value}`).join(", ")}`,
    onfocus: (e) => { const b = e.currentTarget.getBoundingClientRect(); showTip(b.right - 160, b.top, r.label, shares(r)); }, onblur: hideTip },
    el("span", { class: "lbl", title: r.label }, r.label),
    el("div", { class: "stack" }, r.parts.filter((p) => p.value > 0).map((p) => el("div", {
      style: { flex: `${p.value} 0 0`, "--c": p.color },
      onpointermove: (e) => showTip(e.clientX, e.clientY, r.label, r.parts.filter((x) => x.value > 0)
        .map((x) => ({ value: fmt.pct(x.value), label: x.label, color: x.color }))),
      onpointerleave: hideTip }))),
    el("span", { class: "val" }, fmt.compact(r.total)))));
  root.replaceChildren(legend, body);
}
