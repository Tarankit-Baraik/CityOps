// Small shared helpers: DOM builder (textContent only, never innerHTML for data), API client, formatting,
// per-page cleanup registry, and the one shared tooltip.

export function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "style" && typeof v === "object") for (const [p, x] of Object.entries(v)) {
      if (p.startsWith("--")) n.style.setProperty(p, x); else n.style[p] = x; // custom properties need setProperty
    }
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "html") n.innerHTML = v; // only for static, author-written markup (icons)
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) n.append(kid instanceof Node ? kid : String(kid));
  return n;
}

export async function api(path, { method = "GET", params, body } = {}) {
  const url = new URL(path, location.origin);
  for (const [k, v] of Object.entries(params || {})) {
    if (v == null || v === "") continue;
    (Array.isArray(v) ? v : [v]).forEach((x) => url.searchParams.append(k, x));
  }
  const r = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {},
                               body: body ? JSON.stringify(body) : undefined });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const d = data?.detail;
    throw new Error(`${r.status}: ${typeof d === "string" ? d : JSON.stringify(d ?? r.statusText)}`);
  }
  return data;
}

const nf = new Intl.NumberFormat("en-US");
export const fmt = {
  int: (v) => (v == null ? "—" : nf.format(Math.round(v))),
  compact: (v) => (v == null ? "—" : Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(v)),
  big: (v) => (v == null ? "—" : Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 }).format(v)),
  pct: (v, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`),
  num: (v, d = 2) => (v == null ? "—" : Number(v).toFixed(d)),
  hours: (v) => (v == null ? "—" : v < 48 ? `${Number(v).toFixed(1)} h` : `${(v / 24).toFixed(1)} d`),
  date: (v) => (v ? new Date(v).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "—"),
  title: (s) => (s == null ? "Unknown" : String(s).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())),
};

// Everything a page registers here is torn down on navigation.
const disposers = [];
export const onCleanup = (fn) => disposers.push(fn);
export function cleanup() { while (disposers.length) try { disposers.pop()(); } catch { /* already gone */ } }

export function observeResize(node, fn) {
  let w = 0;
  const ro = new ResizeObserver(() => { if (node.clientWidth !== w) { w = node.clientWidth; fn(); } });
  ro.observe(node);
  onCleanup(() => ro.disconnect());
}

const tip = () => document.getElementById("tip");
export function showTip(x, y, title, rows) {
  const t = tip();
  t.replaceChildren(el("div", { class: "t" }, title),
    ...rows.map((r) => el("div", { class: "r" }, el("i", { style: { "--c": r.color || "var(--text-2)" } }), el("b", {}, r.value),
                                        el("span", {}, r.label || ""))));
  t.hidden = false;
  const { innerWidth: W, innerHeight: H } = window;
  const box = t.getBoundingClientRect();
  t.style.left = `${Math.min(x + 14, W - box.width - 8)}px`;
  t.style.top = `${Math.min(y + 14, H - box.height - 8)}px`;
}
export const hideTip = () => { tip().hidden = true; };

// Page chrome shared by every content page: eyebrow, title, lede, and (optional) the Aim / Who / How rows.
export function pageHead({ eyebrow, title, lede, aim, who, how }) {
  return el("header", { class: "page-head" },
    el("p", { class: "eyebrow" }, eyebrow), el("h1", {}, title), el("p", { class: "lede" }, lede),
    aim ? el("dl", { class: "about" },
      el("div", {}, el("dt", {}, "Aim"), el("dd", {}, aim)),
      el("div", {}, el("dt", {}, "Who uses it"), el("dd", {}, who)),
      el("div", {}, el("dt", {}, "How to use it"), el("dd", {}, how))) : null);
}

// desc: a string, or an array of short lines shown as a list
export function card(title, desc, ...body) {
  const d = Array.isArray(desc) ? el("ul", { class: "desc" }, desc.map((l) => el("li", {}, l))) : desc ? el("p", { class: "desc" }, desc) : null;
  return el("section", { class: "card" }, el("h2", {}, title), d, ...body);
}

// Answers arrive as one string with PDF hard wraps and inline [n] citations.
// Show one quoted passage per line (extractive) or one sentence per line, with [n] as small reference tags.
export function answerBox(text) {
  const t = String(text ?? "No answer.").replace(/\s*\n\s*/g, " ").trim();
  const lines = /^\[\d+\]/.test(t) ? t.split(/\s(?=\[\d+\]\s)/) : t.split(/(?<=[.!?])\s+(?=[A-Z“"(])/);
  return el("div", { class: "answer" }, lines.map((l) => el("p", {},
    l.split(/(\[\d+\])/).map((p) => (/^\[\d+\]$/.test(p) ? el("span", { class: "ref", title: `Source ${p}` }, p.slice(1, -1)) : p)))));
}

// Column legend: [[term, meaning], ...]
export function legendDefs(pairs) {
  return el("dl", { class: "legend-defs" }, pairs.map(([t, d]) => el("div", {}, el("dt", {}, t), el("dd", {}, d))));
}

// columns: [{key, label, num?, fmt?, bar?: maxValue}]
export function table(rows, columns, { caption, onRow, selected } = {}) {
  const head = el("tr", {}, columns.map((c) => el("th", { class: c.num ? "num" : null, scope: "col" }, c.label)));
  const body = rows.map((r, i) => el("tr", {
    class: onRow ? "clickable" : null, tabindex: onRow ? "0" : null, "aria-current": selected?.(r) ? "true" : null,
    onclick: onRow ? () => onRow(r, i) : null,
    onkeydown: onRow ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onRow(r, i); } } : null,
  }, columns.map((c) => {
    const v = r[c.key];
    const text = c.fmt ? c.fmt(v, r) : v ?? "—";
    const td = el("td", { class: c.num ? "num" : null });
    if (c.bar && typeof v === "number") td.append(el("span", { class: "inbar", style: { width: `${Math.max(2, (v / c.bar) * 90)}px` } }));
    td.append(text instanceof Node ? text : String(text));
    return td;
  })));
  return el("div", { class: "table-wrap" }, el("table", {}, caption ? el("caption", { class: "sr-only" }, caption) : null,
    el("thead", {}, head), el("tbody", {}, body)));
}

export function seg(options, value, onChange, label) {
  const wrap = el("div", { class: "seg", role: "group", "aria-label": label });
  const set = (v) => { [...wrap.children].forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v))); };
  options.forEach(([v, text]) => wrap.append(el("button", { type: "button", "data-v": v, onclick: () => { set(v); onChange(v); } }, text)));
  set(value);
  return wrap;
}

export const ICONS = {
  triage: '<svg viewBox="0 0 24 24"><path d="M4 5h16M4 12h10M4 19h6"/><circle cx="18" cy="17" r="3"/></svg>',
  assistant: '<svg viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/><path d="M8 10h8M8 13h5"/></svg>',
  analytics: '<svg viewBox="0 0 24 24"><path d="M3 20h18"/><path d="m4 15 5-5 4 3 7-7"/></svg>',
  quality: '<svg viewBox="0 0 24 24"><path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>',
  models: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/></svg>',
  arrow: '<svg viewBox="0 0 24 24"><path d="M7 17 17 7M8 7h9v9"/></svg>',
  sun: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>',
  moon: '<svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>',
};
