"""Past days and undo (ADR-035; Ishan 2026-11-29), on the real data.

Ishan: "I want to be able to check the views and analysis of past history ... I don't want [new uploads] to be an
issue." And: what if a wrong file is loaded, can it be removed? So:
  - every load keeps a compressed copy of its files (a year), and a past day is rebuilt from the load that was
    current on it, with what Dana knows now;
  - a past day opens read only; editing needs the four-box warning (X-Past-Edit: confirmed) and is logged;
  - the last load can be undone: the previous load's files come back, sales history included.

Next week's files here: the Sun Nov 22 count (SHR-1620's New Bedford lot drops from 260 to 100 cases) and a sales
file with one extra (made-up) order, loaded when it IS next week (today Mon Nov 23).
"""

from __future__ import annotations

import gzip
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.db import models as m
from app.loader import history
from app.loader.read_raw import RAW_FILES, read_raw_bytes
from app.loader.types import RawFile, RawRecord, SourceRef
from app.loader.write import _prune_history
from tests.api.test_imports import RAW, V, _put, _start
from tests.conftest import clear_config_caches

NOV16 = {"X-As-Of": "2026-11-16"}
JUNK_ORDER = (
    b"SO-999999,1,2026-11-20,2026-11-25,G01,Seabright Markets,SHR-1620,WHITE SHRIMP 16/20 EZ PEEL 10X2LB,"
    b"50,CS,132.90,6645.00,OPEN,M. Ruiz\r\n"
)


def _count(engine: Engine, sql: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(sql)).scalar_one())


def _next_week(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> int:
    """Load next week's stock count and sales file (today Mon Nov 23). Returns its load run id."""
    monkeypatch.setenv("AS_OF_DATE", "2026-11-23")
    clear_config_caches()
    stock = (RAW / RAW_FILES["inventory_on_hand"]).read_bytes()
    stock = stock.replace(b"2026-11-15", b"2026-11-22").replace(b"2026-11-14", b"2026-11-21")
    stock = stock.replace(b"NB,L260921-01,260,CS", b"NB,L260921-01,100,CS")
    sales = (RAW / RAW_FILES["sales_lines"]).read_bytes() + JUNK_ORDER
    upload = _start(api)
    assert _put(api, upload, "inventory_on_hand", stock, "stock.csv").status_code == 200
    assert _put(api, upload, "sales_lines", sales, "sales.csv").status_code == 200
    checked = api.post(f"{V}/imports/{upload}/check").json()
    assert checked["confirm_code"], checked["report"]["blockers"]
    loaded = api.post(f"{V}/imports/{upload}/load", json={"confirm_code": checked["confirm_code"]})
    assert loaded.status_code == 200, loaded.text
    return loaded.json()["load_run_id"]


def _summary(d: dict) -> tuple[int, ...]:
    s = d["summary"]
    return (s["out_of_stock"], s["too_late"], s["overdue"], s["order_this_week"], s["order_soon"], s["fine"])


# ---- Each load keeps its files ---------------------------------------------------------------------


def test_each_load_keeps_a_compressed_copy_of_its_files(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        run_id = conn.execute(text("SELECT max(id) FROM load_runs")).scalar_one()
        stored = conn.execute(
            text("SELECT slot, length(content) FROM load_inputs WHERE load_run_id = :r"), {"r": run_id}
        ).all()
        assert {slot for slot, _ in stored} == set(RAW_FILES)
        assert sum(size for _, size in stored) < 600_000  # about 0.36 MB for all seven
        files = conn.execute(text("SELECT files FROM load_runs WHERE id = :r"), {"r": run_id}).scalar_one()
        files = json.loads(files) if isinstance(files, str) else files  # SQLite returns the JSON as text
        from_copy = history.files_of_run(conn, run_id, None)
        for slot, name in RAW_FILES.items():
            from_raw_rows = history.raw_file_from_run(conn, run_id, files, slot, name)
            assert from_copy is not None and from_raw_rows is not None
            assert [r.data for r in from_copy[slot].records] == [r.data for r in from_raw_rows.records]
            assert [r.row_hash for r in from_copy[slot].records] == [
                r.row_hash for r in from_raw_rows.records
            ]


def test_the_copy_is_exact_even_for_odd_rows() -> None:
    records = (
        RawRecord(SourceRef("f.csv", 2), {"a": "1", "b": ""}, "h1"),
        RawRecord(SourceRef("f.csv", 3, origin=7), {"b": "x", "a": "2"}, "h2"),  # other column order
        RawRecord(SourceRef("f.csv", 4), {"a": "3"}, "h3"),  # a missing column
    )
    real = read_raw_bytes(b"a,b\r\n1,\r\n", "f.csv", "x")
    records = (RawRecord(records[0].source, records[0].data, real.records[0].row_hash), *records[1:])
    raw = RawFile("x", "f.csv", "sha", records)
    back = history.decode_file(history.encode_file(raw), "x", "f.csv", "sha")
    assert back.records == raw.records


def test_copies_older_than_a_year_are_dropped_but_the_one_covering_the_start_stays(db_engine: Engine) -> None:
    with db_engine.begin() as conn:
        for rid, snap in [(101, "2025-06-01"), (102, "2025-10-01"), (103, "2025-12-01"), (104, "2026-11-15")]:
            conn.execute(
                m.LoadRun.__table__.insert().values(
                    id=rid,
                    status="succeeded",
                    as_of_date=date.fromisoformat(snap),
                    files=[],
                    summary={"snapshot_date": snap},
                )
            )
            conn.execute(
                m.LoadInput.__table__.insert().values(
                    load_run_id=rid, slot="items", file_name="i.csv", sha256="s", rows=1, content=b"x"
                )
            )
        _prune_history(conn, 104, date(2026, 11, 15), 365)
        left = set(
            conn.execute(text("SELECT load_run_id FROM load_inputs WHERE load_run_id > 100")).scalars()
        )
    # The cutoff is Nov 15, 2025: Jun 1 goes; Oct 1 stays (it was current on Nov 15, 2025); Dec 1 is inside.
    assert left == {102, 103, 104}


# ---- Past days ---------------------------------------------------------------------------------------


def test_after_next_weeks_upload_nov_16_is_still_there_exactly_as_it_was(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = api.get(f"{V}/dashboard").json()  # today pinned to Nov 16: the assignment's day
    shr_before = api.get(f"{V}/items/SHR-1620").json()
    _next_week(api, monkeypatch)
    health = api.get(f"{V}/health").json()
    assert (health["snapshot_date"], health["history_from"]) == ("2026-11-22", "2026-11-16")
    now = api.get(f"{V}/dashboard").json()
    assert now["data_snapshot_date"] == "2026-11-22"
    past = api.get(f"{V}/dashboard", headers=NOV16).json()
    assert (past["as_of"], past["data_snapshot_date"], past["data_date"]) == (
        "2026-11-16",
        "2026-11-15",
        "2026-11-16",
    )
    assert _summary(past) == _summary(before) == (0, 3, 1, 5, 5, 16)
    assert past["summary"]["sentences"] == before["summary"]["sentences"]
    # The item page reads that load's own lots: New Bedford still has 260 cases on Nov 16, 100 now.
    shr_past = api.get(f"{V}/items/SHR-1620", headers=NOV16).json()
    lots = {lot["location_code"]: lot["qty"] for lot in shr_past["lots"]}
    assert lots == {lot["location_code"]: lot["qty"] for lot in shr_before["lots"]} and lots["NB"] == 260
    assert {lot["location_code"]: lot["qty"] for lot in api.get(f"{V}/items/SHR-1620").json()["lots"]}[
        "NB"
    ] == 100
    assert shr_past["card"]["run_out_date"] == shr_before["card"]["run_out_date"] == "2026-12-14"
    # Downloads follow too.
    csv_past = api.get(f"{V}/exports/order-list.csv?as_of=2026-11-16")
    assert "kestrel-bay-order-list-2026-11-16.csv" in csv_past.headers["content-disposition"]


def test_a_past_day_outside_the_kept_history_is_refused(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _next_week(api, monkeypatch)
    r = api.get(f"{V}/dashboard", headers={"X-As-Of": "2026-11-15"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "view_date_out_of_range"
    assert "Mon Nov 16" in r.json()["error"]["message"]
    # A day between the two counts uses the earlier one, estimated forward.
    mid = api.get(f"{V}/dashboard", headers={"X-As-Of": "2026-11-20"}).json()
    assert (mid["data_snapshot_date"], mid["days_since_count"]) == ("2026-11-15", 5)


def test_a_past_day_is_read_only_until_editing_is_turned_on(
    api: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _next_week(api, monkeypatch)
    url = f"{V}/purchase-orders/PO-260394/lines/1"
    r = api.patch(url, json={"eta": "2026-12-04"}, headers=NOV16)
    assert r.status_code == 409 and r.json()["error"]["code"] == "past_day_read_only"
    for blocked in (
        api.post(f"{V}/items/SHR-1620/handled", json={"qty": 400, "eta": "2026-12-04"}, headers=NOV16),
        api.patch(f"{V}/vendors/BXE", json={"lead_time_days": 70}, headers=NOV16),
    ):
        assert blocked.status_code == 409, blocked.text
    ok = api.patch(url, json={"eta": "2026-12-04"}, headers={**NOV16, "X-Past-Edit": "confirmed"})
    assert ok.status_code == 200, ok.text
    events = api.get(f"{V}/events").json()
    rows = events if isinstance(events, list) else events.get("rows", events.get("items", []))
    edit = next(e for e in rows if e["event"] == "past_day_edit")
    assert edit["details"]["viewed_as_of"] == "2026-11-16" and edit["details"]["action"] == "po_eta.set"
    # Today (the latest load) is never locked.
    assert api.patch(url, json={"eta": None}).status_code == 200


# ---- Undo --------------------------------------------------------------------------------------------


def test_undo_puts_back_the_previous_load_and_its_sales_history(
    api: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sales_before = _count(db_engine, "SELECT count(*) FROM sales_lines")
    assert api.get(f"{V}/loads/undo").json()["possible"] is False  # only one load so far
    first = _count(db_engine, "SELECT max(id) FROM load_runs")
    second = _next_week(api, monkeypatch)
    assert _count(db_engine, "SELECT count(*) FROM sales_lines") == sales_before + 1  # the made-up order
    preview = api.get(f"{V}/loads/undo").json()
    assert preview["possible"] and preview["undo"]["load_run_id"] == second
    assert preview["restore"]["load_run_id"] == first and preview["restore"]["snapshot_date"] == "2026-11-15"
    assert api.post(f"{V}/loads/undo", json={"load_run_id": first}).status_code == 409  # not the latest
    r = api.post(f"{V}/loads/undo", json={"load_run_id": second})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["undone_load_run_id"], out["restored_from_run_id"], out["snapshot_date"]) == (
        second,
        first,
        "2026-11-15",
    )
    # The data is the first load's again: the count, the lots and the sales (the made-up order is gone).
    assert api.get(f"{V}/health").json()["snapshot_date"] == "2026-11-15"
    assert _count(db_engine, "SELECT count(*) FROM sales_lines") == sales_before
    assert _count(db_engine, "SELECT count(*) FROM sales_lines WHERE order_no = 'SO-999999'") == 0
    lots = {lot["location_code"]: lot["qty"] for lot in api.get(f"{V}/items/SHR-1620").json()["lots"]}
    assert lots["NB"] == 260
    runs = {r["id"]: r for r in api.get(f"{V}/load-runs").json()}
    assert runs[second]["status"] == "undone" and runs[second]["undone_by"] == "Dana"
    assert runs[out["new_load_run_id"]]["restored_from_run_id"] == first
    assert api.get(f"{V}/imports").json()[0]["status"] == "undone"
    actions = [a["action"] for a in api.get(f"{V}/audit-log").json()]
    assert "load.undo" in actions
    # Nothing left to undo (the first load is the only one that counts), and next week's files load again.
    assert api.get(f"{V}/loads/undo").json()["possible"] is False
    assert _next_week(api, monkeypatch) > out["new_load_run_id"]


# ---- Upload safety ---------------------------------------------------------------------------------


def test_a_wrong_file_is_named_as_uploaded_and_binary_files_are_refused_plainly(api: TestClient) -> None:
    upload = _start(api)
    r = _put(api, upload, "inventory_on_hand", b"date,amount\r\n2026-01-01,12.50\r\n", "budget.csv")
    assert r.status_code == 422 and r.json()["error"]["message"].startswith("budget.csv doesn't look like")
    r = _put(api, upload, "inventory_on_hand", b"PK\x03\x04\x14\x00\x00\x00binary", "stock.xlsx")
    assert r.status_code == 422 and "isn't a plain CSV file" in r.json()["error"]["message"]
    utf16 = (RAW / RAW_FILES["items"]).read_bytes().decode("utf-8").encode("utf-16")
    assert _put(api, upload, "items", utf16, "items.csv").status_code == 422
    assert api.get(f"{V}/imports/{upload}").json()["max_file_bytes"] == 4_400_000


def test_an_excel_plain_csv_is_read_with_a_warning(api: TestClient) -> None:
    vendors = (RAW / RAW_FILES["vendors"]).read_bytes()
    assert "Frío".encode() in vendors
    excel = vendors.decode("utf-8").encode("cp1252")  # what Excel's plain "CSV" does to "Frío"
    upload = _start(api)
    assert _put(api, upload, "vendors", excel, "vendors.csv").status_code == 200
    report = api.post(f"{V}/imports/{upload}/check").json()["report"]
    assert any("saved by Excel as plain CSV" in w for w in report["warnings"])


def test_start_over_deletes_the_files_bytes(api: TestClient, db_engine: Engine) -> None:
    upload = _start(api)
    _put(api, upload, "items", (RAW / RAW_FILES["items"]).read_bytes(), "items.csv")
    assert api.delete(f"{V}/imports/{upload}").json()["status"] == "discarded"
    with db_engine.connect() as conn:
        content, name = conn.execute(
            text("SELECT content, file_name FROM upload_files WHERE upload_id = :u"), {"u": upload}
        ).one()
    assert content is None and name == "items.csv"  # the log keeps the name, not the file


def test_rows_read_back_in_postgres_key_order_still_encode_small() -> None:
    # Postgres (JSONB) gives a raw row's keys back sorted by length, then name, not in BlueTide's column order.
    # The hashes were computed in BlueTide's order, so the copy is encoded in that order and stores none of them.
    raw = read_raw_bytes(
        (RAW / RAW_FILES["sales_lines"]).read_bytes(), "bluetide_sales_lines.csv", "sales_lines"
    )
    jsonb = RawFile(
        raw.logical_name,
        raw.file_name,
        raw.sha256,
        tuple(
            RawRecord(r.source, dict(sorted(r.data.items(), key=lambda kv: (len(kv[0]), kv[0]))), r.row_hash)
            for r in raw.records
        ),
    )
    encoded = history.encode_file(jsonb)
    doc = json.loads(gzip.decompress(encoded))
    assert doc["hashes"] == {} and len(encoded) < 400_000
    back = history.decode_file(encoded, "sales_lines", raw.file_name, raw.sha256)
    assert [(r.data, r.row_hash) for r in back.records] == [(r.data, r.row_hash) for r in raw.records]


def test_undo_to_a_load_stored_without_seeds_uses_the_newest_seeds(
    api: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Live had laptop loads from before each load kept its reference seeds (#2, #4, #5). Undoing back to one of
    # them must work, with the newest seeds, and the preview must agree with the undo.
    first = _count(db_engine, "SELECT max(id) FROM load_runs")
    second = _next_week(api, monkeypatch)
    # Like live: neither load involved has seeds; only a newer load row does (here a failed attempt).
    with db_engine.begin() as conn:
        seeds = conn.execute(
            text("SELECT reference FROM load_runs WHERE id = :b"), {"b": second}
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO load_runs (status, as_of_date, files, summary, reference) "
                "VALUES ('failed', '2026-11-23', '[]', '{}', :r)"
            ),
            {"r": seeds},
        )
        conn.execute(
            text("UPDATE load_runs SET reference = NULL WHERE id IN (:a, :b)"), {"a": first, "b": second}
        )
    preview = api.get(f"{V}/loads/undo").json()
    assert preview["possible"] is True and preview["restore"]["load_run_id"] == first
    r = api.post(f"{V}/loads/undo", json={"load_run_id": second})
    assert r.status_code == 200, r.text
    assert api.get(f"{V}/health").json()["snapshot_date"] == "2026-11-15"


# ---- The second check (ADR-036) --------------------------------------------------------------------


def test_the_data_page_shows_the_second_check_on_the_latest_load(api: TestClient) -> None:
    checks = api.get(f"{V}/data-issues/summary").json()["checks"]
    assert [c["key"] for c in checks] == [
        "unique",
        "references",
        "one_night",
        "sane_values",
        "accounted",
        "recount",
    ]
    assert all(c["passed"] for c in checks)


def test_an_upload_the_second_check_fails_cannot_be_loaded(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.loader import pipeline
    from app.loader.check import Check

    def failing(*_args: object) -> tuple[Check, ...]:
        return (
            Check(
                "recount",
                "Stock per item matches a recount of the raw file",
                True,
                1,
                ("SHR-1620: 480 vs 481",),
            ),
        )

    monkeypatch.setattr(pipeline, "second_check", failing)
    upload = _start(api)
    _put(api, upload, "items", (RAW / RAW_FILES["items"]).read_bytes(), "items.csv")
    checked = api.post(f"{V}/imports/{upload}/check").json()
    assert checked["confirm_code"] is None
    assert any(
        b.startswith("Second check failed: stock per item matches") for b in checked["report"]["blockers"]
    )
    assert checked["report"]["checks"][0]["passed"] is False
