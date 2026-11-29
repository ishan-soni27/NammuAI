"""Health check logic: can we reach the database, and when was data last loaded?

Purpose
    Backs `GET /api/v1/health`, which serves three audiences:
      - uptime checks (is the API up?),
      - the daily Vercel cron in backend/vercel.json (it touches the DB, which stops Supabase's
        free tier from pausing the project after a week idle, §15),
      - the web app, which shows "Data as of ..." and a friendly message if the DB is down.

Key decision
    This never raises. A database problem is reported as `db = "down"` instead of an
    exception. The endpoint can then always answer 200, and the UI can say exactly what is
    wrong ("the database isn't responding") instead of a generic failure.

How to change this
    Add a check (e.g. "is the latest load older than a week?"): extend `DatabaseHealth`
    and compute it in `check_database`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from app.db.models import LoadRun
from app.db.session import DatabaseNotConfiguredError, get_engine

logger = logging.getLogger(__name__)

DbState = Literal["ok", "down", "not_configured"]


@dataclass(frozen=True)
class DatabaseHealth:
    db: DbState
    schema_ready: bool  # False until `alembic upgrade head` has run
    last_load_at: datetime | None  # finish time of the latest successful load run
    snapshot_date: date | None = None  # its BlueTide stock count date ("today" is the day after)
    history_from: date | None = None  # the earliest day "view as of" can show (ADR-035)
    count_dates: tuple[date, ...] = ()  # every count that can be viewed, oldest first (the header names it)


def check_database() -> DatabaseHealth:
    """Ping the database and read the latest successful load time. Never raises."""
    try:
        engine = get_engine()
    except DatabaseNotConfiguredError:
        return DatabaseHealth(db="not_configured", schema_ready=False, last_load_at=None)

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            try:
                latest = conn.execute(
                    select(LoadRun.finished_at, LoadRun.summary)
                    .where(LoadRun.status == "succeeded")
                    .order_by(LoadRun.id.desc())
                    .limit(1)
                ).first()
                earliest, counts = _history(conn) if latest is not None else (None, ())
            except ProgrammingError:
                # Connected, but the tables don't exist yet (migrations not run).
                logger.warning("database reachable but schema missing; run `alembic upgrade head`")
                return DatabaseHealth(db="ok", schema_ready=False, last_load_at=None)
    except SQLAlchemyError:
        logger.warning("database check failed", exc_info=True)
        return DatabaseHealth(db="down", schema_ready=False, last_load_at=None)

    if latest is None:
        return DatabaseHealth(db="ok", schema_ready=True, last_load_at=None)
    snapshot = (latest.summary or {}).get("snapshot_date")
    return DatabaseHealth(
        db="ok",
        schema_ready=True,
        last_load_at=latest.finished_at,
        snapshot_date=date.fromisoformat(snapshot) if snapshot else None,
        history_from=earliest,
        count_dates=counts,
    )


def _history(conn: object) -> tuple[date | None, tuple[date, ...]]:
    """The earliest viewable day and the counts that can be viewed (services/planning_inputs), or nothing
    if the history table isn't there yet (before migration 0008)."""
    from app.config.business_rules import get_business_rules, server_today
    from app.services.planning_inputs import history_from, succeeded_loads

    try:
        earliest = history_from(conn, server_today(), get_business_rules().history_keep_days)  # type: ignore[arg-type]
    except ProgrammingError:
        return None, ()
    # The counts behind every viewable day: from the one in effect on the first day, then every later one.
    all_counts = sorted({x.snapshot_date for x in succeeded_loads(conn) if x.snapshot_date})  # type: ignore[arg-type]
    if earliest is None:
        return None, tuple(all_counts[-1:])
    start = max((c for c in all_counts if c < earliest), default=None)
    counts = [c for c in all_counts if start is None or c >= start]
    return earliest, tuple(counts)
