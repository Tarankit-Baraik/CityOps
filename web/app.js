// CityOps web frontend: hash router, theme, and the six pages. Talks only to the FastAPI service on the same origin.
import { barChart, groupedBars, lineChart, stackChart } from "./charts.js";
import { BOROUGHS, mountHomeMap } from "./map.js";
import { answerBox, api, card, cleanup, el, fmt, hideTip, ICONS, legendDefs, pageHead, seg, table } from "./util.js";

const view = document.getElementById("view");
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); view.focus(); });
const icon = (name) => el("span", { class: "ico", html: ICONS[name], "aria-hidden": "true" });
const errorBox = (e) => el("p", { class: "error", role: "alert" }, `Could not load: ${e.message}`);

// Categories keep the same colour on every page and in every period (colour follows the entity, never its rank).
const CAT_ORDER = ["parking", "noise", "housing_condition", "heat_hot_water", "sanitation", "street_sidewalk", "water_sewer"];
const catColor = (c) => (CAT_ORDER.includes(c) ? `var(--s${CAT_ORDER.indexOf(c) + 1})` : "var(--other)");

// ---------- theme ----------
const toggle = document.getElementById("theme-toggle");
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("cityops-theme", t);
  toggle.innerHTML = t === "dark" ? ICONS.sun : ICONS.moon;
  toggle.setAttribute("aria-label", `Switch to ${t === "dark" ? "light" : "dark"} theme`);
  window.dispatchEvent(new CustomEvent("themechange", { detail: t }));
}
toggle.addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
setTheme(document.documentElement.dataset.theme || "dark");

// ---------- snapshot (shared) ----------
let snapPromise;
const snapshot = () => (snapPromise ??= api("/api/v1/data/snapshot"));

// ---------- dates (UTC, ISO strings) ----------
const D = (s) => new Date(`${s}T00:00:00Z`);
const iso = (d) => d.toISOString().slice(0, 10);
const addDays = (d, n) => new Date(d.getTime() + n * 864e5);
const addMonths = (d, n) => new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + n, 1));
const mondayOnOrBefore = (d) => addDays(d, -((d.getUTCDay() + 6) % 7));
const mondayOnOrAfter = (d) => { const m = mondayOnOrBefore(d); return m < d ? addDays(m, 7) : m; };
const monthLabel = (s) => D(s).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
const dayLabel = (s) => D(s).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

// ======================================================================================================
// HOME
// ======================================================================================================
const PAGES = [
  ["triage", "Triage queue", "Review suggested routing; approve, reject and assign with a full audit trail"],
  ["assistant", "Assistant", "Plain-English questions, the weekly briefing and cited report search"],
  ["analytics", "Analytics", "Demand by period, borough and agency; backlog and unusual spikes"],
  ["quality", "Data quality", "Which agencies' timestamps support resolution-time figures"],
  ["models", "Model evaluation", "Each model against its baseline, as charts or exact numbers"],
];

// The home page and its live map are built once and kept, so returning to Home resumes the same view instantly.
let homeNode = null, onHomeShow = null;

async function home() {
  if (homeNode) { view.replaceChildren(homeNode); onHomeShow?.(); return; }
  const mapEl = el("div", { id: "map", role: "region", "aria-label": "Map of New York City: 311 requests per square-kilometre grid cell" });
  const stats = el("div", { class: "stats" }, el("div", {}, el("b", {}, "…"), el("span", {}, "Requests analysed")));
  const boroughList = el("div", { class: "boroughs", role: "group", "aria-label": "Fly the map to a borough" });
  const panel = el("aside", { class: "home-panel", "aria-label": "About CityOps" },
    el("section", {},
      el("div", { class: "brand" }, "CityOps AI", el("small", {}, "NYC 311 · Operations")),
      el("h1", { class: "hero-title" }, "Every complaint, routed, ranked and measured."),
      el("p", { class: "lede" }, "Decision support for New York City 311 service requests. CityOps suggests the responsible agency, "
        + "estimates resolution time and deadline risk, and flags unusual spikes. A person approves every routing decision."),
      el("p", { class: "emergency" }, el("b", {}, "311 is for non-emergencies. "), "In an emergency, call 911.")),
    el("section", {}, el("p", { class: "eyebrow" }, "Snapshot"), stats),
    el("section", {}, el("p", { class: "eyebrow" }, "Boroughs · open requests at snapshot end"), boroughList,
      el("p", { class: "fine", style: { margin: "8px 10px 0" } }, "Select a borough to fly to it, or a grid cell to zoom to street level with 3-D buildings. "
        + "Press A or D to rotate the map.")),
    el("section", {}, el("p", { class: "eyebrow" }, "Open a workspace"),
      el("div", { class: "links" }, PAGES.map(([r, t, d]) => el("a", { class: "link-card", href: `#/${r}` },
        icon(r), el("div", {}, el("b", {}, t), el("span", {}, d)), el("span", { class: "arrow", html: ICONS.arrow }))))),
    el("section", {}, el("p", { class: "eyebrow" }, "Who it is for"),
      el("div", { class: "who" },
        el("div", {}, el("b", {}, "Triage officers and dispatchers"), " work the queue and approve routing."),
        el("div", {}, el("b", {}, "Operations managers"), " track demand, backlog, hotspots and the weekly briefing."),
        el("div", {}, el("b", {}, "Analysts and model owners"), " check data quality and model accuracy before relying on a figure."),
        el("div", {}, el("b", {}, "NYC residents"), " generate the data through 311 calls, the 311 app and the website."))),
    el("section", {}, el("p", { class: "eyebrow" }, "How it works"),
      el("ol", { class: "steps" },
        el("li", {}, el("span", {}, el("b", {}, "Ingest. "), "16.8M NYC Open Data 311 records from 2022 onward, loaded month by month and reconciled.")),
        el("li", {}, el("span", {}, el("b", {}, "Clean. "), "Duplicates removed and every timestamp flagged (valid, date-only, bulk midnight closure…); models use valid rows only.")),
        el("li", {}, el("span", {}, el("b", {}, "Model. "), "Agency routing, resolution time, deadline risk, priority tiers, EWMA hotspots, a complaint-text classifier and report search.")),
        el("li", {}, el("span", {}, el("b", {}, "Decide. "), "Suggestions enter a queue; a person approves or rejects each one, and every change is audited.")))),
    el("section", {}, el("p", { class: "fine" }, "Data: NYC Open Data, 311 Service Requests. Independent project, not affiliated with the City of New York.")));

  const catSel = el("select", { "aria-label": "Category" }, el("option", { value: "" }, "All categories"));
  const perSel = el("select", { "aria-label": "Period" },
    [["last6", "Last 6 months"], ["last12", "Last 12 months"], ["y2025", "Year 2025"], ["all", "All (2022 →)"]].map(([v, t]) => el("option", { value: v }, t)));
  const ramp = el("div"), status = el("p", { class: "fine", style: { margin: "6px 0 0" } }, "Loading grid…");
  const cellInfo = el("div", { class: "cell-info", "aria-live": "polite", hidden: true });
  const showCell = (p) => {
    cellInfo.hidden = false;
    cellInfo.replaceChildren(el("b", {}, fmt.int(p.requests)), ` requests in the cell at ${(+p.lat).toFixed(3)}°N, ${Math.abs(+p.lon).toFixed(3)}°W · busiest: ${fmt.title(p.top)}`);
  };
  const heatBtn = el("button", { class: "btn toggle", type: "button", "aria-pressed": "true", onclick: () => {
    const on = heatBtn.getAttribute("aria-pressed") !== "true";
    heatBtn.setAttribute("aria-pressed", String(on));
    mapApi?.setHeat(on);
  } }, "Heatmap");
  const mapCard = el("div", { class: "map-card" }, el("h3", {}, "311 requests per ~1 km² cell"),
    el("div", { class: "muted small" }, "Square grid over the five boroughs, extending into New Jersey, Westchester and Nassau."),
    el("div", { class: "row" }, perSel, catSel), ramp, status, cellInfo,
    el("div", { class: "actions" }, heatBtn, el("button", { class: "btn", type: "button", onclick: () => mapApi?.flyTo(null) }, "Reset view")),
    el("p", { class: "fine", style: { margin: "8px 0 0" } }, "Keyboard: focus the map, arrows to pan, Enter to open the centre cell. ",
      el("a", { href: "#/analytics" }, "Same data as tables")));
  homeNode = el("div", { class: "home" }, mapEl, panel, mapCard);
  view.replaceChildren(homeNode);

  let mapApi = null, lastLegend = null;
  const drawRamp = (info) => {
    lastLegend = info;
    const s = info.stops;
    ramp.replaceChildren(el("div", { class: "ramp", style: { background: `linear-gradient(90deg, ${info.ramp.join(", ")})` } }),
      el("div", { class: "ramp-labels" }, el("span", {}, `fewer · ${fmt.compact(s[0] ?? 0)}`),
        el("span", {}, `median ${fmt.compact(s[Math.floor(s.length / 2)] ?? 0)}`), el("span", {}, `${fmt.compact(s.at(-1) ?? 0)} · more`)));
  };

  snapshot().then(async (s) => {
    const end = D(s.max_created.slice(0, 10));
    const endEx = iso(addDays(end, 1));
    const periods = { last6: [iso(addMonths(end, -5)), endEx], last12: [iso(addMonths(end, -11)), endEx], y2025: ["2025-01-01", "2026-01-01"], all: [null, null] };
    stats.replaceChildren(
      el("div", {}, el("b", {}, fmt.compact(s.rows)), el("span", {}, "requests analysed")),
      el("div", {}, el("b", {}, `${s.min_created.slice(0, 4)}–${s.max_created.slice(0, 4)}`), el("span", {}, `through ${fmt.date(s.max_created.slice(0, 10))}`)));
    api("/api/v1/analytics/unresolved", { params: { area: "borough", limit: 10 } }).then((rows) => {
      const total = rows.reduce((a, r) => a + r.unresolved, 0);
      stats.append(el("div", {}, el("b", {}, fmt.compact(total)), el("span", {}, "open at snapshot end")));
      boroughList.replaceChildren(...rows.filter((r) => BOROUGHS[r.area]).map((r) => el("button", {
        type: "button", "aria-pressed": "false",
        onclick: (e) => { [...boroughList.children].forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); mapApi?.flyTo(r.area); },
      }, fmt.title(r.area.toLowerCase()), el("span", { class: "num" }, fmt.int(r.unresolved)), el("span", { class: "arrow", html: ICONS.arrow }))));
    }).catch((e) => boroughList.replaceChildren(errorBox(e)));
    api("/api/v1/analytics/hotspots", { params: { limit: 500 } }).then((rows) => {
      const latest = rows[0]?.week;
      stats.append(el("div", {}, el("b", {}, fmt.int(rows.filter((r) => r.week === latest).length)), el("span", {}, `hotspots, week of ${dayLabel(String(latest).slice(0, 10))}`)));
    }).catch(() => {});
    api("/api/v1/analytics/volume", { params: { group_by: "category", limit: 50 } }).then((rows) =>
      catSel.append(...rows.filter((r) => r.category && r.requests > 1000).map((r) => el("option", { value: r.category }, fmt.title(r.category)))));

    try {
      const pad = () => (innerWidth > 760 ? panel.getBoundingClientRect().right - mapEl.getBoundingClientRect().left + 10 : 0);
      // Home view keeps NYC clear of the map card in the top-right corner.
      const cardPad = innerWidth > 760 ? mapCard.offsetWidth + 28 : 0;
      mapApi = await mountHomeMap(mapEl, { theme: document.documentElement.dataset.theme, leftPad: pad(), rightPad: cardPad, onCellClick: showCell });
      // These listeners live as long as the kept home page; the map updates even while another page is open.
      window.addEventListener("themechange", async (e) => { const r = await mapApi.setTheme(e.detail); if (lastLegend) drawRamp({ ...lastLegend, ramp: r }); });
      window.addEventListener("resize", () => { if (homeNode.isConnected) mapApi.setLeftPad(pad()); });
      onHomeShow = () => { mapApi.hideTip(); mapApi.setLeftPad(pad()); };
      let gridSeq = 0; // a slower reply for an earlier selection must not replace the current one
      const load = async () => {
        const n = ++gridSeq;
        status.textContent = "Loading grid…";
        const [start, endP] = periods[perSel.value];
        try {
          const g = await api("/api/v1/analytics/grid", { params: { start, end: endP, category: catSel.value } });
          if (n !== gridSeq) return;
          if (!g.cells.length) { status.textContent = "No cells with at least 10 requests for this selection."; }
          drawRamp(mapApi.setData(g));
          if (g.cells.length) status.textContent = `${fmt.int(g.cells.length)} cells · ${fmt.int(g.cells.reduce((a, c) => a + c.requests, 0))} requests · cells under ${g.min_n} hidden`;
        } catch (e) { if (n === gridSeq) status.textContent = `Grid failed: ${e.message}`; }
      };
      perSel.addEventListener("change", load);
      catSel.addEventListener("change", load);
      await load();
    } catch (e) {
      mapEl.append(el("div", { class: "map-error" }, `Map unavailable: ${e.message}. Other pages are unaffected.`));
      status.textContent = "Map tiles need an internet connection.";
    }
  }).catch((e) => panel.prepend(el("section", {}, errorBox(e), el("p", { class: "fine" }, "Start the API: uvicorn cityops.api:app"))));
}

// ======================================================================================================
// TRIAGE QUEUE
// ======================================================================================================
const NEXT = { Suggested: ["Approved", "Rejected"], Approved: ["Assigned"], Rejected: ["Assigned"], Assigned: ["In Progress"], "In Progress": ["Resolved", "Escalated"] };
const STATES = ["Suggested", "Approved", "Rejected", "Assigned", "In Progress", "Resolved", "Escalated", "All"];
const tierTag = (p) => (p ? el("span", { class: `tag ${p.toLowerCase()}` }, p) : "—");

async function triage() {
  const tableBox = el("div"), detail = el("section", { class: "card detail", "aria-live": "polite" },
    el("h2", {}, "Ticket"), el("p", { class: "desc" }, "Select a ticket in the queue to see its suggestion, reasons, allowed next steps and audit log."));
  let state = "Suggested", selectedId = null;

  const classifyOut = el("div");
  const text = el("textarea", { maxlength: "1000", placeholder: "e.g. no heat in my building since friday, kids are freezing", "aria-label": "Complaint text" });
  const classify = el("form", { class: "form-grid", onsubmit: async (e) => {
    e.preventDefault();
    if (text.value.trim().length < 3) return;
    classifyOut.replaceChildren(el("p", { class: "muted small" }, "Classifying…"));
    try {
      const r = await api("/api/v1/requests/classify", { method: "POST", body: { text: text.value } });
      classifyOut.replaceChildren(
        r.needs_human_triage ? el("p", { class: "notice" }, `Low confidence (top probability under ${r.confidence_threshold}): needs human triage.`) : "",
        table(r.recommendations, [{ key: "complaint_type", label: "Problem type" }, { key: "agency", label: "Agency" },
          { key: "probability", label: "Probability", num: true, fmt: (v) => fmt.pct(v), bar: 1 }], { caption: "Top 3 problem types" }),
        el("p", { class: "fine" }, r.note));
    } catch (err) { classifyOut.replaceChildren(errorBox(err)); }
  } }, text, el("div", {}, el("button", { class: "btn primary", type: "submit" }, "Suggest problem type")), classifyOut);

  const day = el("input", { type: "date", value: "2025-03-03", "aria-label": "Day to replay" });
  const n = el("input", { type: "number", min: "1", max: "200", value: "25", "aria-label": "How many requests", style: { width: "90px" } });
  const importMsg = el("p", { class: "fine", role: "status" });
  const importer = el("form", { class: "form-grid", onsubmit: async (e) => {
    e.preventDefault();
    importMsg.textContent = "Importing…";
    try {
      const r = await api("/api/v1/tickets/import", { method: "POST", body: { day: day.value, limit: +n.value } });
      importMsg.textContent = `Created ${r.created} tickets (already-imported requests are skipped).`;
      loadQueue();
    } catch (err) { importMsg.replaceChildren(el("span", { class: "error-msg", role: "alert" }, err.message)); }
  } }, el("div", { class: "form-row" }, el("label", {}, "Replay requests created on", day), el("label", {}, "How many", n),
    el("button", { class: "btn primary", type: "submit" }, "Import as new tickets")), importMsg);

  view.replaceChildren(el("div", { class: "page wide" },
    pageHead({ eyebrow: "Workspace · Triage queue", title: "Triage queue",
      lede: "Incoming requests with a suggested agency, a priority tier and a deadline-breach risk. No request is routed until a person approves it.",
      aim: "Turn incoming requests into an ordered, explained worklist so urgent and at-risk tickets are handled first.",
      who: "311 dispatchers and agency triage officers.",
      how: "Import a past day or classify a complaint. Select a ticket, review the suggestion and its reasons, then approve, reject (reason required), assign, start, resolve or escalate it." }),
    el("section", { class: "card" }, el("h2", {}, "How tickets move"),
      el("p", { class: "desc" }, "Every move is checked against these allowed steps and written to an append-only audit log."),
      el("div", { class: "flow" }, el("span", {}, "Suggested"), "→", el("span", {}, "Approved / Rejected"), "→", el("span", {}, "Assigned"), "→",
        el("span", {}, "In Progress"), "→", el("span", {}, "Resolved / Escalated")),
      legendDefs([["P1", "Hazard problem types: signals, water mains, sewers, fallen trees, electrical, elevators, asbestos and similar."],
        ["P2", "Model breach risk of 25% or more, or a recent hotspot in the same community board."], ["P3", "All other requests."]])),
    el("div", { class: "triage" },
      card("Queue", "Sorted by priority tier, then by the model's probability of missing the simulated deadline.",
        el("div", { class: "filters", style: { position: "static", padding: "0 0 12px" } },
          seg(STATES.map((s) => [s, s]), state, (v) => { state = v; loadQueue(); }, "Ticket state")),
        tableBox,
        legendDefs([["Suggested", "Agency that handled most requests of this problem type in the 12 months before the request."],
          ["Confidence", "That agency's historical share. Below 80%, the ticket is flagged for human triage."],
          ["Breach risk", "Model probability that the request closes after its simulated SLA."],
          ["Sim. SLA", "90th-percentile historical resolution time for the segment; a planning assumption, not an official target."]])),
      detail),
    card("Classify a new complaint", "Free text is scored by a local TF-IDF model (no LLM) and is not stored.", classify),
    card("Replay a past day", "Loads real historical requests as new tickets, using only the information available when each was created.", importer)));

  let showAll = false;
  async function loadQueue() {
    tableBox.classList.add("loading");
    try {
      const all = await api("/api/v1/tickets", { params: state === "All" ? {} : { state } });
      const rows = showAll ? all : all.slice(0, 25);
      const more = all.length > rows.length
        ? el("button", { class: "btn", type: "button", style: { marginTop: "10px" }, onclick: () => { showAll = true; loadQueue(); } }, `Show all ${all.length} tickets`) : null;
      tableBox.replaceChildren(rows.length ? table(rows, [
        { key: "id", label: "#", num: true }, { key: "priority", label: "Tier", fmt: tierTag },
        { key: "complaint_type", label: "Problem type" }, { key: "borough", label: "Borough", fmt: (v) => fmt.title(v?.toLowerCase()) },
        { key: "suggested_agency", label: "Suggested" }, { key: "confidence", label: "Confidence", num: true, fmt: (v) => fmt.pct(v, 0) },
        { key: "sla_breach_probability", label: "Breach risk", num: true, fmt: (v) => fmt.pct(v, 0) },
        { key: "simulated_sla_hours", label: "Sim. SLA", num: true, fmt: fmt.hours },
        ...(state === "All" ? [{ key: "state", label: "State" }] : []),
      ], { caption: "Ticket queue", onRow: (r) => openTicket(r.id), selected: (r) => r.id === selectedId })
        : el("p", { class: "notice" }, `No tickets in “${state}”. Import a past day below to create some.`), more ?? "");
    } catch (e) { tableBox.replaceChildren(errorBox(e)); }
    tableBox.classList.remove("loading");
  }

  async function openTicket(id) {
    selectedId = id;
    tableBox.querySelectorAll("tbody tr").forEach((tr) => tr.toggleAttribute("aria-current", tr.firstChild.textContent === String(id)));
    try {
      const t = await api(`/api/v1/tickets/${id}`);
      const reasons = JSON.parse(t.priority_reasons || "[]");
      const options = NEXT[t.state] || [];
      const to = el("select", { "aria-label": "Move to" }, options.map((o) => el("option", {}, o)));
      const actor = el("input", { type: "text", value: "dispatcher", maxlength: "50" });
      const reason = el("input", { type: "text", maxlength: "500", placeholder: "Required for Rejected / Escalated" });
      const agency = el("input", { type: "text", maxlength: "20", placeholder: "Required when assigning after a rejection" });
      const msg = el("p", { class: "error-msg", role: "alert" });
      detail.replaceChildren(
        el("h2", {}, `#${t.id} · ${t.complaint_type}`),
        el("p", { class: "desc" }, `${fmt.title(t.borough?.toLowerCase())} · created ${t.created_local}`),
        el("div", { class: "chips", style: { marginBottom: "10px" } }, tierTag(t.priority), el("span", { class: "tag" }, t.state),
          t.needs_human_triage ? el("span", { class: "tag p2" }, "needs human triage") : ""),
        legendDefs([["Suggested", `${t.suggested_agency ?? "none"} (historical share ${fmt.pct(t.confidence, 0)}, ${t.model_version})`],
          ["Breach risk", fmt.pct(t.sla_breach_probability, 0)], ["Simulated SLA", fmt.hours(t.simulated_sla_hours)],
          ["Why this tier", reasons.join("; ") || "—"]]),
        options.length ? el("form", { class: "form-grid", style: { marginTop: "14px" }, onsubmit: async (e) => {
          e.preventDefault();
          try {
            await api(`/api/v1/tickets/${id}/transition`, { method: "POST", body: { to_state: to.value, actor: actor.value, reason: reason.value || null, agency: agency.value || null } });
            await loadQueue(); openTicket(id);
          } catch (err) { msg.textContent = err.message; }
        } }, el("label", {}, "Move to", to), el("label", {}, "Your name", actor), el("label", {}, "Reason", reason), el("label", {}, "Agency", agency),
          el("div", {}, el("button", { class: "btn primary", type: "submit" }, "Apply")), msg) : el("p", { class: "notice" }, "Final state: no further moves."),
        el("h2", { style: { margin: "18px 0 8px", fontSize: "15px" } }, "Audit log"),
        table(t.history, [{ key: "at", label: "When" }, { key: "actor", label: "Who" }, { key: "from_state", label: "From" }, { key: "to_state", label: "To" }, { key: "reason", label: "Reason" }], { caption: "Audit log" }));
    } catch (e) { detail.replaceChildren(errorBox(e)); }
  }
  loadQueue();
}

// ======================================================================================================
// ASSISTANT
// ======================================================================================================
const EXAMPLES = ["Which community boards have the most unresolved noise complaints?", "How long does a Water System complaint take?",
  "Which agencies resolve requests fastest?", "Show the latest hotspots", "How many requests were there per month in 2025?",
  "Which boroughs have the most open requests past their SLA?"];
const MMR_URL = "https://www.nyc.gov/assets/operations/downloads/pdf/mmr2026/2026_mmr.pdf";
const DOC_EXAMPLES = ["What is the pothole repair target?", "How many calls came in to the NYC HOPE hotline in FY26?",
  "What share of immediate-priority tree work did Parks finish on time?", "How long did NYCHA take to re-occupy vacant apartments?"];

function modeSeg(options, onChange) { let v = options[0][0]; return [seg(options, v, (x) => { v = x; onChange?.(x); }, "Mode"), () => v]; }

async function assistant() {
  const panes = { ask: askPane(), brief: briefPane(), docs: docsPane() };
  const holder = el("div", {}, panes.ask);
  view.replaceChildren(el("div", { class: "page" },
    pageHead({ eyebrow: "Workspace · Assistant", title: "Operations assistant",
      lede: "Plain-English questions answered by fixed, tested analytics functions; an automated weekly briefing; and cited search over the Mayor's Management Report.",
      aim: "Answer operational questions quickly, with no free-form SQL and no invented figures. Every answer shows the function and rows behind it.",
      who: "Operations managers, supervisors and analysts preparing briefings or checking agency targets.",
      how: "Choose a tab, then type a question or select an example. Keyword mode runs locally. Gemini mode sends the question to Google's API, so do not enter personal data." }),
    el("div", { class: "filters" }, seg([["ask", "Ask the data"], ["brief", "Weekly briefing"], ["docs", "Policy documents"]], "ask",
      (v) => holder.replaceChildren(panes[v]), "Assistant tool")),
    holder));
}

function askPane() {
  const [modeCtl, mode] = modeSeg([["keyword", "Keyword (local)"], ["gemini", "Gemini"]]);
  const q = el("input", { type: "text", value: EXAMPLES[0], maxlength: "500", style: { width: "100%" }, "aria-label": "Question" });
  const out = el("div");
  const ask = async () => {
    out.replaceChildren(el("p", { class: "muted small" }, "Thinking…"));
    try {
      const r = await api("/api/v1/assistant/query", { method: "POST", body: { question: q.value, mode: mode() } });
      const rows = Array.isArray(r.result) ? r.result : r.result ? [r.result] : [];
      const cols = rows[0] ? Object.keys(rows[0]).filter((k) => typeof rows[0][k] !== "object").map((k) => ({ key: k, label: fmt.title(k), num: typeof rows[0][k] === "number", fmt: typeof rows[0][k] === "number" ? (v) => (Number.isInteger(v) ? fmt.int(v) : fmt.num(v, 2)) : undefined })) : [];
      out.replaceChildren(answerBox(r.answer || r.reason),
        r.refused ? el("p", { class: "notice" }, `Refused: ${r.reason ?? "outside the allowed functions"}`) :
          el("div", {}, el("p", { class: "fine" }, `Function: ${r.tool}(${JSON.stringify(r.args)})`),
            r.answer_check ? el("p", { class: "fine" }, `Number check: ${JSON.stringify(r.answer_check)}`) : "",
            rows.length ? table(rows.slice(0, 50), cols, { caption: "Rows behind the answer" }) : ""));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  };
  return el("div", {}, card("Ask about 311 data", ["Each question is mapped to one of six allow-listed functions: volume, unresolved_by_area, open_past_sla, agency_resolution_stats, benchmark, hotspots.",
    "Arguments are validated before any query runs.", "Anything else, including requests to change data or reveal personal data, is refused."],
    el("div", { class: "filters", style: { position: "static", padding: 0 } }, modeCtl),
    el("form", { class: "form-grid", onsubmit: (e) => { e.preventDefault(); ask(); } }, q, el("div", {}, el("button", { class: "btn primary", type: "submit" }, "Ask"))),
    el("div", { class: "chips", style: { marginTop: "10px" } }, EXAMPLES.map((x) => el("button", { class: "chip", type: "button", onclick: () => { q.value = x; ask(); } }, x))),
    out));
}

function briefPane() {
  const [modeCtl, mode] = modeSeg([["template", "Template (local)"], ["gemini", "Gemini prose"]]);
  const out = el("div");
  return card("Weekly briefing", ["Every figure comes from SQL over the latest week in the snapshot.",
    "In Gemini mode, prose containing any number not found in the data is rejected and the template is used instead."],
    el("div", { class: "filters", style: { position: "static", padding: 0 } }, modeCtl,
      el("button", { class: "btn primary", type: "button", onclick: async () => {
        out.replaceChildren(el("p", { class: "muted small" }, "Writing…"));
        try {
          const r = await api("/api/v1/summary", { params: { mode: mode() } });
          out.replaceChildren(answerBox(r.summary), r.check ? el("p", { class: "fine" }, `Number check: ${JSON.stringify(r.check)}`) : "");
        } catch (e) { out.replaceChildren(errorBox(e)); }
      } }, "Generate briefing")), out);
}

function docsPane() {
  const [modeCtl, mode] = modeSeg([["extractive", "Extractive (quotes)"], ["gemini", "Gemini (rephrased, cited)"]]);
  const q = el("input", { type: "text", value: DOC_EXAMPLES[0], maxlength: "500", style: { width: "100%" }, "aria-label": "Question about official reports" });
  const out = el("div");
  const ask = async () => {
    out.replaceChildren(el("p", { class: "muted small" }, "Searching the report…"));
    try {
      const r = await api("/api/v1/rag/query", { method: "POST", body: { question: q.value, mode: mode() } });
      out.replaceChildren(answerBox(r.answer), r.check ? el("p", { class: "fine" }, `Check: ${JSON.stringify(r.check)}`) : "",
        ...r.citations.map((c) => {
          const page = /^2026_mmr\.pdf p\.(\d+)$/.exec(c.source)?.[1];
          return el("div", { class: "cite" }, el("span", { class: "ref" }, c.n), " ",
            page ? el("a", { href: `${MMR_URL}#page=${page}`, target: "_blank", rel: "noopener" }, el("b", {}, c.source)) : el("b", {}, c.source),
            ` · score ${c.score}`, el("div", {}, c.excerpt.replace(/\s*\n\s*/g, " ").slice(0, 380) + "…"));
        }));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  };
  return card("Policy documents · Mayor's Management Report (Fiscal 2026)", ["Hybrid search (local embeddings and TF-IDF) over the full report.",
    "Answers quote the matching pages with numbered citations; each citation opens that page of the official PDF.",
    "The assistant declines when no passage scores above 0.50."],
    el("p", { class: "fine", style: { margin: "-6px 0 14px" } }, "Source: ",
      el("a", { href: MMR_URL, target: "_blank", rel: "noopener" }, "Mayor's Management Report, Fiscal 2026 (PDF, nyc.gov)")),
    el("div", { class: "filters", style: { position: "static", padding: 0 } }, modeCtl),
    el("form", { class: "form-grid", onsubmit: (e) => { e.preventDefault(); ask(); } }, q, el("div", {}, el("button", { class: "btn primary", type: "submit" }, "Search reports"))),
    el("div", { class: "chips", style: { marginTop: "10px" } }, DOC_EXAMPLES.map((x) => el("button", { class: "chip", type: "button", onclick: () => { q.value = x; ask(); } }, x))),
    out);
}

// ======================================================================================================
// ANALYTICS
// ======================================================================================================
async function analytics() {
  const s = await snapshot().catch((e) => { view.replaceChildren(el("div", { class: "page" }, errorBox(e))); return null; });
  if (!s) return;
  const last = D(s.max_created.slice(0, 10)), endEx = addDays(last, 1);
  const months = [], quarters = [], years = [];
  for (let d = D("2022-01-01"); d < endEx; d = addMonths(d, 1)) {
    months.push(iso(d));
    if (d.getUTCMonth() % 3 === 0) quarters.push(iso(d));
    if (d.getUTCMonth() === 0) years.push(iso(d));
  }
  // Defaults: the latest complete month and quarter; the current year may be partial (labelled).
  const complete = (q) => addMonths(D(q), 3) <= endEx;
  const st = { kind: "last6", month: addMonths(D(months.at(-1)), 1) <= endEx ? months.at(-1) : months.at(-2),
               quarter: quarters.filter(complete).at(-1), year: years.at(-1) };
  const picker = el("span");
  const tiles = el("div", { class: "tiles" }), lineBox = el("div"), lineDesc = el("p", { class: "desc" });
  const boroughBox = el("div"), agencyBox = el("div"), backlogBox = el("div"), hotBox = el("div");
  const areaSel = el("select", { "aria-label": "Backlog area" }, ["borough", "community_board", "council_district", "police_precinct"].map((a) => el("option", { value: a }, fmt.title(a))));
  const body = el("div");

  // A period cut short by the snapshot end is compared with the same number of days one period earlier.
  function shifted(start, end, n) {
    const full = addMonths(start, n), prevStart = addMonths(start, -n);
    return end < full ? [prevStart, addDays(prevStart, (end - start) / 864e5)] : [prevStart, start];
  }
  function period() {
    const clampEnd = (d) => (d > endEx ? endEx : d);
    const partial = (start, n, end) => (end < addMonths(start, n) ? ` (partial: through ${dayLabel(iso(addDays(end, -1)))})` : "");
    if (st.kind === "last6") {
      const start = addMonths(last, -5), end = endEx;
      return { start, end, grain: "week", label: `Last 6 months (${monthLabel(iso(start))} – ${monthLabel(iso(last))})`, prev: [addMonths(start, -6), start] };
    }
    if (st.kind === "month") {
      const start = D(st.month), end = clampEnd(addMonths(start, 1));
      return { start, end, grain: "day", label: monthLabel(st.month) + partial(start, 1, end), prev: shifted(start, end, 1) };
    }
    if (st.kind === "quarter") {
      const start = D(st.quarter), end = clampEnd(addMonths(start, 3));
      return { start, end, grain: "week", label: `Q${start.getUTCMonth() / 3 + 1} ${start.getUTCFullYear()}${partial(start, 3, end)}`, prev: shifted(start, end, 3) };
    }
    const start = D(st.year), end = clampEnd(addMonths(start, 12));
    return { start, end, grain: "month", label: `${start.getUTCFullYear()}${partial(start, 12, end)}`, prev: shifted(start, end, 12) };
  }

  function renderPicker() {
    const opts = { month: [months, monthLabel], quarter: [quarters, (q) => `Q${D(q).getUTCMonth() / 3 + 1} ${q.slice(0, 4)}`], year: [years, (y) => y.slice(0, 4)] }[st.kind];
    picker.replaceChildren(opts ? el("select", { "aria-label": `Choose ${st.kind}`, onchange: (e) => { st[st.kind] = e.target.value; load(); } },
      [...opts[0]].reverse().map((v) => el("option", { value: v, selected: v === st[st.kind] }, opts[1](v)))) : "");
  }

  let loadSeq = 0; // a slower reply for an earlier period must not replace the current one
  async function load() {
    const n = ++loadSeq;
    renderPicker();
    body.classList.add("loading");
    const p = period();
    // Weekly series keep complete Monday-to-Sunday weeks only, so partial edge weeks do not look like dips.
    const [ss, se] = p.grain === "week" ? [mondayOnOrAfter(p.start), mondayOnOrBefore(p.end)] : [p.start, p.end];
    try {
      const [series, byBorough, prevBorough, agencies] = await Promise.all([
        api("/api/v1/analytics/volume", { params: { group_by: [p.grain, "category"], start: iso(ss), end: iso(se), limit: 5000 } }),
        api("/api/v1/analytics/volume", { params: { group_by: "borough", start: iso(p.start), end: iso(p.end), limit: 20 } }),
        api("/api/v1/analytics/volume", { params: { group_by: "borough", start: iso(p.prev[0]), end: iso(p.prev[1]), limit: 20 } }),
        api("/api/v1/analytics/agencies", { params: { start: iso(p.start), end: iso(p.end) } }),
      ]);
      if (n !== loadSeq) return;
      const total = byBorough.reduce((a, r) => a + r.requests, 0), prevTotal = prevBorough.reduce((a, r) => a + r.requests, 0);
      const cats = {};
      series.forEach((r) => { cats[r.category] = (cats[r.category] || 0) + r.requests; });
      const topCat = Object.entries(cats).sort((a, b) => b[1] - a[1])[0];
      const topBoro = byBorough.find((r) => BOROUGHS[r.borough]);
      const delta = prevTotal ? total / prevTotal - 1 : null;
      tiles.replaceChildren(
        el("div", { class: "tile" }, el("div", { class: "label" }, "Requests"), el("div", { class: "value" }, fmt.big(total)), el("div", { class: "delta" }, p.label)),
        el("div", { class: "tile" }, el("div", { class: "label" }, "Change vs previous period"), el("div", { class: "value" }, delta == null ? "—" : `${delta >= 0 ? "+" : ""}${fmt.pct(delta)}`),
          el("div", { class: "delta" }, `previous: ${fmt.big(prevTotal)} (${monthLabel(iso(p.prev[0]))} – ${monthLabel(iso(addDays(p.prev[1], -1)))})`)),
        el("div", { class: "tile" }, el("div", { class: "label" }, "Largest category"), el("div", { class: "value", style: { fontSize: "24px", marginTop: "6px" } }, topCat ? fmt.title(topCat[0]) : "—"),
          el("div", { class: "delta" }, topCat && total ? `${fmt.pct(topCat[1] / series.reduce((a, r) => a + r.requests, 0))} of requests` : "")),
        el("div", { class: "tile" }, el("div", { class: "label" }, "Busiest borough"), el("div", { class: "value", style: { fontSize: "24px", marginTop: "6px" } }, topBoro ? fmt.title(topBoro.borough.toLowerCase()) : "—"),
          el("div", { class: "delta" }, topBoro ? `${fmt.int(topBoro.requests)} requests` : "")));

      const xs = [...new Set(series.map((r) => String(r[p.grain]).slice(0, 10)))].sort();
      const keys = [...CAT_ORDER, "other"];
      const vals = Object.fromEntries(keys.map((k) => [k, xs.map(() => 0)]));
      series.forEach((r) => { const k = CAT_ORDER.includes(r.category) ? r.category : "other"; vals[k][xs.indexOf(String(r[p.grain]).slice(0, 10))] += r.requests; });
      lineDesc.textContent = `${p.label}: requests per ${p.grain} for the seven largest categories, everything else in “Other”. `
        + (p.grain === "week" ? "Weeks run Monday to Sunday; only complete weeks are drawn. " : "")
        + "Hover for exact values; click a legend item to hide it.";
      if (xs.length) lineChart(lineBox, { x: xs, series: keys.map((k) => ({ key: k, label: fmt.title(k), color: catColor(k), values: vals[k] })),
        xFmt: p.grain === "month" ? monthLabel : dayLabel });
      else lineBox.replaceChildren(el("p", { class: "notice" }, "No complete weeks in this period."));

      barChart(boroughBox, { items: byBorough.map((r) => ({ label: r.borough ? fmt.title(r.borough.toLowerCase()) : "Not recorded", value: r.requests,
        note: total ? `${fmt.pct(r.requests / total)} of the period` : "", color: "var(--s1)" })) });
      const ag = agencies.slice(0, 12), maxP90 = Math.max(...ag.map((r) => r.p90_hours || 0));
      agencyBox.replaceChildren(table(ag, [{ key: "agency", label: "Agency" }, { key: "requests", label: "Requests", num: true, fmt: fmt.int },
        { key: "valid_closed", label: "Valid closed", num: true, fmt: fmt.int }, { key: "p50_hours", label: "Median (P50)", num: true, fmt: fmt.hours },
        { key: "p90_hours", label: "P90", num: true, fmt: fmt.hours, bar: maxP90 }], { caption: "Agency resolution in period" }));
    } catch (e) { if (n === loadSeq) tiles.replaceChildren(errorBox(e)); }
    if (n === loadSeq) body.classList.remove("loading");
  }

  async function loadBacklog() {
    try {
      const rows = await api("/api/v1/analytics/unresolved", { params: { area: areaSel.value, limit: 15 } });
      backlogBox.replaceChildren(table(rows, [{ key: "area", label: fmt.title(areaSel.value), fmt: (v) => v ?? "Not recorded" },
        { key: "unresolved", label: "Open requests", num: true, fmt: fmt.int, bar: rows[0]?.unresolved || 1 },
        { key: "median_age_days", label: "Median age", num: true, fmt: (v) => `${fmt.num(v, 0)} d` }], { caption: "Backlog" }));
    } catch (e) { backlogBox.replaceChildren(errorBox(e)); }
  }
  areaSel.addEventListener("change", loadBacklog);

  view.replaceChildren(el("div", { class: "page" },
    pageHead({ eyebrow: "Workspace · Analytics", title: "Analytics",
      lede: "Where 311 demand comes from, how it changes over time, how quickly agencies close it, and where it is accumulating.",
      aim: "Give operations one shared, period-based view of demand and performance, computed by a single tested metric layer.",
      who: "Operations managers, planners, and borough or community-board liaisons.",
      how: "Choose a period below: the last 6 months, a month, a quarter or a year. Every tile, chart and table beneath follows it. Backlog and hotspots reflect the snapshot end." }),
    el("div", { class: "filters", role: "toolbar", "aria-label": "Period" },
      seg([["last6", "Last 6 months"], ["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]], st.kind, (v) => { st.kind = v; load(); }, "Period type"),
      picker, el("span", { class: "fine" }, `Data through ${fmt.date(s.max_created.slice(0, 10))}`)),
    el("div", { id: "period-body" }, body),
    el("div", { class: "grid-2 row-gap" },
      card("Backlog: requests still open at snapshot end", "Counts complaints, not distinct problems. Median age is how long the typical open request has waited.",
        el("div", { style: { marginBottom: "10px" } }, areaSel), backlogBox),
      card("Unusual weekly increases (hotspots)", "Community board × category weeks far above their expected level. Counts are de-duplicated.", hotBox)),
    limitsCard(["data", "analytics"])));
  body.append(tiles,
    card("Requests over time by category", null, lineDesc, lineBox),
    el("div", { class: "grid-2 row-gap" },
      card("Requests by borough", "Share of the period's requests by the borough recorded on the request. Hover a bar for its share.", boroughBox),
      card("Agency resolution times", "Only requests whose open and close timestamps are trustworthy (“valid”) count toward P50/P90.", agencyBox,
        legendDefs([["P50", "Half of valid requests closed faster than this."], ["P90", "90% closed faster; the bar compares agencies."],
          ["Valid closed", "Closed requests with a usable duration (see Data quality)."]]))));

  load(); loadBacklog();
  api("/api/v1/analytics/hotspots", { params: { limit: 12 } }).then((rows) => hotBox.replaceChildren(
    table(rows, [{ key: "week", label: "Week of", fmt: (v) => dayLabel(String(v).slice(0, 10)) }, { key: "community_board", label: "Community board" },
      { key: "category", label: "Category", fmt: fmt.title }, { key: "unique_requests", label: "Requests", num: true, fmt: fmt.int },
      { key: "expected", label: "Expected", num: true, fmt: (v) => fmt.num(v, 0) }, { key: "z_ewma", label: "Score", num: true, fmt: (v) => fmt.num(v, 1) }], { caption: "Hotspots" }),
    legendDefs([["Requests", "Unique (de-duplicated) requests that week."], ["Expected", "Exponentially weighted average of earlier weeks."],
      ["Score", "Distance above expected, in noise units. Alerts start at 4.1, which gave 1% false alarms in testing."]]))).catch((e) => hotBox.replaceChildren(errorBox(e)));
}

// ======================================================================================================
// DATA QUALITY
// ======================================================================================================
const FLAGS = [["valid", "Valid", "Usable open and close times."], ["open", "Open", "Not closed at snapshot end."],
  ["date_only", "Date only", "Closed with a date but no time (DOB and others)."], ["midnight_bulk", "Midnight bulk", "Suspected batch closures at midnight."],
  ["zero", "Zero length", "Closed the same second it opened."], ["negative", "Negative", "Closed before it was created."],
  ["sentinel", "Sentinel", "Placeholder close dates such as 1900 or 2099."]];

// Project-wide limitations, grouped so each evaluation page shows the groups that apply to it.
const LIMITS = {
  data: ["Data", [
    "A fixed snapshot of NYC Open Data 311 Service Requests, not a live feed; every figure stops at the snapshot date.",
    "Counts are complaints, not distinct problems: one incident can generate many requests.",
    "“Closed” does not mean “resolved”: requests are also closed as duplicates, for lack of access, or on referral.",
    "Agencies that record date-only or midnight-batch closures have most rows excluded from resolution times, so their figures rest on fewer requests.",
    "Some rows lack a borough or coordinates; they appear as “Not recorded” or fall outside the map grid.",
  ]],
  analytics: ["Analytics", [
    "Deadlines (SLAs) are simulated as each segment's 90th-percentile historical time, not official agency targets.",
    "Hotspots are statistical alerts, not confirmed incidents; about 1% of ordinary weeks are expected to trigger one.",
    "Map cells with fewer than 10 requests are hidden to reduce noise.",
  ]],
  models: ["Models", [
    "Duration and breach-risk models were trained on 2022–2023, tuned on 2024 and tested on 2025; accuracy can drift as agency practice changes.",
    "Routing suggestions follow historical agency assignment, so they inherit any past misrouting.",
    "The queue simulation replays one month (March 2025) under assumed capacities; its results are not observed outcomes.",
    "The text classifier is trained on synthetic complaints. Only the small hand-written set measures real accuracy, so its score carries wide uncertainty.",
  ]],
  assistant: ["Assistant and report search", [
    "The keyword router covers six functions; questions phrased outside its rules are misrouted or refused.",
    "Gemini mode depends on Google's API (rate limits, availability) and its wording varies between runs; its figures are checked against the data.",
    "Report search covers one document, the Fiscal 2026 Mayor's Management Report, and its 0.50 score floor does not reject every off-topic question.",
    "Evaluation sets are small (the question counts are shown with each result above), so differences of a few points are within noise.",
  ]],
  operations: ["Operations", [
    "Not connected to City systems: tickets are created by replaying historical requests.",
    "There are no user accounts; names in the audit log are entered by hand.",
  ]],
};
const limitsCard = (keys) => card("Limitations", "Known constraints on what these figures can support.",
  el("div", { class: "limits" }, keys.map((k) => el("div", {}, el("h3", {}, LIMITS[k][0]), el("ul", {}, LIMITS[k][1].map((t) => el("li", {}, t)))))));

async function quality() {
  const chart = el("div"), tbl = el("div");
  view.replaceChildren(el("div", { class: "page" },
    pageHead({ eyebrow: "Workspace · Data quality", title: "Data quality",
      lede: "Closed is not resolved, and a timestamp is not always a time. Every request carries a flag stating whether its duration can be trusted.",
      aim: "Show, per agency, how much resolution-time data is usable before anyone quotes a duration or trains a model on it.",
      who: "Analysts and model owners, and managers who rely on resolution-time figures.",
      how: "Read each agency's bar: only the Valid segment feeds benchmarks and models. Hover a bar for exact shares; the table below lists every agency." }),
    card("Duration quality by agency (15 largest)", "Share of each agency's requests by quality flag. The figure on the right is the agency's total requests.", chart,
      legendDefs(FLAGS.map(([, l, d]) => [l, d])),
      el("p", { class: "read" }, "(Valid: higher is better. Date only, Midnight bulk, Zero length, Negative and Sentinel: lower is better, ideally near 0%. "
        + "Open: expected for recent requests; a large share points to backlog or records that are never closed.)")),
    card("All agencies", "Share of requests per flag. “Created at midnight” is counted separately: a creation time of exactly 00:00 suggests back-filled records.", tbl,
      el("p", { class: "read" }, "(Read across each row: a high Valid share means the agency's resolution times can be quoted with confidence. "
        + "Created at midnight: lower is better; a high share suggests back-filled records.)")),
    limitsCard(["data"])));
  try {
    const rows = await api("/api/v1/data/quality");
    const parts = FLAGS.map(([k, l], i) => ({ key: k, label: l, color: `var(--s${i + 1})` }));
    stackChart(chart, { parts, rows: rows.slice(0, 15).map((r) => ({ label: r.agency ?? "Not recorded", total: r.requests,
      parts: parts.map((p) => ({ ...p, value: r[p.key] })) })) });
    tbl.replaceChildren(table(rows, [{ key: "agency", label: "Agency" }, { key: "requests", label: "Requests", num: true, fmt: fmt.int },
      ...FLAGS.map(([k, l]) => ({ key: k, label: l, num: true, fmt: (v) => fmt.pct(v) })),
      { key: "created_midnight", label: "Created at midnight", num: true, fmt: (v) => fmt.pct(v) }], { caption: "Quality flags by agency" }));
  } catch (e) { chart.replaceChildren(errorBox(e)); }
}

// ======================================================================================================
// MODEL EVALUATION
// ======================================================================================================
const C = { model: "var(--s1)", base: "var(--other)", b: "var(--s2)", c: "var(--s3)" };
const pick = (o, path) => path.split(".").reduce((a, k) => (a == null ? a : a[k]), o);

function highlight(obj) {
  const esc = JSON.stringify(obj, null, 2).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return esc.replace(/("(?:\\u[a-fA-F0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g, (m) => {
    const cls = /^"/.test(m) ? (/:$/.test(m) ? "k" : "s") : /true|false|null/.test(m) ? "b" : "n";
    return `<span class="${cls}">${m}</span>`;
  });
}

// One spec per component: each has charts (visual) and rows (exact numbers). Values are read from reports/*.json.
function evalSections(R) {
  const d = R.duration_eval?.test, an = R.anomaly_eval?.spike_injection, sim = R.sim_eval?.runs, tc = R.textclf_eval, tl = R.textclf_eval_llm;
  const ab = R.textclf_ablation?.variants, ak = R.assistant_split_keyword, ag = R.assistant_split_gemini, rh = R.rag_eval_heldout, rc = R.rag_eval, rs = R.rag_heldout_split;
  const S = [];
  if (d) S.push({ title: "Resolution time and deadline-breach risk",
    desc: ["Test set: requests created in 2025, never used in training or tuning.", "Baselines: the segment's median duration, and the segment's historical breach rate.",
      "Duration error is measured on log(1 + hours), so a few very long requests do not dominate.", "Each row has its own scale."],
    read: "(MAE, median error, Brier and ECE: lower is better. AUC: higher is better; 0.5 is chance.)",
    charts: [{ groups: [
      { label: "Duration MAE, log scale", values: [{ label: "Model", value: d.p50.mae_log1p_hours.model, color: C.model }, { label: "Baseline", value: d.p50.mae_log1p_hours.baseline, color: C.base }] },
      { label: "Median absolute error, hours", values: [{ label: "Model", value: d.p50.median_abs_error_hours.model, color: C.model }, { label: "Baseline", value: d.p50.median_abs_error_hours.baseline, color: C.base }] },
      { label: "Breach-risk AUC", values: [{ label: "Model", value: d.sla_risk.auc.model, color: C.model }, { label: "Baseline", value: d.sla_risk.auc.baseline, color: C.base }] },
      { label: "Breach-risk Brier score", values: [{ label: "Model", value: d.sla_risk.brier.model, color: C.model }, { label: "Baseline", value: d.sla_risk.brier.baseline, color: C.base }] },
    ], perGroup: true }],
    rows: [["duration.mae_log1p_hours", d.p50.mae_log1p_hours.model, d.p50.mae_log1p_hours.baseline, "lower"], ["duration.median_abs_error_hours", d.p50.median_abs_error_hours.model, d.p50.median_abs_error_hours.baseline, "lower"],
      ["sla_risk.auc", d.sla_risk.auc.model, d.sla_risk.auc.baseline, "higher"], ["sla_risk.brier", d.sla_risk.brier.model, d.sla_risk.brier.baseline, "lower"], ["sla_risk.ece", d.sla_risk.ece.model, d.sla_risk.ece.baseline, "lower"]],
    raw: ["duration_eval", "baseline_eval"] });
  if (an) S.push({ title: "Hotspot detection",
    desc: ["Synthetic spikes of size k × √(expected count) were injected into real weekly counts.", "Recall is the share of injected spikes detected while false alarms are held at 1%."],
    read: "(Recall: higher is better. A larger k is a bigger, easier spike.)",
    charts: [{ groups: Object.entries(an.recall).map(([k, v]) => ({ label: `Spike ${k.replace("k=", "")}× √mean`, values: [{ label: "EWMA (used)", value: v.z_ewma, color: C.model }, { label: "Trailing z-score", value: v.z_simple, color: C.base }] })), max: 1, fmtPct: true }],
    rows: Object.entries(an.recall).map(([k, v]) => [`recall.${k}`, v.z_ewma, v.z_simple, "higher"]), raw: ["anomaly_eval"] });
  if (sim) S.push({ title: "Queue simulation (March 2025 replay)",
    desc: ["March 2025 requests replayed under three queue policies and several agency capacities.", "Metric: share of tickets that miss their simulated deadline.",
      "Simulated outcomes, not observed ones."],
    read: "(Breach rate: lower is better.)",
    charts: [{ groups: Object.entries(sim).map(([k, v]) => ({ label: `Capacity ${k.replace("capacity_x", "×")}`, values: [{ label: "Tiered (P1/P2/P3)", value: v.tiered.breach_rate, color: C.model },
      { label: "FIFO", value: v.fifo.breach_rate, color: C.base }, { label: "Deadline-first", value: v.deadline.breach_rate, color: C.b }] })), fmtPct: true }],
    rows: Object.entries(sim).flatMap(([k, v]) => [[`${k}.breach_rate (tiered vs FIFO)`, v.tiered.breach_rate, v.fifo.breach_rate, "lower"], [`${k}.breach_rate (deadline vs FIFO)`, v.deadline.breach_rate, v.fifo.breach_rate, "lower"]]), raw: ["sim_eval"] });
  if (tc) {
    const sets = [["Hand-written (trusted)", tc.handwritten_trusted, C.model], ["LLM-written (untrusted)", tl?.llm_written_untrusted, C.b], ["Synthetic hold-out (inflated)", tc.same_source_holdout_inflated, C.base]].filter((x) => x[1]?.n);
    S.push({ title: "Complaint text classifier",
      desc: ["Maps a free-text complaint to a problem type, and from it to an agency.", "The hand-written set is the only trustworthy measure of real accuracy.",
        "LLM-written and synthetic sets share the training text's style, so they overstate accuracy."],
      read: "(All metrics: higher is better. Top-3 accuracy counts a hit when the correct type is among the three suggestions.)",
      charts: [{ groups: [["Macro-F1", "type_macro_f1"], ["Accuracy", "type_accuracy"], ["Top-3 accuracy", "type_top3_accuracy"], ["Agency accuracy", "agency_accuracy"]].map(([l, k]) => ({
        label: l, values: sets.map(([n, v, c]) => ({ label: `${n} · n=${v.n}`, value: v[k], color: c })) })), max: 1, fmtPct: true }],
      rows: sets.flatMap(([n, v]) => [[`${n}.type_accuracy`, v.type_accuracy, null], [`${n}.type_macro_f1`, v.type_macro_f1, null], [`${n}.agency_accuracy`, v.agency_accuracy, null], [`${n}.coverage_at_threshold`, v.coverage_at_threshold, null]]),
      raw: ["textclf_eval", "textclf_eval_llm"] });
  }
  if (ab) S.push({ title: "Retraining experiment (training-data variants)",
    desc: ["The same model retrained on different synthetic training sources.", "Every variant is scored on the same hand-written test set.", "Production uses template + Gemini text."],
    read: "(All metrics: higher is better. Compare variants on hand-written accuracy; the LLM set is shown for contrast only.)",
    charts: [{ groups: Object.entries(ab).map(([k, v]) => ({ label: `${k} · ${fmt.int(v.train_rows)} rows`, values: [{ label: "Hand-written accuracy", value: v.handwritten_type_accuracy, color: C.model },
      { label: "Hand-written macro-F1", value: v.handwritten_type_macro_f1, color: C.c }, { label: "LLM-set accuracy", value: v.llm_set_type_accuracy, color: C.b }] })), max: 1, fmtPct: true }],
    rows: Object.entries(ab).flatMap(([k, v]) => [[`${k}.handwritten_accuracy`, v.handwritten_type_accuracy, null], [`${k}.handwritten_macro_f1`, v.handwritten_type_macro_f1, null]]), raw: ["textclf_ablation"] });
  if (ak) S.push({ title: "Assistant router",
    desc: ["Share of in-scope questions for which the correct function and arguments were chosen.",
      "Original questions were written alongside the keyword rules, so their score is optimistic.", "Added questions were written later and never used for tuning."],
    read: "(Accuracy and refusal rate: higher is better. The Added group gives the fairer estimate.)",
    charts: [{ groups: ["original", "added"].map((k) => ({ label: `${k === "original" ? "Original" : "Added"} questions (${ak[k].questions})`, values: [
      { label: "Keyword rules", value: ak[k].tool_and_args_accuracy, color: C.model }, ...(ag ? [{ label: "Gemini", value: ag[k].tool_and_args_accuracy, color: C.b }] : []),
      { label: "Keyword: refused out-of-scope", value: ak[k].abstained_when_should, color: C.c }] })), max: 1, fmtPct: true }],
    rows: ["original", "added", "all"].flatMap((k) => [[`keyword.${k}.tool_and_args_accuracy`, ak[k].tool_and_args_accuracy, ag?.[k]?.tool_and_args_accuracy, "higher", "gemini"]]), raw: ["assistant_split_keyword", "assistant_split_gemini", "assistant_eval_keyword", "assistant_eval_gemini"] });
  if (rh) {
    const sets = [["Calibration (tuned on)", rc, C.base], ["Held-out: original 128", rs?.original_128, C.model], ["Held-out: added", rs?.added, C.b]].filter((x) => x[1]);
    S.push({ title: "Report search (RAG)",
      desc: ["Retrieval: does the correct page appear in the top 1, 3 or 5 results?", "Held-out questions were never used for tuning; the calibration set was.",
        "Fact recall: share of the report's figures for a question that appear in the answer."],
      read: "(All metrics: higher is better. all_pages@5 requires every needed page in the top 5.)",
      charts: [{ groups: ["hit@1", "hit@3", "hit@5", "all_pages@5"].map((k) => ({ label: k, values: sets.map(([n, v, c]) => ({ label: `${n} · n=${v.n_answerable}`, value: v[k], color: c })) })), max: 1, fmtPct: true },
        { groups: [{ label: "Fact recall (held-out, all)", values: [{ label: "Extractive quotes", value: pick(rh, "answers.extractive.fact_recall"), color: C.base }, { label: "Gemini answer", value: pick(rh, "answers.gemini.fact_recall"), color: C.model }] },
          { label: "Answers with every fact", values: [{ label: "Extractive quotes", value: pick(rh, "answers.extractive.rows_with_all_facts"), color: C.base }, { label: "Gemini answer", value: pick(rh, "answers.gemini.rows_with_all_facts"), color: C.model }] }], max: 1, fmtPct: true }],
      rows: [...sets.flatMap(([n, v]) => [[`${n}.hit@1`, v["hit@1"], null], [`${n}.hit@5`, v["hit@5"], null]]),
        ["heldout.fact_recall (gemini vs extractive)", pick(rh, "answers.gemini.fact_recall"), pick(rh, "answers.extractive.fact_recall"), "higher"],
        ["heldout.unanswerable_refused (gemini / extractive)", pick(rh, "answers.gemini.unanswerable_refused"), pick(rh, "answers.extractive.unanswerable_refused"), "higher"]],
      raw: ["rag_eval", "rag_eval_heldout", "rag_heldout_split"] });
  }
  return S;
}

async function models() {
  const holder = el("div", {}, el("p", { class: "muted" }, "Loading reports…"));
  const jump = el("nav", { class: "section-nav", "aria-label": "Jump to section", style: { marginBottom: "18px" } });
  let mode = "charts", R = null;
  view.replaceChildren(el("div", { class: "page" },
    pageHead({ eyebrow: "Workspace · Model evaluation", title: "Model evaluation",
      lede: "Each model compared with the simple rule it must beat, on data it never saw. Charts show the comparison; Numbers shows exact values and the raw reports." }),
    el("div", { class: "filters" }, seg([["charts", "Charts"], ["numbers", "Numbers"]], mode, (v) => { mode = v; render(); }, "View"),
      el("span", { class: "fine" }, "Blue: model in use · Grey: baseline · Other colours: alternatives")),
    jump,
    holder, limitsCard(["data", "analytics", "models", "assistant", "operations"])));
  try { R = await api("/api/v1/evaluation/summary"); render(); } catch (e) { holder.replaceChildren(errorBox(e)); }

  function render() {
    const secs = evalSections(R);
    // buttons, not #anchors: the hash belongs to the page router
    jump.replaceChildren(...[...secs.map((s) => s.title), "Limitations"].map((title, k) => el("a", { href: "#", onclick: (e) => {
      e.preventDefault();
      const target = k < secs.length ? holder.children[k] : holder.nextElementSibling;
      target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    } }, title.replace(/ \(.*\)$/, ""))));
    holder.replaceChildren(...secs.map((s) => {
      if (mode === "charts") {
        return card(s.title, s.desc, ...s.charts.map((c) => {
          const box = el("div", { style: { marginTop: "10px" } });
          const f = c.fmtPct ? (v) => fmt.pct(v) : (v) => fmt.num(v, 3);
          if (c.perGroup) box.append(...c.groups.map((g, i) => { const b = el("div"); groupedBars(b, { groups: [g], valueFmt: f, legend: i === 0 }); return b; }));
          else groupedBars(box, { groups: c.groups, valueFmt: f, max: c.max });
          return box;
        }), el("p", { class: "read" }, s.read));
      }
      const rows = s.rows.map(([metric, a, b, dir, bName]) => {
        const diff = a != null && b != null ? a - b : null;
        const good = diff == null || !dir ? null : dir === "lower" ? diff < 0 : diff > 0;
        return { metric, a, b, diff, good, bName };
      });
      return card(s.title, s.desc,
        table(rows, [{ key: "metric", label: "Metric" }, { key: "a", label: "Value", num: true, fmt: (v) => fmt.num(v, 4) },
          { key: "b", label: "Baseline / other", num: true, fmt: (v) => (v == null ? "—" : fmt.num(v, 4)) },
          { key: "diff", label: "Δ", num: true, fmt: (v, r) => (v == null ? "—" : el("span", { class: r.good == null ? "" : r.good ? "better" : "worse" }, `${v > 0 ? "+" : ""}${fmt.num(v, 4)}`)) }], { caption: s.title }),
        el("p", { class: "read" }, `${s.read.slice(0, -1)} Δ = value − baseline; green marks an improvement.)`),
        ...s.raw.filter((k) => R[k]).map((k) => el("details", { class: "raw" }, el("summary", {}, `reports/${k}.json`),
          el("pre", { class: "code", html: highlight(R[k]) }))));
    }));
  }
}

// ======================================================================================================
// ROUTER
// ======================================================================================================
const ROUTES = { "": home, triage, assistant, analytics, quality, models };
async function route() {
  cleanup(); hideTip();
  const name = location.hash.replace(/^#\/?/, "").split("?")[0];
  const page = ROUTES[name] ?? home;
  document.querySelectorAll(".rail a.nav").forEach((a) => a.toggleAttribute("aria-current", (a.dataset.route === "home" ? "" : a.dataset.route) === name));
  document.querySelectorAll(".rail a.nav[aria-current]").forEach((a) => a.setAttribute("aria-current", "page"));
  document.title = `${name ? fmt.title(name) : "Home"} · CityOps AI`;
  window.scrollTo({ top: 0 });
  await page();
  view.focus({ preventScroll: true });
}
window.addEventListener("hashchange", route);
route();
