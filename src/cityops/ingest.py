"""NYC 311 ingestion from Socrata: monthly backfill and :updated_at incremental pulls.

Raw files are immutable: data/raw/<landing>/part.parquet + manifest.json (manifest written last = commit marker).
Usage:
    python -m cityops.ingest backfill --start 2025-01 --end 2025-02
    python -m cityops.ingest update [--since 2026-11-26T00:00:00]
"""

import argparse
import hashlib
import io
import json
import logging
import time
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from cityops import config

log = logging.getLogger("cityops.ingest")
BACKOFF_SECONDS = 2
RETRY_STATUS = {429, 500, 502, 503, 504}


class IngestError(RuntimeError):
    pass


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    token = config.app_token()
    headers = {"X-App-Token": token} if token else {}
    return httpx.Client(base_url=config.BASE_URL, headers=headers, timeout=180, transport=transport)


def _get(client: httpx.Client, path: str, params: dict, attempts: int = 5) -> httpx.Response:
    last = None
    for i in range(attempts):
        try:
            r = client.get(path, params=params)
        except httpx.TransportError as e:
            last = repr(e)
        else:
            if r.status_code == 200:
                return r
            if r.status_code not in RETRY_STATUS:
                raise IngestError(f"HTTP {r.status_code} on {path}: {r.text[:300]}")
            last = f"HTTP {r.status_code}"
        log.warning("retry %d/%d on %s (%s)", i + 1, attempts, path, last)
        time.sleep(BACKOFF_SECONDS * 2**i)
    raise IngestError(f"gave up on {path} after {attempts} attempts: {last}")


def check_schema(client: httpx.Client) -> list[str]:
    """Abort on missing upstream fields; return new fields (logged, not ingested)."""
    cols = {c["fieldName"] for c in _get(client, f"/api/views/{config.DATASET}.json", {}).json()["columns"]}
    missing = config.EXPECTED_FIELDS - cols
    if missing:
        raise IngestError(f"schema drift: upstream is missing {sorted(missing)}")
    new = sorted(c for c in cols - config.EXPECTED_FIELDS if not c.startswith(":@"))
    if new:
        log.warning("new upstream fields, not ingested: %s", new)
    return new


def _count(client: httpx.Client, where: str) -> int:
    rows = _get(client, f"/resource/{config.DATASET}.json", {"$select": "count(*)", "$where": where}).json()
    return int(rows[0]["count"])


def _fetch_table(client: httpx.Client, where: str) -> pa.Table:
    convert = pacsv.ConvertOptions(column_types={f: pa.string() for f in config.SELECT_FIELDS})
    tables, offset = [], 0
    while True:
        params = {
            "$select": ",".join(config.SELECT_FIELDS),
            "$where": where,
            "$order": "unique_key",
            "$limit": config.PAGE_SIZE,
            "$offset": offset,
        }
        body = _get(client, f"/resource/{config.DATASET}.csv", params).content
        page = pacsv.read_csv(io.BytesIO(body), convert_options=convert) if body.strip() else None
        if page is not None and page.column_names != config.SELECT_FIELDS:
            raise IngestError(f"unexpected CSV columns: {page.column_names}")
        if page is not None and page.num_rows:
            tables.append(page)
        if page is None or page.num_rows < config.PAGE_SIZE:
            break
        offset += config.PAGE_SIZE
        log.info("  fetched %d rows", offset)
    if not tables:
        return pa.table({f: pa.array([], pa.string()) for f in config.SELECT_FIELDS})
    table = pa.concat_tables(tables)
    if pc.count_distinct(table["unique_key"]).as_py() != table.num_rows:
        raise IngestError("duplicate unique_key across pages (dataset changed while paging); re-run")
    return table


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write(table: pa.Table, out_dir: Path, meta: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "part.parquet.tmp"
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(out_dir / "part.parquet")
    manifest = {
        **meta,
        "dataset": config.DATASET,
        "rows": table.num_rows,
        "columns": table.column_names,
        "schema_hash": hashlib.sha256(",".join(table.column_names).encode()).hexdigest()[:16],
        "sha256": _sha256(out_dir / "part.parquet"),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")


def fetch_month(client: httpx.Client, month: str, raw_dir: Path = config.RAW_DIR, force: bool = False) -> dict:
    start = date.fromisoformat(f"{month}-01")  # validates input before it reaches SoQL
    end = date(start.year + start.month // 12, start.month % 12 + 1, 1)
    out = raw_dir / f"month={start:%Y-%m}"
    if (out / "manifest.json").exists() and not force:
        log.info("skip %s (manifest exists)", month)
        return json.loads((out / "manifest.json").read_text())
    where = f"created_date >= '{start}T00:00:00' AND created_date < '{end}T00:00:00'"
    retrieved_at = _now()
    expected = _count(client, where)
    table = _fetch_table(client, where)
    if table.num_rows != expected:
        raise IngestError(f"{month}: API count {expected} != fetched {table.num_rows}; nothing written, re-run")
    manifest = _write(table, out, {"kind": "month", "month": f"{start:%Y-%m}", "where": where,
                                   "retrieved_at": retrieved_at})
    log.info("wrote %s: %d rows", out, table.num_rows)
    return manifest


def watermark(raw_dir: Path = config.RAW_DIR) -> str:
    files = [str(p) for p in raw_dir.glob("**/part.parquet")]
    if not files:
        raise IngestError("no raw files yet; run a backfill first")
    with duckdb.connect() as con:
        value = con.execute('SELECT max(":updated_at") FROM read_parquet($f, union_by_name=true)',
                            {"f": files}).fetchone()[0]
    if value is None:
        raise IngestError("raw files contain no :updated_at values")
    return value


def fetch_updates(client: httpx.Client, raw_dir: Path = config.RAW_DIR, since: str | None = None) -> dict:
    lower = datetime.fromisoformat(since or watermark(raw_dir)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
    upper = _now()  # fixed upper bound keeps the paged set stable
    where = (f":updated_at > '{lower}' AND :updated_at <= '{upper}' "
             f"AND created_date >= '{config.SPLITS['train'][0]}T00:00:00'")
    expected = _count(client, where)
    table = _fetch_table(client, where)
    if table.num_rows != expected:
        raise IngestError(f"update: API count {expected} != fetched {table.num_rows}; nothing written, re-run")
    out = raw_dir / "updates" / upper.replace(":", "")
    manifest = _write(table, out, {"kind": "update", "since": lower, "until": upper, "where": where,
                                   "retrieved_at": upper})
    log.info("wrote %s: %d updated rows", out, table.num_rows)
    return manifest


def _months(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="cityops.ingest")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backfill", help="pull whole months (inclusive range)")
    b.add_argument("--start", required=True, help="YYYY-MM")
    b.add_argument("--end", required=True, help="YYYY-MM")
    b.add_argument("--force", action="store_true", help="re-pull months that already have a manifest")
    u = sub.add_parser("update", help="pull rows changed since the watermark")
    u.add_argument("--since", help="ISO timestamp (UTC); default = max :updated_at in raw files")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with make_client() as client:
        check_schema(client)
        if args.cmd == "backfill":
            for month in _months(args.start, args.end):
                fetch_month(client, month, force=args.force)
        else:
            fetch_updates(client, since=args.since)


if __name__ == "__main__":
    main()
