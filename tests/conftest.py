import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cityops import config
from cityops.silver import build_silver

U = "2026-11-26T00:00:00.000Z"


def row(key, created, closed, agency="NYPD", ctype="Illegal Parking", borough="BROOKLYN", updated=U, **extra):
    r = dict.fromkeys(config.SELECT_FIELDS)
    r |= {"unique_key": key, "created_date": created, "closed_date": closed, "agency": agency,
          "complaint_type": ctype, "borough": borough, ":updated_at": updated, "community_board": "01 BROOKLYN"}
    return r | extra


def write_raw(raw_dir, name, rows):
    out = raw_dir / name
    out.mkdir(parents=True)
    table = pa.table({f: pa.array([r[f] for r in rows], pa.string()) for f in config.SELECT_FIELDS})
    pq.write_table(table, out / "part.parquet")
    (out / "manifest.json").write_text(json.dumps({"rows": len(rows), "sha256": name}))


def fixture_rows():
    rows = [
        row("k1", "2022-03-01T10:00:00.000", "2022-03-01T12:00:00.000", status="Closed"),
        row("k3", "2022-03-02T10:00:00.000", "2022-03-01T10:00:00.000", agency="HPD", ctype="HEAT/HOT WATER"),
        row("k4", "2022-03-02T10:00:00.000", "2022-03-02T10:00:00.000"),
        row("k5", "2022-03-02T10:00:00.000", None, borough="Unspecified"),
        row("k6", "2022-03-02T10:00:00.000", "2022-03-05T00:00:00.000"),
        row("k7", "2022-03-02T10:00:00.000", "2099-01-01T10:00:00.000"),
        row("k8", "2022-03-13T01:30:00.000", "2022-03-13T03:30:00.000"),  # DST gap: 1 real hour
        row("k9", "2022-03-02T00:00:00.000", "2022-03-02T05:00:00.000", descriptor="N/A"),
    ]
    # routing/benchmark history: Illegal Parking mostly NYPD, Noise split NYPD/DEP (a boundary case)
    for i in range(40):
        rows.append(row(f"p{i}", f"2022-04-{1 + i % 28:02d}T09:00:00.000", f"2022-04-{1 + i % 28:02d}T1{i % 10}:00:00.000"))
    for i in range(6):
        rows.append(row(f"n{i}", "2022-05-01T09:00:00.000", "2022-05-01T10:00:00.000",
                        agency="DEP" if i < 2 else "NYPD", ctype="Noise"))
    for i in range(3):  # DOB records closure dates only -> date_only, not midnight_bulk
        rows.append(row(f"b{i}", "2022-05-02T09:00:00.000", "2022-05-04T00:00:00.000", agency="DOB",
                        ctype="Elevator"))
    for i in range(10):  # test window
        rows.append(row(f"t{i}", "2023-02-01T09:00:00.000", "2023-02-01T11:00:00.000",
                        agency="DOT" if i == 0 else "NYPD"))
    return rows


@pytest.fixture
def silver_db(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    rows = fixture_rows()
    write_raw(raw, "month=2022-03", rows)
    # older version of k1 in an update landing must lose to the newer one
    write_raw(raw, "updates/old", [row("k1", "2022-03-01T10:00:00.000", None, status="Open",
                                       updated="2026-01-01T00:00:00.000Z")])
    db_path = tmp_path / "cityops.duckdb"
    info = build_silver(raw, db_path)
    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    monkeypatch.setattr(config, "OPS_DB_PATH", tmp_path / "ops.sqlite")
    return db_path, info, len(rows)
