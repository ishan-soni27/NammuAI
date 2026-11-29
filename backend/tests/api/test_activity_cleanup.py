"""Activity shows imports, downloads and real changes; test and setup noise can be cleared (ADR-036)."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.db import models as m
from app.services.housekeeping import clean_activity

V = "/api/v1"


def _count(engine: Engine, sql: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(sql)).scalar_one())


def test_a_download_is_recorded_with_who_and_for_which_day(api: TestClient) -> None:
    r = api.get(f"{V}/exports/order-list.csv", params={"by": "Dana"})
    assert r.status_code == 200
    row = next(a for a in api.get(f"{V}/audit-log").json() if a["action"] == "export.download")
    assert (row["actor"], row["entity_id"], row["after"]["for"]) == ("Dana", "order-list", "2026-11-16")
    assert row["after"]["rows"] > 0


def test_imports_are_listed_in_plain_words(api: TestClient) -> None:
    imports = api.get(f"{V}/activity/imports").json()
    assert [(i["how"], i["result"], i["count_date"]) for i in imports] == [("laptop", "loaded", "2026-11-15")]


def test_test_and_setup_noise_is_cleared_and_nothing_else(api: TestClient, db_engine: Engine) -> None:
    # Noise like live had: a test change, a test upload, a housekeeping change, a failed setup load.
    with db_engine.begin() as conn:
        current = conn.execute(text("SELECT max(id) FROM load_runs")).scalar_one()
        conn.execute(
            m.AuditLog.__table__.insert().values(
                actor="Claude (live smoke test)",
                action="po_eta.set",
                entity_type="po_eta_override",
                entity_id="X/1",
            )
        )
        conn.execute(
            m.AuditLog.__table__.insert().values(
                actor="Ishan",
                action="vendor_settings.confirm_from_email",
                entity_type="vendor_settings",
                entity_id="BXE",
            )
        )
        conn.execute(
            m.AuditLog.__table__.insert().values(
                actor="Dana", action="po_eta.set", entity_type="po_eta_override", entity_id="PO-1/1"
            )
        )
        conn.execute(
            m.Upload.__table__.insert().values(
                kind="bluetide",
                status="discarded",
                created_by="Claude (live smoke test)",
                updated_by="Claude (live smoke test)",
            )
        )
        setup = conn.execute(
            m.LoadRun.__table__.insert()
            .values(status="failed", as_of_date=date(2026, 11, 16), files=[], summary={})
            .returning(m.LoadRun.__table__.c.id)
        ).scalar_one()
    with db_engine.begin() as conn:
        assert clean_activity(conn, [current], apply=False).refused == [
            f"load #{current} is the current load"
        ]
        dry = clean_activity(conn, [setup], apply=False)
        assert (dry.audit_rows, dry.uploads, dry.load_runs) == (2, 1, [setup])
    with db_engine.begin() as conn:
        clean_activity(conn, [setup], apply=True)
    assert (
        _count(db_engine, "SELECT count(*) FROM audit_log WHERE actor = 'Dana'") == 1
    )  # Dana's change stays
    assert _count(db_engine, "SELECT count(*) FROM audit_log") == 1
    assert _count(db_engine, f"SELECT count(*) FROM load_runs WHERE id = {setup}") == 0
    assert _count(db_engine, f"SELECT count(*) FROM load_runs WHERE id = {current}") == 1
    assert api.get(f"{V}/data-issues/summary").json()["total"] > 0  # What we cleaned up stays
    assert api.get(f"{V}/dashboard").json()["summary"]["too_late"] == 3  # the numbers don't change


def test_a_load_made_before_the_second_check_gets_it_from_its_stored_files(
    api: TestClient, db_engine: Engine
) -> None:
    # Live's current load predates storing the check with each load: the Data page runs it on that load's files.
    from app.api.v1 import activity
    from app.loader.reference import reference_texts

    with db_engine.begin() as conn:
        run_id = conn.execute(text("SELECT max(id) FROM load_runs")).scalar_one()
        conn.execute(
            m.LoadRun.__table__.update()
            .where(m.LoadRun.__table__.c.id == run_id)
            .values(summary={"snapshot_date": "2026-11-15"}, reference=reference_texts())
        )
    activity._checks_cache.clear()
    checks = api.get(f"{V}/data-issues/summary").json()["checks"]
    assert len(checks) == 6 and all(c["passed"] for c in checks)
