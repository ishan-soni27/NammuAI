"""Request dependencies shared by the routers.

`request_rules`: the business rules for this request (ADR-034, ADR-035, ADR-037).
  - default    = with no day named, the latest load's data date (the day after its count; ADR-037), or the
                 AS_OF_DATE override (tests, a fixed demo). Before any load, the calendar date;
  - today      = Boston's calendar date (config/clock.py; AS_OF_DATE pins it too): the "See today" view and
                 the last day a viewer can pick;
  - data date  = the day after the stock count of the load that describes the day being shown (the
                 projection starts there, and the stock between it and that day is estimated);
  - view as of = a viewer may pick another day (the header's "See today" and "view as of" send X-As-Of; a
                 plain download link sends ?as_of=). Any day from the first kept load (a year back) to today.
                 A day before the latest count is a PAST day: it uses the load that was current then.

`edit_rules`: the same, for requests that change something. On a past day they're refused unless the viewer
turned editing on (X-Past-Edit: confirmed, after the four-box warning; Ishan 2026-11-29), and the change is
also written to the event log as a past-day edit.
"""

from __future__ import annotations

from datetime import date

from fastapi import Depends, Header, Query
from sqlalchemy.orm import Session

from app.config.business_rules import (
    BusinessRules,
    default_day,
    get_business_rules,
    rules_for,
    server_today,
)
from app.db.session import get_db
from app.errors import AppError
from app.planning.explain import day
from app.services.planning_inputs import history_from, latest_load, load_for_day


def _view_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as error:
        raise AppError(422, "bad_view_date", f"{raw!r} isn't a date (use YYYY-MM-DD).") from error


def request_rules(
    db: Session = Depends(get_db),
    x_as_of: str | None = Header(default=None, alias="X-As-Of", include_in_schema=False),
    as_of: str | None = Query(default=None, include_in_schema=False),
) -> BusinessRules:
    latest = latest_load(db)
    today = server_today()
    view = _view_date(x_as_of) or _view_date(as_of)
    if view is None:
        return rules_for(latest.snapshot_date, default_day(latest.data_date))
    earliest = history_from(db, today, get_business_rules().history_keep_days) or view
    last = max(today, latest.data_date or today)
    if not earliest <= view <= last:
        raise AppError(
            422,
            "view_date_out_of_range",
            f"You can view from {day(earliest)} (the oldest BlueTide files kept) to today, {day(last)}.",
        )
    load = latest if latest.data_date and view >= latest.data_date else load_for_day(db, view)
    return rules_for(load.snapshot_date, view)


def edit_rules(
    rules: BusinessRules = Depends(request_rules),
    db: Session = Depends(get_db),
    x_past_edit: str | None = Header(default=None, alias="X-Past-Edit", include_in_schema=False),
) -> BusinessRules:
    """request_rules, plus the past-day lock: a change made while viewing a day before the latest count
    needs editing turned on (X-Past-Edit: confirmed). It applies to what the app knows NOW."""
    latest = latest_load(db)
    is_past = bool(rules.data_date and latest.data_date and rules.data_date < latest.data_date)
    if is_past and (x_past_edit or "").strip().lower() != "confirmed":
        raise AppError(
            409,
            "past_day_read_only",
            f"You're viewing a past day ({day(rules.as_of_date)}), which opens read only. Turn on "
            "editing first (it can cause errors), or go back to the latest count.",
        )
    return rules
