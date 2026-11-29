"""The app opens on the latest count's data date, not Boston's calendar date (ADR-037, Ishan 2026-11-29).

Here AS_OF_DATE is unset (the production setup) and Boston's clock reads Sat Dec 5, 2026: 20 days after
BlueTide's count of Sun Nov 15. With no day named, every number is still Mon Nov 16's (the data date);
"See today" (X-As-Of = the calendar date) shows Dec 5, with the stock since the count estimated.
"""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import clock
from tests.conftest import clear_config_caches

V = "/api/v1"
TODAY = "2026-12-05"


@pytest.fixture
def real_clock_dec5(monkeypatch: pytest.MonkeyPatch) -> None:
    """AS_OF_DATE unset; Boston's calendar reads Dec 5 (the one sanctioned clock read, patched)."""
    monkeypatch.delenv("AS_OF_DATE", raising=False)
    monkeypatch.setattr(clock, "business_today", lambda tz: date(2026, 12, 5))
    clear_config_caches()


def _counts(d: dict) -> tuple:
    s = d["summary"]
    keys = ("out_of_stock", "too_late", "overdue", "order_this_week", "order_soon", "fine")
    return tuple(s[k] for k in keys) + (round(s["inside_six_months_value"]),)


def test_no_header_opens_on_the_data_date_with_the_same_numbers_as_viewing_it(
    api: TestClient, real_clock_dec5: None
) -> None:
    default = api.get(f"{V}/dashboard").json()
    nov16 = api.get(f"{V}/dashboard", headers={"X-As-Of": "2026-11-16"}).json()
    assert (default["as_of"], default["data_date"], default["days_since_count"]) == (
        "2026-11-16",
        "2026-11-16",
        1,
    )
    assert _counts(default) == _counts(nov16) == (0, 3, 1, 5, 5, 16, 108799)
    assert [i["item_code"] for i in default["order_items"]] == [i["item_code"] for i in nov16["order_items"]]


def test_see_today_shows_the_calendar_date_with_the_stock_estimated(
    api: TestClient, real_clock_dec5: None
) -> None:
    d = api.get(f"{V}/dashboard", headers={"X-As-Of": TODAY}).json()
    assert (d["as_of"], d["data_date"], d["days_since_count"]) == (TODAY, "2026-11-16", 20)
    shr = next(i for i in d["order_items"] if i["item_code"] == "SHR-2125")
    # 20 days on, SHR-2125 has run out by the estimate (it was Too late on Nov 16).
    assert shr["status"] == "OUT_OF_STOCK" and shr["sellable"] == 90 and shr["sellable_now"] == 0
    # Today is not a past day: an edit goes through without the four-box unlock.
    r = api.patch(
        f"{V}/purchase-orders/PO-260394/lines/1", json={"eta": "2026-12-20"}, headers={"X-As-Of": TODAY}
    )
    assert r.status_code == 200, r.text


def test_the_default_day_is_not_locked(api: TestClient, real_clock_dec5: None) -> None:
    r = api.patch(f"{V}/purchase-orders/PO-260394/lines/1", json={"eta": "2026-12-20"})
    assert r.status_code == 200, r.text


def test_a_day_after_today_is_still_refused(api: TestClient, real_clock_dec5: None) -> None:
    r = api.get(f"{V}/dashboard", headers={"X-As-Of": "2026-12-06"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "view_date_out_of_range"
    assert "Sat Dec 5" in r.json()["error"]["message"]


def test_health_reports_the_default_day_and_the_calendar_date(api: TestClient, real_clock_dec5: None) -> None:
    h = api.get(f"{V}/health").json()
    assert (h["as_of"], h["calendar_today"], h["snapshot_date"], h["data_date"]) == (
        "2026-11-16",
        TODAY,
        "2026-11-15",
        "2026-11-16",
    )
    assert (h["days_since_count"], h["calendar_days_since_count"]) == (1, 20)


def test_a_download_with_no_day_uses_the_data_date(api: TestClient, real_clock_dec5: None) -> None:
    plain = api.get(f"{V}/exports/order-list.csv")
    today = api.get(f"{V}/exports/order-list.csv?as_of={TODAY}")
    assert "kestrel-bay-order-list-2026-11-16.csv" in plain.headers["content-disposition"]
    assert f"kestrel-bay-order-list-{TODAY}.csv" in today.headers["content-disposition"]
    assert plain.content == api.get(f"{V}/exports/order-list.csv?as_of=2026-11-16").content


def test_before_any_load_the_default_is_the_calendar_date(client: TestClient, real_clock_dec5: None) -> None:
    # No database configured (conftest): no load, so health falls back to Boston's date.
    h = client.get(f"{V}/health").json()
    assert (h["as_of"], h["calendar_today"], h["snapshot_date"]) == (TODAY, TODAY, None)
