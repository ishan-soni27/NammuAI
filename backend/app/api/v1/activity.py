"""Data notes, activity and settings: the "show me why" pages (BUILD_PROMPT §8.5, §9.4, §10).

GET  /data-issues/summary   what we cleaned up and why, grouped by trap (latest successful load)
GET  /data-issues           the individual rows, filterable, each with its original CSV values
GET  /audit-log             who changed what, before and after
GET  /events                notable events and errors (api, loader, web)
GET  /load-runs             every load attempt, with file checksums and counts
GET  /settings              the business rules and where each number comes from (read-only in v1)
POST /client-events         the website reports its own errors here (source "web")
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import request_rules
from app.api.v1 import schemas as s
from app.config.business_rules import BusinessRules, rules_for_load
from app.db import models as m
from app.db.session import get_db
from app.loader import history
from app.loader.pipeline import build_dataset
from app.loader.reference import load_reference_from_texts
from app.loader.report import TRAP_TITLES
from app.services.audit import record_event
from app.services.planning_inputs import latest_load

router = APIRouter(tags=["Data notes, activity and settings"])


# load run id -> its second check, for loads made before the check was stored with each load (ADR-036)
_checks_cache: dict[int, list[dict[str, Any]]] = {}


def _checks_for(db: Session, run_id: int) -> list[dict[str, Any]]:
    """The second check on a load: stored with it, or (older loads) run once on the files it used."""
    run = db.get(m.LoadRun, run_id)
    stored = (run.summary or {}).get("checks") if run else None
    if stored:
        return list(stored)
    if run_id not in _checks_cache:
        files = history.files_of_run(db, run_id, run.files if run else None)
        snapshot = (run.summary or {}).get("snapshot_date") if run else None
        texts = (run.reference if run else None) or db.scalars(
            select(m.LoadRun.reference).where(m.LoadRun.reference.is_not(None)).order_by(m.LoadRun.id.desc())
        ).first()
        if files is None or not snapshot or not texts:
            return []
        result = build_dataset(
            files, load_reference_from_texts(texts), rules_for_load(date.fromisoformat(snapshot))
        )
        _checks_cache[run_id] = [c.as_dict() for c in result.checks]
    return _checks_cache[run_id]


@router.get("/data-issues/summary", response_model=s.DataIssueSummaryOut)
def data_issue_summary(db: Session = Depends(get_db)) -> s.DataIssueSummaryOut:
    run_id = latest_load(db).load_run_id
    if run_id is None:
        return s.DataIssueSummaryOut(load_run_id=None, total=0, by_trap=[])
    rows = db.execute(
        select(
            m.DataIssue.trap_id,
            m.DataIssue.rule_code,
            m.DataIssue.severity,
            m.DataIssue.action,
            func.count(),
            func.min(m.DataIssue.message),
        )
        .where(m.DataIssue.load_run_id == run_id)
        .group_by(m.DataIssue.trap_id, m.DataIssue.rule_code, m.DataIssue.severity, m.DataIssue.action)
    ).all()
    traps: dict[str | None, list[s.IssueRuleOut]] = {}
    for trap_id, rule, severity, action, count, example in rows:
        traps.setdefault(trap_id, []).append(
            s.IssueRuleOut(rule_code=rule, severity=severity, action=action, count=count, example=example)
        )
    by_trap = [
        s.IssueTrapOut(
            trap_id=trap_id,
            title=TRAP_TITLES.get(trap_id or "", "Rows we couldn't read"),
            count=sum(r.count for r in rules),
            rules=sorted(rules, key=lambda r: -r.count),
        )
        for trap_id, rules in sorted(traps.items(), key=lambda kv: kv[0] or "zz")
    ]
    return s.DataIssueSummaryOut(
        load_run_id=run_id,
        total=sum(t.count for t in by_trap),
        by_trap=by_trap,
        checks=[s.CheckOut(**c) for c in _checks_for(db, run_id)],
    )


@router.get("/data-issues", response_model=s.DataIssuePage)
def list_data_issues(
    trap_id: str | None = None,
    file: str | None = None,
    item: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> s.DataIssuePage:
    run_id = latest_load(db).load_run_id
    if run_id is None:
        return s.DataIssuePage(total=0, limit=limit, offset=offset, items=[])
    filters = [m.DataIssue.load_run_id == run_id]
    if trap_id:
        filters.append(m.DataIssue.trap_id == trap_id.upper())
    if file:
        filters.append(m.DataIssue.source_file == file)
    if item:
        filters.append(m.DataIssue.item_code == item.strip().upper())
    total = db.execute(select(func.count()).select_from(m.DataIssue).where(*filters)).scalar_one()
    rows = db.execute(
        select(m.DataIssue, m.RawRow.data)
        .outerjoin(m.RawRow, m.RawRow.id == m.DataIssue.raw_row_id)
        .where(*filters)
        .order_by(m.DataIssue.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return s.DataIssuePage(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            s.DataIssueOut(
                id=i.id,
                source_file=i.source_file,
                source_line_number=i.source_line_number,
                trap_id=i.trap_id,
                rule_code=i.rule_code,
                severity=i.severity,
                action=i.action,
                item_code=i.item_code,
                field=i.field,
                original_value=i.original_value,
                new_value=i.new_value,
                message=i.message,
                raw=raw,
            )
            for i, raw in rows
        ],
    )


@router.get("/audit-log", response_model=list[s.AuditOut])
def audit_log(limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)) -> list[s.AuditOut]:
    rows = db.scalars(select(m.AuditLog).order_by(m.AuditLog.id.desc()).limit(limit)).all()
    # Changes made while viewing a past day (ADR-035) carry the day viewed, from the event written with them.
    ids = {r.request_id for r in rows if r.request_id}
    viewed = (
        {
            e.request_id: (e.details or {}).get("viewed_as_of")
            for e in db.scalars(
                select(m.EventLog).where(m.EventLog.event == "past_day_edit", m.EventLog.request_id.in_(ids))
            ).all()
        }
        if ids
        else {}
    )
    out = []
    for r in rows:
        row = s.AuditOut.model_validate(r, from_attributes=True)
        row.viewed_as_of = viewed.get(r.request_id) if r.request_id else None
        out.append(row)
    return out


@router.get("/activity/imports", response_model=list[s.ImportActivityOut])
def import_activity(db: Session = Depends(get_db)) -> list[s.ImportActivityOut]:
    """Every import in plain words (ADR-036): uploads from the website, and loads from the laptop. A load that
    an undo put back is part of the undo, not a separate import; the undone load says who undid it."""
    runs = {r.id: r for r in db.scalars(select(m.LoadRun)).all()}
    out: list[s.ImportActivityOut] = []
    uploaded_runs: set[int] = set()
    for up in db.scalars(select(m.Upload).order_by(m.Upload.id.desc())).all():
        run = runs.get(up.load_run_id) if up.load_run_id else None
        if run is not None:
            uploaded_runs.add(run.id)
        result = {"loaded": "loaded", "undone": "undone", "discarded": "discarded", "failed": "failed"}.get(
            up.status, "in_progress"
        )
        snapshot = ((up.report or {}).get("snapshot_date")) or (
            (run.summary or {}).get("snapshot_date") if run else None
        )
        out.append(
            s.ImportActivityOut(
                when=up.updated_at or up.created_at,
                who=up.created_by,
                how="upload",
                count_date=snapshot,
                files=[
                    f.file_name
                    for f in db.scalars(select(m.UploadFile).where(m.UploadFile.upload_id == up.id))
                ],
                result=result,
                undone_by=run.undone_by if run else None,
                undone_at=run.undone_at if run else None,
                load_run_id=run.id if run else None,
            )
        )
    for run in runs.values():
        if run.id in uploaded_runs or run.restored_from_run_id is not None or run.status == "running":
            continue
        out.append(
            s.ImportActivityOut(
                when=run.finished_at or run.started_at,
                who="the laptop loader",
                how="laptop",
                count_date=(run.summary or {}).get("snapshot_date"),
                files=[f.get("name", "") for f in run.files or []],
                result={"succeeded": "loaded", "undone": "undone", "failed": "failed"}.get(
                    run.status, "failed"
                ),
                undone_by=run.undone_by,
                undone_at=run.undone_at,
                load_run_id=run.id,
            )
        )
    return sorted(out, key=lambda x: x.when, reverse=True)


@router.get("/events", response_model=list[s.EventOut])
def events(limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)) -> list[s.EventOut]:
    rows = db.scalars(select(m.EventLog).order_by(m.EventLog.id.desc()).limit(limit)).all()
    return [s.EventOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/load-runs", response_model=list[s.LoadRunOut])
def load_runs(db: Session = Depends(get_db)) -> list[s.LoadRunOut]:
    rows = db.scalars(select(m.LoadRun).order_by(m.LoadRun.id.desc())).all()
    return [s.LoadRunOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/settings", response_model=list[s.RuleOut])
def settings(rules: BusinessRules = Depends(request_rules)) -> list[s.RuleOut]:
    return [s.RuleOut(**rule) for rule in rules.describe()]


@router.post("/client-events", status_code=202)
def client_event(body: s.ClientEventIn, db: Session = Depends(get_db)) -> dict[str, str]:
    record_event(db, level=body.level, source="web", event=body.event, details=body.details)
    db.commit()
    return {"status": "accepted"}
