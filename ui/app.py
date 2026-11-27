"""CityOps AI — minimal operations UI over the FastAPI service.

Run the API first (uvicorn cityops.api:app), then: streamlit run ui/app.py
"""

import json
import os
from datetime import date

import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("CITYOPS_API_URL", "http://127.0.0.1:8000")
NEXT = {"Suggested": ["Approved", "Rejected"], "Approved": ["Assigned"], "Rejected": ["Assigned"],
        "Assigned": ["In Progress"], "In Progress": ["Resolved", "Escalated"]}

st.set_page_config(page_title="CityOps AI", layout="wide")
st.warning("Offline prototype on NYC 311 open data. Not affiliated with NYC. "
           "311 is non-emergency: for emergencies call 911.")


def call(method: str, path: str, **kw):
    try:
        r = httpx.request(method, f"{API}{path}", timeout=60, **kw)
    except httpx.HTTPError as e:
        st.error(f"API unreachable at {API}: {e}")
        st.stop()
    if r.status_code >= 400:
        st.error(f"{r.status_code}: {r.json().get('detail', r.text)}")
        return None
    return r.json()


page = st.sidebar.radio("Page", ["Triage queue", "Assistant", "Analytics", "Data quality", "Model evaluation"])
snap = call("GET", "/api/v1/data/snapshot")
if snap:
    st.sidebar.caption(f"Snapshot {snap['snapshot_id']} · {snap['rows']:,} requests · "
                       f"{snap['min_created'][:10]} → {snap['max_created'][:10]}")

if page == "Triage queue":
    st.header("Triage queue")
    with st.expander("Classify a new complaint (free text)"), st.form("classify"):
        text = st.text_area("Complaint text", max_chars=1000)
        if st.form_submit_button("Suggest problem type") and text.strip():
            res = call("POST", "/api/v1/requests/classify", json={"text": text})
            if res:
                if res["needs_human_triage"]:
                    st.warning("Low confidence: needs human triage.")
                st.dataframe(pd.DataFrame(res["recommendations"]), hide_index=True)
                st.caption(res["note"])
    with st.form("import"):
        day = st.date_input("Replay requests created on", date(2025, 3, 3))
        n = st.number_input("How many", 1, 200, 25)
        if st.form_submit_button("Import as new tickets"):
            res = call("POST", "/api/v1/tickets/import", json={"day": str(day), "limit": int(n)})
            if res:
                st.success(f"Created {res['created']} tickets")
    state = st.selectbox("State", ["Suggested", "Approved", "Rejected", "Assigned", "In Progress", "Resolved",
                                   "Escalated", "(all)"])
    tickets = call("GET", "/api/v1/tickets", params={} if state == "(all)" else {"state": state}) or []
    if not tickets:
        st.info("No tickets in this state.")
        st.stop()
    cols = ["id", "priority", "complaint_type", "borough", "created_local", "suggested_agency", "confidence",
            "needs_human_triage", "sla_breach_probability", "simulated_sla_hours", "assigned_agency", "state"]
    st.caption("Sorted by priority tier, then SLA breach probability (model). Simulated SLA = segment P90 "
               "(assumption). Tiers: P1 hazard type, P2 high risk or recent hotspot, P3 other.")
    st.dataframe(pd.DataFrame(tickets)[cols], hide_index=True, width="stretch")
    tid = st.selectbox("Open ticket", [t["id"] for t in tickets])
    t = call("GET", f"/api/v1/tickets/{tid}")
    if t:
        left, right = st.columns(2)
        with left:
            st.subheader(f"#{t['id']} {t['complaint_type']} ({t['borough']})")
            st.write(f"Suggested: **{t['suggested_agency'] or 'none'}** "
                     f"(historical share {t['confidence']}, {t['model_version']})")
            if t["priority"]:
                st.write(f"Priority **{t['priority']}**: " + "; ".join(json.loads(t["priority_reasons"] or "[]")))
            if t["needs_human_triage"]:
                st.warning("Low confidence: needs human triage.")
            options = NEXT.get(t["state"], [])
            if options:
                with st.form("transition"):
                    to = st.selectbox("Move to", options)
                    actor = st.text_input("Your name", "dispatcher")
                    reason = st.text_input("Reason (required for Rejected / Escalated)")
                    agency = st.text_input("Agency (required when assigning after a rejection)")
                    if st.form_submit_button("Apply") and call(
                            "POST", f"/api/v1/tickets/{tid}/transition",
                            json={"to_state": to, "actor": actor, "reason": reason or None,
                                  "agency": agency or None}):
                        st.rerun()
        with right:
            st.subheader("Audit log")
            st.dataframe(pd.DataFrame(t["history"])[["at", "actor", "from_state", "to_state", "reason"]],
                         hide_index=True, width="stretch")

elif page == "Assistant":
    st.header("Operations assistant")
    st.caption("Answers come only from fixed, tested analytics functions; no free-form SQL.")
    mode = st.radio("Mode", ["keyword", "gemini"], horizontal=True,
                    help="keyword: rules, nothing leaves your machine. gemini: question goes to Gemini free tier.")
    if mode == "gemini":
        st.warning("Gemini free tier: Google may use what you type. Do not enter personal data.")
    with st.form("ask"):
        question = st.text_input("Question", "Which community boards have the most unresolved noise complaints?")
        if st.form_submit_button("Ask"):
            res = call("POST", "/api/v1/assistant/query", json={"question": question, "mode": mode})
            if res:
                st.write(res["answer"] or res.get("reason"))
                if not res["refused"]:
                    st.caption(f"Function: {res['tool']}({res['args']})")
                    if res.get("answer_check"):
                        st.caption(f"Number check: {res['answer_check']}")
                    result = res["result"]
                    st.dataframe(pd.DataFrame(result if isinstance(result, list) else [result]), hide_index=True)
    st.subheader("Weekly briefing")
    smode = st.radio("Briefing mode", ["template", "gemini"], horizontal=True)
    if st.button("Generate briefing"):
        res = call("GET", "/api/v1/summary", params={"mode": smode})
        if res:
            st.write(res["summary"])
            if res["check"]:
                st.caption(f"Number check: {res['check']}")
    st.subheader("Policy documents (Mayor's Management Report)")
    st.caption("Answers quote indexed official reports with page citations, or refuse when nothing matches.")
    rmode = st.radio("Document answer mode", ["extractive", "gemini"], horizontal=True,
                     help="extractive: quoted excerpts, no LLM. gemini: rephrased with [n] citations and a number check.")
    with st.form("policy"):
        pq = st.text_input("Question about agency targets or indicators", "What is the pothole repair target?")
        if st.form_submit_button("Search reports"):
            res = call("POST", "/api/v1/rag/query", json={"question": pq, "mode": rmode})
            if res:
                st.write(res["answer"])
                if res.get("check"):
                    st.caption(f"Check: {res['check']}")
                for c in res["citations"]:
                    st.caption(f"[{c['n']}] {c['source']} (score {c['score']})")

elif page == "Analytics":
    st.header("Analytics")
    monthly = call("GET", "/api/v1/analytics/volume", params={"group_by": ["month", "category"], "limit": 5000})
    if monthly:
        df = pd.DataFrame(monthly).pivot_table(index="month", columns="category", values="requests", fill_value=0)
        st.subheader("Requests per month by category")
        st.line_chart(df)
    area = st.selectbox("Backlog by", ["borough", "community_board", "council_district", "police_precinct"])
    backlog = call("GET", "/api/v1/analytics/unresolved", params={"area": area, "limit": 25})
    if backlog:
        st.subheader("Unresolved at snapshot end (complaint count, not problem count)")
        st.dataframe(pd.DataFrame(backlog), hide_index=True)
    st.subheader("Unusual weekly increases (de-duplicated complaint counts vs EWMA expectation)")
    st.dataframe(pd.DataFrame(call("GET", "/api/v1/analytics/hotspots", params={"limit": 25}) or []),
                 hide_index=True)
    st.subheader("Agency resolution (valid closed requests)")
    st.dataframe(pd.DataFrame(call("GET", "/api/v1/analytics/agencies") or []), hide_index=True)

elif page == "Data quality":
    st.header("Data quality")
    st.caption("Share of requests per duration_quality flag. date_only = agency records closure dates without "
               "times; midnight_bulk = suspect bulk closure. Models train on 'valid' only.")
    st.dataframe(pd.DataFrame(call("GET", "/api/v1/data/quality") or []), hide_index=True)

else:
    st.header("Model evaluation")
    st.json(call("GET", "/api/v1/evaluation/summary") or {})
