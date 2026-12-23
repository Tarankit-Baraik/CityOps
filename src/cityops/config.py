import json
import os
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal .env reader: KEY=VALUE lines; real environment variables win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))  # KEY="v" means v, not "v"


_load_dotenv()

BASE_URL = "https://data.cityofnewyork.us"
DATASET = "erm2-nwe9"
PAGE_SIZE = 50_000

DATA_DIR = Path(os.environ.get("CITYOPS_DATA_DIR", "data"))
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "cityops.duckdb"
REPORTS_DIR = Path("reports")
# Evaluation reports served by the API and copied into the demo (one list, so the two cannot drift apart).
REPORTS = ("baseline_eval", "duration_eval", "anomaly_eval", "sim_eval", "textclf_eval",
           "assistant_eval_keyword", "assistant_eval_gemini", "rag_eval", "rag_eval_heldout",
           # evals/run_extra.py: splits by when questions were added, LLM-written complaints, retraining variants
           "assistant_split_keyword", "assistant_split_gemini", "rag_heldout_split", "textclf_eval_llm",
           "textclf_ablation")


def read_reports() -> dict:
    return {name: json.loads(p.read_text(encoding="utf-8")) for name in REPORTS
            if (p := REPORTS_DIR / f"{name}.json").exists()}

# Every API field verified on 2026-11-27. A missing one aborts ingestion (schema drift).
EXPECTED_FIELDS = {
    "unique_key", "created_date", "closed_date", "agency", "agency_name", "complaint_type", "descriptor",
    "descriptor_2", "location_type", "incident_zip", "incident_address", "street_name", "cross_street_1",
    "cross_street_2", "intersection_street_1", "intersection_street_2", "address_type", "city", "landmark",
    "facility_type", "status", "due_date", "resolution_description", "resolution_action_updated_date",
    "community_board", "council_district", "police_precinct", "bbl", "borough", "x_coordinate_state_plane",
    "y_coordinate_state_plane", "open_data_channel_type", "park_facility_name", "park_borough", "vehicle_type",
    "taxi_company_borough", "taxi_pick_up_location", "bridge_highway_name", "bridge_highway_direction",
    "road_ramp", "bridge_highway_segment", "latitude", "longitude", "location",
}

# Columns pulled into raw. Address/BBL/resolution text are left out on purpose (privacy, leakage).
SELECT_FIELDS = [
    "unique_key", "created_date", "closed_date", "agency", "complaint_type", "descriptor", "descriptor_2",
    "location_type", "incident_zip", "borough", "community_board", "council_district", "police_precinct",
    "open_data_channel_type", "status", "resolution_action_updated_date", "latitude", "longitude",
    ":updated_at",
]

# Known only after intake: never a model feature when predicting at creation time.
FORBIDDEN_FEATURES = {
    "closed_date", "closed_local", "closed_utc", "status", "resolution_description",
    "resolution_action_updated_date", "due_date", ":updated_at", "updated_at", "duration_hours",
    "duration_quality", "agency_name",
}
ROUTING_FEATURES = ["complaint_type", "descriptor"]  # target: agency
DURATION_SEGMENT = ["complaint_type", "agency", "borough"]  # target: duration_hours
# Intake-time features for duration / SLA-risk models (agency is assigned at intake, so allowed here).
DURATION_CAT = ["complaint_type", "descriptor", "location_type", "agency", "borough", "community_board", "channel"]
DURATION_NUM = ["hour", "weekday", "month", "backlog_30d_agency_borough", "volume_7d_type_board"]
MODELS_DIR = DATA_DIR / "models"

# Priority tiers. Reviewed 28 Nov 2026 against 2025 descriptors (P1 = 7.4% of 2025 requests).
# Left out on purpose: HEAT/HOT WATER (8.6% of 2025, would make P1 meaningless); Lead (99.8% are test-kit
# requests); Street Condition (cave-ins are 14%, the rest potholes).
# shortcut: tiers match whole problem types, not descriptors; match (type, descriptor) if a mixed type matters.
HAZARD_TYPES = {
    "Traffic Signal Condition": "traffic signal out or damaged",
    "Water System": "water main, hydrant or no-water condition",
    "Sewer": "sewer backup or catch-basin flooding",
    "Damaged Tree": "fallen or hanging tree or limb",
    "ELECTRIC": "electrical hazard in a home",
    "Electrical": "defective or exposed wiring",
    "SAFETY": "missing smoke/CO detector, window guard or fire escape defect",
    "Elevator": "elevator defect",
    "Asbestos": "asbestos exposure",
    "Hazardous Materials": "chemical or oil spill, chemical odor",
    "Snow or Ice": "snow or ice hazard",
}
P2_RISK = 0.25  # SLA breach probability at or above this -> P2 (2025 base rate is 12.4%)
HAZARD_WEIGHT = 3  # weight of a P1 breach in the simulator's severity-weighted score
OPS_DB_PATH = DATA_DIR / "ops.sqlite"  # ticket workflow + append-only audit log

# Chronological splits [start, end). 2020-2021 is a COVID regime: excluded from training.
SPLITS = {
    "train": ("2022-01-01", "2024-01-01"),
    "validate": ("2024-01-01", "2025-01-01"),
    "test": ("2025-01-01", "2026-01-01"),
}


def app_token() -> str | None:
    return os.environ.get("SOCRATA_APP_TOKEN") or None
