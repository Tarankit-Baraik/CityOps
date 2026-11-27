"""Export the static demo's data: aggregates and evaluation reports only (no request rows, keys or coordinates).

Usage: python -m cityops.export_demo   (writes demo/data.json)
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from cityops import config, metrics, summary

REPORTS = ("baseline_eval", "duration_eval", "anomaly_eval", "sim_eval", "assistant_eval_keyword", "assistant_eval_gemini",
           "rag_eval")
OUT = Path("demo/data.json")


def build(con) -> dict:
    try:
        hot = metrics.hotspots(con, 15)
    except LookupError:
        hot = []
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snapshot": metrics.snapshot(con),
        "monthly": metrics.volume(con, ["month", "category"], limit=metrics.MAX_ROWS),
        "quality": metrics.quality_report(con),
        "agencies_2025": metrics.agency_resolution_stats(con, date(2025, 1, 1), date(2026, 1, 1)),
        "backlog_by_borough": metrics.unresolved_by_area(con, "borough"),
        "past_sla_by_borough": metrics.open_past_sla(con, "borough"),
        "hotspots": hot,
        "briefing": summary.summarize(con)["summary"],
        "reports": {name: json.loads(p.read_text()) for name in REPORTS
                    if (p := config.REPORTS_DIR / f"{name}.json").exists()},
    }


def main() -> None:
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        data = build(con)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, default=str, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
