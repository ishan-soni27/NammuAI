"""Imports from the website (ADR-029): Dana uploads BlueTide's export files every week.

Every import goes the same three steps, so nothing is ever loaded blind:
  1. upload files into slots (each file on its own request: Vercel caps a request at 4.5 MB),
  2. check: a dry run that writes nothing and reports what would change, what's wrong (blockers stop
     the load) and what looks odd (warnings),
  3. load, with the one-time code the check handed out.

BlueTide's files go through the real loader (loader/pipeline.build_dataset, loader/write.write_load),
in one transaction that never touches Dana's tables (invariant #5). Slots she doesn't fill reuse the
last load's file (rebuilt from raw_rows). The reference seeds come from the last load's stored copy
(the deployed API doesn't ship data/reference). Production connects through Supabase's transaction
pooler, so the writer uses plain batched inserts there (no COPY).

BlueTide owns every fact (ADR-032): the files are the only way stock, sales and POs get in.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.v1 import schemas as s
from app.config.business_rules import rules_for_load, server_today
from app.config.settings import get_settings
from app.db import models as m
from app.db.sql import utc_now
from app.errors import AppError
from app.loader import history
from app.loader.accumulate import SalesMerge, merge_sales
from app.loader.check import blocking_failures
from app.loader.history import raw_file_from_run
from app.loader.pipeline import build_dataset, snapshot_date_of
from app.loader.read_raw import RAW_FILES, RawFileError, read_raw_bytes
from app.loader.reference import REFERENCE_DIR, load_reference_from_texts, reference_texts
from app.loader.report import TRAP_TITLES
from app.loader.types import LoadResult, RawFile
from app.loader.write import fail_load_run, start_load_run, write_load
from app.planning.explain import day
from app.services.audit import current_actor, record_change
from app.services.planning_inputs import clear_cache

MAX_FILE_BYTES = 4_400_000  # just under Vercel's 4.5 MB request limit
STALE_RUN = timedelta(minutes=15)  # a "running" load older than this was cut off (e.g. a timeout)
BLUETIDE_LABELS = {
    "items": "Items",
    "inventory_on_hand": "Stock on hand",
    "sales_lines": "Sales lines",
    "purchase_orders": "Purchase orders",
    "vendors": "Suppliers",
    "customers": "Customers",
    "price_list": "Price list",
}


def _slots() -> list[s.ImportSlotOut]:
    return [
        s.ImportSlotOut(slot=slot, label=BLUETIDE_LABELS[slot], expected_name=name)
        for slot, name in RAW_FILES.items()
    ]


def _out(db: Session, up: m.Upload) -> s.ImportOut:
    files = db.scalars(select(m.UploadFile).where(m.UploadFile.upload_id == up.id)).all()
    report = up.report or None
    return s.ImportOut(
        id=up.id,
        kind=up.kind,  # type: ignore[arg-type]
        status=up.status,  # type: ignore[arg-type]
        created_at=up.created_at,
        created_by=up.created_by,
        slots=_slots(),
        files=[
            s.ImportFileOut(
                slot=f.slot, file_name=f.file_name, rows=f.rows, size_bytes=f.size_bytes, sha256=f.sha256
            )
            for f in files
        ],
        report=report,
        confirm_code=up.confirm_code if up.status == "checked" else None,
        load_run_id=up.load_run_id,
        error=up.error,
        max_file_bytes=MAX_FILE_BYTES,
    )


def _get(db: Session, upload_id: int) -> m.Upload:
    up = db.get(m.Upload, upload_id)
    if up is None:
        raise AppError(404, "import_not_found", f"We couldn't find import #{upload_id}.")
    return up


def imports(db: Session) -> list[s.ImportOut]:
    rows = db.scalars(select(m.Upload).order_by(m.Upload.id.desc()).limit(30)).all()
    return [_out(db, up) for up in rows]


def import_detail(db: Session, upload_id: int) -> s.ImportOut:
    return _out(db, _get(db, upload_id))


def create_import(db: Session, kind: str = "bluetide") -> s.ImportOut:
    actor = current_actor()
    up = m.Upload(kind=kind, status="open", created_by=actor, updated_by=actor)
    db.add(up)
    db.flush()
    record_change(
        db,
        action="import.start",
        entity_type="import",
        entity_id=str(up.id),
        before=None,
        after={"kind": kind},
    )
    db.commit()
    return _out(db, up)


def _touch(up: m.Upload) -> None:
    up.updated_by = current_actor()
    up.updated_at = utc_now()  # type: ignore[assignment]


def put_file(db: Session, upload_id: int, slot: str, file_name: str, content: bytes) -> s.ImportOut:
    """Store one file in one slot, after checking it's the right kind of file (columns, rows)."""
    up = _get(db, upload_id)
    if up.status not in ("open", "checked"):
        raise AppError(409, "import_closed", f"Import #{upload_id} is {up.status}. Start a new one.")
    if len(content) > MAX_FILE_BYTES:
        raise AppError(
            413,
            "file_too_big",
            f"{file_name} is over 4.4 MB, the limit for one file. For sales lines, export fewer months (the "
            "app keeps the older history); otherwise ask Ishan to raise the limit.",
        )
    if not content.strip():
        raise AppError(422, "file_empty", f"{file_name} is empty.")
    if slot not in RAW_FILES:
        raise AppError(404, "unknown_slot", f"There's no BlueTide file called {slot!r}.")
    try:
        # The file's own name in any message ("budget.csv doesn't look like ..."), not BlueTide's.
        rows = len(read_raw_bytes(content, file_name[:200], slot, check=True).records)
    except RawFileError as error:
        raise AppError(422, "wrong_file", str(error)) from error
    existing = db.execute(
        select(m.UploadFile).where(m.UploadFile.upload_id == up.id, m.UploadFile.slot == slot)
    ).scalar_one_or_none()
    if existing is not None:
        db.delete(existing)
        db.flush()
    db.add(
        m.UploadFile(
            upload_id=up.id,
            slot=slot,
            file_name=file_name[:200],
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
            rows=rows,
            content=content,
        )
    )
    # A new file means the old check no longer describes what would be loaded.
    up.status, up.report, up.confirm_code = "open", None, None
    _touch(up)
    db.commit()
    return _out(db, up)


def discard(db: Session, upload_id: int) -> s.ImportOut:
    up = _get(db, upload_id)
    if up.status == "loaded":
        raise AppError(409, "already_loaded", "That import was loaded; load a newer one to replace it.")
    up.status, up.confirm_code = "discarded", None
    # A discarded file is never used: delete its bytes now (name, size, sha256 and rows stay in the log).
    db.execute(update(m.UploadFile).where(m.UploadFile.upload_id == up.id).values(content=None))
    _touch(up)
    record_change(
        db, action="import.discard", entity_type="import", entity_id=str(up.id), before=None, after=None
    )
    db.commit()
    return _out(db, up)


# ---- BlueTide files: assemble, check, load ------------------------------------------------------


def _last_run(db: Session) -> m.LoadRun | None:
    return db.scalars(
        select(m.LoadRun).where(m.LoadRun.status == "succeeded").order_by(m.LoadRun.id.desc()).limit(1)
    ).first()


def _assemble(
    db: Session, up: m.Upload
) -> tuple[dict[str, RawFile], list[dict[str, Any]], dict[str, str] | None, list[str], SalesMerge | None]:
    """The seven files to load (uploaded, or the last load's), the seeds, anything blocking, and how
    the uploaded sales file merged with the sales history (ADR-032: sales accumulate)."""
    last = _last_run(db)
    uploaded = {
        f.slot: f for f in db.scalars(select(m.UploadFile).where(m.UploadFile.upload_id == up.id)).all()
    }
    raw: dict[str, RawFile] = {}
    files: list[dict[str, Any]] = []
    blockers: list[str] = []
    sales: SalesMerge | None = None
    for slot, name in RAW_FILES.items():
        previous = next((f for f in (last.files if last else []) or [] if f.get("name") == name), None)
        if slot in uploaded and uploaded[slot].content is None:
            blockers.append(
                f"{BLUETIDE_LABELS[slot]}: this upload is old and its file was cleared to save space. "
                "Start a new upload."
            )
            continue
        encoding = "utf-8"
        if slot in uploaded:
            raw[slot] = read_raw_bytes(uploaded[slot].content or b"", name, slot, check=True)
            encoding = raw[slot].encoding
            source = "uploaded"
            if slot == "sales_lines":
                # Sales accumulate: this week's file wins line by line; older lines it no longer lists
                # are kept from the history the last load stored.
                history = raw_file_from_run(db, last.id, last.files, slot, name) if last else None
                raw[slot], sales = merge_sales(raw[slot], history)
        else:
            reused = raw_file_from_run(db, last.id, last.files, slot, name) if last else None
            if reused is None:
                blockers.append(f"{BLUETIDE_LABELS[slot]}: no file, and no earlier load to reuse. Upload it.")
                continue
            raw[slot] = reused
            source = "last load"
        files.append(
            {
                "slot": slot,
                "label": BLUETIDE_LABELS[slot],
                "file_name": uploaded[slot].file_name if slot in uploaded else name,
                "source": source,
                "rows": len(raw[slot].records),
                "previous_rows": previous.get("rows") if previous else None,
                "sha256": raw[slot].sha256,
                "same_as_last": bool(previous and previous.get("sha256") == raw[slot].sha256),
                "encoding": encoding,
            }
        )
    texts = (last.reference if last else None) or (reference_texts() if REFERENCE_DIR.exists() else None)
    if not texts:
        blockers.append(
            "The reference seeds (buildings, pack sizes, lead-time seeds) aren't stored yet. "
            "Run the loader once from a laptop (python -m app.loader.run)."
        )
    return raw, files, texts, blockers, sales


def _notes_on_dropped_items(db: Session, result: LoadResult) -> list[str]:
    """Dana's open handled notes on items the new files no longer have (her note would point nowhere)."""
    known = {i.item_code for i in result.dataset.items}
    noted = set(db.scalars(select(m.HandledFlag.item_code).where(m.HandledFlag.cleared_at.is_(None))).all())
    dropped = sorted(noted - known)
    if not dropped:
        return []
    return [f"Your handled notes mention items the new files don't have: {', '.join(dropped)}."]


def _current_counts(db: Session) -> dict[str, int]:
    def n(q: Any) -> int:
        return int(db.execute(q).scalar_one())

    return {
        "items": n(select(func.count()).select_from(m.Item)),
        "lots": n(select(func.count()).select_from(m.InventoryLot)),
        "open_po_lines": n(
            select(func.count()).select_from(m.PurchaseOrderLine).where(m.PurchaseOrderLine.status == "open")
        ),
        "open_orders": n(select(func.count()).select_from(m.SalesLine).where(m.SalesLine.status == "OPEN")),
        "sales_lines": n(
            select(func.count()).select_from(m.SalesLine).where(m.SalesLine.demand_class == "real_demand")
        ),
        "customers": n(select(func.count()).select_from(m.Customer)),
        "suppliers": n(select(func.count()).select_from(m.Vendor)),
    }


def _check_bluetide(db: Session, up: m.Upload) -> dict[str, Any]:
    raw, files, texts, blockers, sales = _assemble(db, up)
    report: dict[str, Any] = {"kind": "bluetide", "files": files, "blockers": blockers, "warnings": []}
    if blockers:
        return report
    assert texts is not None
    # The loader describes these files as of their own data date (the day after their count): expiry,
    # stale PO dates and dormant items as the files show them. The app then judges deadlines against
    # the day shown: the new data date by default (ADR-037), Boston's date under "See today" (ADR-034).
    rules = rules_for_load(snapshot_date_of(raw))
    result = build_dataset(raw, load_reference_from_texts(texts), rules)
    d = result.dataset
    # The second check (ADR-036): a failed blocking check stops the load; the others are warnings.
    report["checks"] = [c.as_dict() for c in result.checks]
    for c in result.checks:
        if not c.passed:
            target = blockers if c.blocks else report["warnings"]
            target.append(f"Second check failed: {c.title.lower()} ({c.problems:,}): {'; '.join(c.examples)}")
    last = _last_run(db)
    current = (last.summary or {}).get("snapshot_date") if last else None
    today = server_today()
    report["today"] = today.isoformat()
    report["data_date"] = rules.as_of_date.isoformat()
    report["count_age_days"] = (today - d.snapshot_date).days
    if d.snapshot_date > today:
        blockers.append(
            f"The stock count in these files is dated {day(d.snapshot_date)}, after today ({day(today)}). "
            "That can't be a real count: check the files (or the computer's date)."
        )
    if current and d.snapshot_date.isoformat() < current:
        blockers.append(
            f"The stock count in these files ({day(d.snapshot_date)}) is older than the one loaded now "
            f"({current}). Loading it would go back in time."
        )
    elif current and d.snapshot_date.isoformat() == current:
        report["warnings"].append(
            "The stock count in these files is the same night as the one loaded now "
            f"({day(d.snapshot_date)}). Fine if BlueTide was exported again; otherwise check you "
            "exported last night's report."
        )
    if sales is not None:
        months = sales.months_of_history(d.snapshot_date)
        report["sales"] = {
            "new": sales.new,
            "updated": sales.updated,
            "unchanged": sales.unchanged,
            "kept": sales.kept,
            "months_of_history": round(months, 1),
        }
        history_days = (d.snapshot_date - sales.first_order_date).days if sales.first_order_date else 0
        if history_days < rules.seasonal_window_days:  # the season pattern learns from a full year (§6.7)
            report["warnings"].append(
                f"Only {months:.1f} months of sales history in total. The season pattern needs a full "
                "year, so the seasonal adjustment will be weaker until more weeks are uploaded."
            )
    for f in files:
        prev = f["previous_rows"]
        if prev and f["rows"] < prev * 0.5:
            report["warnings"].append(
                f"{f['label']}: {f['rows']:,} rows, less than half of last time ({prev:,}). "
                "Is it the full export?"
            )
    for f in files:
        if f.get("encoding", "utf-8") != "utf-8":
            report["warnings"].append(
                f"{f['label']}: this file was saved by Excel as plain CSV (Windows characters), so it was "
                "read that way. Excel may also have changed dates or codes: export straight from BlueTide "
                "if you can."
            )
    if all(f["same_as_last"] for f in files):
        report["warnings"].append("These are the same files as the last load: nothing will change.")
    errors = sum(1 for i in result.issues if i.severity == "error")
    if errors:
        report["warnings"].append(
            f"{errors:,} rows have errors and will be left out (see the data notes after loading)."
        )
    now = _current_counts(db)
    after = {
        "items": len(d.items),
        "lots": len(d.lots),
        "open_po_lines": sum(1 for p in d.po_lines if p.status == "open"),
        "open_orders": sum(1 for x in d.sales if x.status == "OPEN"),
        "sales_lines": sum(1 for x in d.sales if x.demand_class == "real_demand"),
        "customers": len(d.customers),
        "suppliers": len(d.vendors),
    }
    words = {
        "items": "Items",
        "lots": "Lots in stock",
        "open_po_lines": "Open PO lines",
        "open_orders": "Open customer order lines",
        "sales_lines": "Sales lines (real demand)",
        "customers": "Customers",
        "suppliers": "Suppliers",
    }
    report["changes"] = [{"what": words[k], "now": now[k], "after": after[k]} for k in words]
    report["snapshot_date"] = d.snapshot_date.isoformat()
    report["current_snapshot_date"] = current
    by_trap: dict[str, int] = {}
    for issue in result.issues:
        by_trap[issue.trap_id or "-"] = by_trap.get(issue.trap_id or "-", 0) + 1
    report["notes"] = {
        "total": len(result.issues),
        "by_problem": [
            {"trap_id": k, "title": TRAP_TITLES.get(k, "Row error"), "count": v}
            for k, v in sorted(by_trap.items())
        ],
    }
    report["warnings"].extend(_notes_on_dropped_items(db, result))
    return report


def check(db: Session, upload_id: int) -> s.ImportOut:
    """The dry run: nothing is written except this report."""
    up = _get(db, upload_id)
    if up.status not in ("open", "checked"):
        raise AppError(409, "import_closed", f"Import #{upload_id} is {up.status}.")
    has_files = db.execute(select(m.UploadFile.id).where(m.UploadFile.upload_id == up.id)).first()
    if not has_files:
        raise AppError(422, "no_files", "Upload at least one file first.")
    try:
        report = _check_bluetide(db, up)
    except RawFileError as error:
        raise AppError(422, "wrong_file", str(error)) from error
    up.report = report
    up.status = "checked"
    up.confirm_code = None if report["blockers"] else secrets.token_hex(4)
    _touch(up)
    db.commit()
    return _out(db, up)


def _fail_stale_runs(db: Session) -> None:
    """A load cut off by a timeout stays "running" forever; mark old ones failed before a new load."""
    cutoff = datetime.now(UTC) - STALE_RUN  # clock-ok: a log timestamp, not a business date
    db.execute(
        update(m.LoadRun)
        .where(m.LoadRun.status == "running", m.LoadRun.started_at < cutoff)
        .values(status="failed", finished_at=utc_now(), summary={"error": "Cut off before it finished"})
    )


def load(db: Session, upload_id: int, confirm_code: str) -> s.ImportOut:
    up = _get(db, upload_id)
    if up.status != "checked" or not up.confirm_code:
        raise AppError(409, "not_checked", "Check the files first (and fix anything that blocks the load).")
    if not secrets.compare_digest(confirm_code, up.confirm_code):
        raise AppError(422, "wrong_code", "That confirmation code doesn't match this import's check.")
    _fail_stale_runs(db)
    raw, _, texts, blockers, _ = _assemble(db, up)
    if blockers or not texts:
        raise AppError(409, "blocked", "Something changed since the check. Check the files again.")
    reference = load_reference_from_texts(texts)
    rules = rules_for_load(snapshot_date_of(raw))  # the files' own data date: the day after their count
    result = build_dataset(raw, reference, rules)
    if blocking_failures(result.checks):
        raise AppError(409, "blocked", "The second check failed. Check the files again to see why.")
    engine = db.get_bind()
    db.commit()  # the load runs in its own single transaction (loader/write.py)
    run_id = start_load_run(engine, result, rules, get_settings().git_commit or "web import", texts)  # type: ignore[arg-type]
    try:
        written = write_load(
            engine,  # type: ignore[arg-type]
            run_id,
            result,
            reference.vendor_settings,
            use_copy=False,
            keep_loads=rules.raw_rows_keep_loads,
            keep_history_days=rules.history_keep_days,
        )
    except Exception as error:
        fail_load_run(engine, run_id, error)  # type: ignore[arg-type]
        up = _get(db, upload_id)
        up.status, up.error, up.load_run_id = "failed", f"{type(error).__name__}: {error}"[:500], run_id
        _touch(up)
        db.commit()
        raise AppError(
            500, "load_failed", "The load failed and nothing was changed. The error is on the Activity page."
        ) from error
    clear_cache()
    up = _get(db, upload_id)
    summary = {
        "load_run_id": run_id,
        "raw_rows": written.raw_rows,
        "notes": written.issues,
        "snapshot_date": result.dataset.snapshot_date.isoformat(),
    }
    up.status, up.confirm_code, up.load_run_id = "loaded", None, run_id
    up.report = {**(up.report or {}), "loaded": summary}
    _touch(up)
    record_change(
        db, action="import.load", entity_type="import", entity_id=str(up.id), before=None, after=summary
    )
    db.commit()
    return _out(db, up)


# ---- Undo the last load (ADR-035) ---------------------------------------------------------------------
#
# Dana loaded the wrong files. Undo puts back the files of the load before it, as a NEW load (so the
# writer, retention and traceability work exactly as for any load), and marks the undone load (and its
# upload) "undone". The sales history comes back as it was, so a wrong sales file leaves nothing behind.
# What Dana told the app (lead times, PO dates, notes, pallets) is untouched.
#
# The loads that count are "originals" (an upload or the laptop loader, not an undo), succeeded and not
# undone. Undo pops the newest original and restores the one before; doing it again pops that one too.


def _originals(db: Session) -> list[m.LoadRun]:
    return list(
        db.scalars(
            select(m.LoadRun)
            .where(m.LoadRun.status == "succeeded", m.LoadRun.restored_from_run_id.is_(None))
            .order_by(m.LoadRun.id)
        ).all()
    )


def _brief(db: Session, run: m.LoadRun) -> s.LoadBriefOut:
    upload = db.scalars(select(m.Upload).where(m.Upload.load_run_id == run.id)).first()
    snapshot = (run.summary or {}).get("snapshot_date")
    return s.LoadBriefOut(
        load_run_id=run.id,
        snapshot_date=snapshot,
        loaded_at=run.finished_at,
        loaded_by=upload.updated_by if upload else "the laptop loader",
    )


def _seed_texts(db: Session, base: m.LoadRun) -> dict[str, Any] | None:
    """The reference seeds to load `base`'s files with: its own copy, else the newest stored one (loads made
    before seeds were stored with each load have none; the newest are what the app uses now anyway)."""
    if base.reference:
        return base.reference
    return db.scalars(
        select(m.LoadRun.reference).where(m.LoadRun.reference.is_not(None)).order_by(m.LoadRun.id.desc())
    ).first()


def _undo_plan(db: Session) -> tuple[m.LoadRun, m.LoadRun] | str:
    """(the load to undo, the load to put back), or why there's nothing to undo. The undo itself makes the
    same checks, so "possible" here means it will run."""
    originals = _originals(db)
    if len(originals) < 2:
        return "There's only one load, so there's nothing before it to go back to."
    top, base = originals[-1], originals[-2]
    if not (history.has_inputs(db, base.id) or history.files_of_run(db, base.id, base.files)):
        return f"Load #{base.id}'s files are no longer kept, so it can't be put back."
    if not _seed_texts(db, base):
        return "The reference seeds (buildings, pack sizes, lead-time seeds) aren't stored for any load."
    return top, base


def undo_preview(db: Session) -> s.UndoPreviewOut:
    found = _undo_plan(db)
    if isinstance(found, str):
        return s.UndoPreviewOut(possible=False, reason=found)
    top, base = found
    return s.UndoPreviewOut(possible=True, undo=_brief(db, top), restore=_brief(db, base))


def undo_last_load(db: Session, load_run_id: int) -> s.UndoOut:
    found = _undo_plan(db)
    if isinstance(found, str):
        raise AppError(409, "nothing_to_undo", found)
    top, base = found
    if load_run_id != top.id:
        raise AppError(
            409, "not_the_latest", f"Load #{load_run_id} isn't the latest load any more. Reload the page."
        )
    _fail_stale_runs(db)
    files = history.files_of_run(db, base.id, base.files)
    if files is None:
        raise AppError(409, "nothing_to_undo", f"Load #{base.id}'s files are no longer kept.")
    # Rows keep the load they first came in with (the base load, or earlier for carried-over sales).
    files = {
        slot: replace(
            f,
            records=tuple(
                replace(r, source=replace(r.source, origin=r.source.origin or base.id)) for r in f.records
            ),
        )
        for slot, f in files.items()
    }
    texts = _seed_texts(db, base)
    if not texts:
        raise AppError(409, "nothing_to_undo", "The reference seeds aren't stored for any load.")
    reference = load_reference_from_texts(texts)
    rules = rules_for_load(snapshot_date_of(files))
    result = build_dataset(files, reference, rules)
    failed = blocking_failures(result.checks)
    if failed:
        raise AppError(
            409,
            "nothing_to_undo",
            f"Load #{base.id}'s files fail the second check: {failed[0].title.lower()}.",
        )
    engine = db.get_bind()
    db.commit()  # the load runs in its own single transaction (loader/write.py)
    run_id = start_load_run(
        engine,  # type: ignore[arg-type]
        result,
        rules,
        get_settings().git_commit or "undo",
        texts,
        restored_from_run_id=base.id,
    )
    try:
        write_load(
            engine,  # type: ignore[arg-type]
            run_id,
            result,
            reference.vendor_settings,
            use_copy=False,
            keep_loads=rules.raw_rows_keep_loads,
            keep_history_days=rules.history_keep_days,
        )
    except Exception as error:
        fail_load_run(engine, run_id, error)  # type: ignore[arg-type]
        raise AppError(
            500, "undo_failed", "The undo failed and nothing was changed. The error is on the Activity page."
        ) from error
    actor = current_actor()
    undone = db.scalars(
        select(m.LoadRun).where(
            m.LoadRun.status == "succeeded",
            (m.LoadRun.id == top.id) | (m.LoadRun.restored_from_run_id == top.id),
        )
    ).all()
    for run in undone:
        run.status, run.undone_at, run.undone_by = "undone", utc_now(), actor  # type: ignore[assignment]
    db.execute(update(m.Upload).where(m.Upload.load_run_id == top.id).values(status="undone"))
    before = {"load_run_id": top.id, "snapshot_date": (top.summary or {}).get("snapshot_date")}
    after = {
        "restored_from_run_id": base.id,
        "new_load_run_id": run_id,
        "snapshot_date": result.dataset.snapshot_date.isoformat(),
    }
    record_change(
        db, action="load.undo", entity_type="load_run", entity_id=str(top.id), before=before, after=after
    )
    db.commit()
    clear_cache()
    return s.UndoOut(
        undone_load_run_id=top.id,
        restored_from_run_id=base.id,
        new_load_run_id=run_id,
        snapshot_date=result.dataset.snapshot_date,
    )
