"""Clear test and setup noise from the logs (Ishan 2026-11-29, ADR-036): "clear the things like the Smoke
Test or information that isn't useful like code activity or testing activity. Activity should only represent
imports and exports and other changes."

`clean_activity` removes, in one transaction:
  - change records (audit_log) made by test runs, and the setup housekeeping actions that changed no number;
  - uploads (and their stored files) started by test runs;
  - the given setup loads (failed or undone, never the current one), with anything still pointing at them;
  - request and event records from test runs, or about the removed loads.
It never touches BlueTide's clean data, Dana's knowledge, the current load or "What we cleaned up" (the
notes of the current load). Run it through scripts/clean_activity.py (a dry run unless --apply).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import Connection, and_, delete, func, or_, select, text, update

from app.db import models as m
from app.loader.write import LOAD_STATEMENT_TIMEOUT

# Actor names my test runs and click-throughs used (prompt log); none is a real person.
TEST_ACTORS: tuple[str, ...] = (
    "Claude (live click-through)",
    "Claude (live smoke test)",
    "Claude (final smoke test)",
    "Claude (smoke test)",
    "Screenshot check",
    "Local preview",
)
# Setup housekeeping that changed no number: the supplier notes confirmed from Dana's email, removing that
# email's date, and undoing the duplicate setup loads.
HOUSEKEEPING_ACTIONS: tuple[str, ...] = (
    "vendor_settings.confirm_from_email",
    "vendor_settings.remove_email_date",
    "load.undo",
)


@dataclass
class Cleanup:
    audit_rows: int = 0
    uploads: int = 0
    upload_files: int = 0
    load_runs: list[int] = field(default_factory=list)
    load_inputs: int = 0
    data_issues: int = 0
    raw_rows: int = 0
    events: int = 0
    requests: int = 0
    refused: list[str] = field(default_factory=list)


def _count(conn: Connection, table: object, where: object) -> int:
    return int(conn.execute(select(func.count()).select_from(table).where(where)).scalar_one())  # type: ignore[arg-type]


def clean_activity(conn: Connection, setup_loads: Iterable[int], *, apply: bool) -> Cleanup:
    """See the module docstring. Returns what was (or would be) removed. With refusals, nothing is removed."""
    out = Cleanup()
    loads = sorted(set(setup_loads))
    runs = m.LoadRun.__table__
    latest = conn.execute(
        select(runs.c.id).where(runs.c.status == "succeeded").order_by(runs.c.id.desc()).limit(1)
    ).scalar_one_or_none()
    kept_runs = select(runs.c.id).where(runs.c.id.not_in(loads)) if loads else select(runs.c.id)
    for run_id in loads:
        status = conn.execute(select(runs.c.status).where(runs.c.id == run_id)).scalar_one_or_none()
        if status is None:
            out.refused.append(f"load #{run_id} doesn't exist")
        elif run_id == latest:
            out.refused.append(f"load #{run_id} is the current load")
        elif (
            status == "succeeded"
            and conn.execute(
                select(func.count())
                .select_from(runs)
                .where(runs.c.restored_from_run_id == run_id, runs.c.id.in_(kept_runs))
            ).scalar_one()
        ):
            out.refused.append(f"load #{run_id} is the base of a load that stays")
    raw = m.RawRow.__table__
    if loads and _count(
        conn, raw, and_(raw.c.origin_load_run_id.in_(loads), raw.c.load_run_id.not_in(loads))
    ):
        out.refused.append("rows of a load that stays came in with one of these loads")
    if out.refused:
        return out

    audit, uploads, files = m.AuditLog.__table__, m.Upload.__table__, m.UploadFile.__table__
    events, requests = m.EventLog.__table__, m.RequestLog.__table__
    inputs, issues = m.LoadInput.__table__, m.DataIssue.__table__
    audit_where = or_(audit.c.actor.in_(TEST_ACTORS), audit.c.action.in_(HOUSEKEEPING_ACTIONS))
    upload_where = or_(
        uploads.c.created_by.in_(TEST_ACTORS), uploads.c.load_run_id.in_(loads) if loads else False
    )
    upload_ids = [r for (r,) in conn.execute(select(uploads.c.id).where(upload_where)).all()]
    load_event = events.c.details["load_run_id"].as_integer().in_(loads) if loads else False
    test_requests = select(requests.c.request_id).where(requests.c.actor.in_(TEST_ACTORS))
    event_where = or_(events.c.request_id.in_(test_requests), load_event)
    out.audit_rows = _count(conn, audit, audit_where)
    out.uploads = len(upload_ids)
    out.upload_files = _count(conn, files, files.c.upload_id.in_(upload_ids)) if upload_ids else 0
    out.load_runs = loads
    out.load_inputs = _count(conn, inputs, inputs.c.load_run_id.in_(loads)) if loads else 0
    out.data_issues = _count(conn, issues, issues.c.load_run_id.in_(loads)) if loads else 0
    out.raw_rows = _count(conn, raw, raw.c.load_run_id.in_(loads)) if loads else 0
    out.events = _count(conn, events, event_where)
    out.requests = _count(conn, requests, requests.c.actor.in_(TEST_ACTORS))
    if not apply:
        return out

    if conn.dialect.name == "postgresql":
        # Deleting a load's raw rows makes Postgres confirm no clean row points at each one, which can
        # pass Supabase's 2-minute statement limit. Lift it for THIS transaction only, as pruning does.
        conn.execute(text(f"SET LOCAL statement_timeout = '{LOAD_STATEMENT_TIMEOUT}'"))
    conn.execute(delete(audit).where(audit_where))
    if upload_ids:
        conn.execute(delete(files).where(files.c.upload_id.in_(upload_ids)))
        conn.execute(delete(uploads).where(uploads.c.id.in_(upload_ids)))
    if loads:
        conn.execute(update(runs).where(runs.c.id.in_(loads)).values(restored_from_run_id=None))
        conn.execute(delete(issues).where(issues.c.load_run_id.in_(loads)))
        conn.execute(delete(raw).where(raw.c.load_run_id.in_(loads)))
        conn.execute(delete(inputs).where(inputs.c.load_run_id.in_(loads)))
        conn.execute(delete(runs).where(runs.c.id.in_(loads)))
    conn.execute(delete(events).where(event_where))
    conn.execute(delete(requests).where(requests.c.actor.in_(TEST_ACTORS)))
    return out
