"""Read an earlier load's files back (ADR-029, ADR-032, ADR-035).

Two places hold them:
  - raw_rows (the newest 8 loads): every row as exported, for tracing. Used by the website's import (a
    file Dana leaves out reuses the last load's copy) and by every load that accumulates sales history.
    Rows keep the load they first came from (raw_rows.origin_load_run_id -> SourceRef.origin).
  - load_inputs (a year): the same seven files, compressed, so a past day can be rebuilt after newer
    uploads (view as of) and an earlier load can be put back (undo). `encode_file` / `decode_file` are
    exact: values, line numbers, origins and row hashes come back unchanged.
"""

from __future__ import annotations

import gzip
import json
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.db import models as m
from app.loader.read_raw import RAW_FILES, row_hash
from app.loader.types import RawFile, RawRecord, SourceRef

# BlueTide's header row for each export, in its order (data/raw, 2026-11). A row's hash is computed over its
# values in this order; rows read back from raw_rows come in Postgres' own key order instead. Encoding in the
# header order lets decode_file recompute the hash rather than store it (0.36 MB a load instead of 1.06 MB).
HEADERS: dict[str, tuple[str, ...]] = {
    "items": (
        "item_code",
        "description",
        "category",
        "storage",
        "pack_size",
        "sell_uom",
        "vendor_code",
        "shelf_life_months",
        "status",
        "upc",
        "default_bin",
        "created_date",
    ),
    "inventory_on_hand": (
        "snapshot_date",
        "item_code",
        "description",
        "location",
        "lot_no",
        "qty",
        "uom",
        "pack_date",
        "expiry_date",
        "received_date",
        "unit_cost",
        "vendor_lot_ref",
    ),
    "sales_lines": (
        "order_no",
        "line_no",
        "order_date",
        "ship_date",
        "customer_code",
        "customer_name",
        "item_code",
        "item_description",
        "qty",
        "uom",
        "unit_price",
        "ext_price",
        "status",
        "salesperson",
    ),
    "purchase_orders": (
        "po_no",
        "line_no",
        "vendor_code",
        "item_code",
        "order_date",
        "expected_date",
        "qty_ordered",
        "qty_received",
        "uom",
        "unit_cost",
        "status",
        "incoterms",
        "container_no",
        "buyer",
    ),
    "vendors": (
        "vendor_code",
        "vendor_name",
        "country",
        "lead_time_days",
        "payment_terms",
        "currency",
        "contact_email",
        "phone",
        "address",
    ),
    "customers": (
        "customer_code",
        "customer_name",
        "customer_type",
        "salesperson",
        "city",
        "state",
        "credit_limit",
        "payment_terms",
        "delivery_route",
        "tax_id",
        "created_date",
    ),
    "price_list": ("item_code", "price_tier", "price", "uom", "effective_from", "effective_to"),
}


def _column_order(raw: RawFile) -> list[str]:
    """The column order that reproduces the most row hashes: BlueTide's header order (any extra columns
    after it), or the order the rows came in. Checked on the first rows; a row that still differs keeps its
    own stored hash."""
    seen = list(dict.fromkeys(k for r in raw.records for k in r.data))
    header = HEADERS.get(raw.logical_name, ())
    candidates = [seen]
    if header:
        candidates.insert(0, [c for c in header if c in seen] + [c for c in seen if c not in header])

    def matches(columns: list[str]) -> int:
        sample = raw.records[:200]
        return sum(row_hash({c: r.data[c] for c in columns if c in r.data}) == r.row_hash for r in sample)

    return max(candidates, key=matches)


def last_succeeded_run(conn: Connection | Session) -> Any:
    """(id, files) of the newest successful load, or None."""
    return conn.execute(
        select(m.LoadRun.id, m.LoadRun.files)
        .where(m.LoadRun.status == "succeeded")
        .order_by(m.LoadRun.id.desc())
        .limit(1)
    ).first()


def raw_file_from_run(
    conn: Connection | Session, run_id: int, files: list[dict[str, Any]] | None, slot: str, file_name: str
) -> RawFile | None:
    """The file that load read (values exactly as exported), or None if it didn't have one."""
    meta = next((f for f in files or [] if f.get("name") == file_name), None)
    if meta is None:
        return None
    rows = conn.execute(
        select(m.RawRow.source_line_number, m.RawRow.data, m.RawRow.row_hash, m.RawRow.origin_load_run_id)
        .where(m.RawRow.load_run_id == run_id, m.RawRow.source_file == file_name)
        .order_by(m.RawRow.id)
    ).all()
    if not rows:
        return None  # its raw rows were pruned (older than raw_rows_keep_loads)
    records = tuple(
        RawRecord(
            source=SourceRef(file=file_name, line=line, origin=origin or run_id),
            data={k: str(v) for k, v in data.items()},
            row_hash=h,
        )
        for line, data, h, origin in rows
    )
    return RawFile(logical_name=slot, file_name=file_name, sha256=meta.get("sha256", ""), records=records)


# ---- load_inputs: a year of loads, compressed (ADR-035) --------------------------------------------


def encode_file(raw: RawFile) -> bytes:
    """gzip(JSON) of one file: the columns once, then [line, origin, value, ...] per row (None = no such
    column in that row). A row hash is stored only where recomputing it wouldn't match (a row whose
    columns came in a different order), so decoding is exact. About 0.36 MB for all seven files."""
    columns = _column_order(raw)
    rows, hashes = [], {}
    for i, r in enumerate(raw.records):
        rows.append([r.source.line, r.source.origin, *(r.data.get(c) for c in columns)])
        rebuilt = {c: r.data[c] for c in columns if c in r.data}
        if row_hash(rebuilt) != r.row_hash:
            hashes[str(i)] = r.row_hash
    doc = {"columns": columns, "rows": rows, "hashes": hashes}
    return gzip.compress(json.dumps(doc, separators=(",", ":")).encode("utf-8"), 9)


def decode_file(content: bytes, slot: str, file_name: str, sha256: str) -> RawFile:
    doc = json.loads(gzip.decompress(content))
    columns, hashes = doc["columns"], doc.get("hashes", {})
    records = []
    for i, row in enumerate(doc["rows"]):
        line, origin, values = row[0], row[1], row[2:]
        data = {c: v for c, v in zip(columns, values, strict=True) if v is not None}
        records.append(
            RawRecord(
                source=SourceRef(file=file_name, line=line, origin=origin),
                data=data,
                row_hash=hashes.get(str(i)) or row_hash(data),
            )
        )
    return RawFile(logical_name=slot, file_name=file_name, sha256=sha256, records=tuple(records))


def store_inputs(conn: Connection, run_id: int, raw_files: tuple[RawFile, ...] | list[RawFile]) -> int:
    """Save the files a load used (inside the load's transaction). Returns the bytes stored."""
    rows = [
        {
            "load_run_id": run_id,
            "slot": f.logical_name,
            "file_name": f.file_name,
            "sha256": f.sha256,
            "rows": len(f.records),
            "content": encode_file(f),
        }
        for f in raw_files
    ]
    if rows:
        conn.execute(insert(m.LoadInput.__table__), rows)
    return sum(len(r["content"]) for r in rows)


def has_inputs(conn: Connection | Session, run_id: int) -> bool:
    found = conn.execute(
        select(m.LoadInput.load_run_id).where(m.LoadInput.load_run_id == run_id).limit(1)
    ).first()
    return found is not None


def files_of_run(
    conn: Connection | Session, run_id: int, files: list[dict[str, Any]] | None
) -> dict[str, RawFile] | None:
    """All seven files a load used: from load_inputs (a year), else raw_rows (the newest 8 loads).
    None if neither still has them all."""
    stored = conn.execute(
        select(m.LoadInput.slot, m.LoadInput.file_name, m.LoadInput.sha256, m.LoadInput.content).where(
            m.LoadInput.load_run_id == run_id
        )
    ).all()
    if stored:
        out = {slot: decode_file(content, slot, name, sha) for slot, name, sha, content in stored}
        return out if set(out) >= set(RAW_FILES) else None
    out = {}
    for slot, name in RAW_FILES.items():
        raw = raw_file_from_run(conn, run_id, files, slot, name)
        if raw is None:
            return None
        out[slot] = raw
    return out
