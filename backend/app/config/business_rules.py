"""Every tunable business number, in one file (BUILD_PROMPT §6).

Purpose
    If Dana, Walt or a reviewer asks "where does 6 months / 2 weeks / 60 days come from?",
    the answer is here. Each field records what it means, where the value came from
    (a transcript timestamp, an email question, or an assumption ID from
    docs/ASSUMPTIONS.md) and how to change it. That text is stored as field *metadata*
    so `GET /api/v1/settings` can show it to Dana verbatim. The docs and the running app
    therefore can't disagree.

How it fits
    The planning engine (`app/planning/`) is pure: it receives a `BusinessRules` instance
    as an argument and never imports settings or reads the clock. Services build the
    instance with `get_business_rules()` and pass it in. Tests construct their own
    instance with `dataclasses.replace(rules, ...)` to try other values.

What is NOT here
    - Per-vendor lead times and cushion: those are Dana's knowledge and live in the
      `vendor_settings` table (seeded from data/reference/vendor_settings_seed.csv,
      editable on the Lead times page).
    - Which locations are sellable: `locations` table (data/reference/locations.csv).
    - Pack sizes, stockout windows, excluded orders: data/reference/*.csv.

How to change this
    Edit the default below, update the "source" text if the reason changed, run
    `pytest`, and log the change in docs/PROMPT_LOG.md. For a live demo tweak without a
    deploy, AS_OF_DATE can also come from the environment. The others are deliberately
    code-reviewed constants (P1 item 8 would make some editable in the UI).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from app.config import clock
from app.config.settings import get_settings


def _rule(default: Any, *, doc: str, source: str, unit: str = "") -> Any:
    """Declare a rule field with its explanation attached as metadata.

    `doc` is plain English for Dana. `source` says why the value is what it is.
    `unit` is shown next to the value ("days", "weeks", "x").
    """
    return field(default=default, metadata={"doc": doc, "source": source, "unit": unit})


@dataclass(frozen=True)
class BusinessRules:
    """The business rules the planning engine runs on. Immutable on purpose.

    Frozen so a request can never mutate the shared rules by accident. To try a
    different value, build a new instance: `replace(rules, overstock_weeks=30)`.
    """

    # ---- Dates -------------------------------------------------------------------------
    as_of_date: date = _rule(
        date(2026, 11, 16),
        doc="The day the numbers are for. The app opens on the day after the latest BlueTide count; "
        "'See today' shows Boston's calendar date, and 'view as of' any day in the last year. Deadlines, "
        "statuses, expiry and the six-month line are judged on it. (This value is only the fallback for "
        "code with no clock or data, such as the golden tests: the assignment's Monday, November 16, 2026.)",
        source="Ishan 2026-11-29 (ADR-037): open on the latest count's data date. ADR-034: Boston's "
        "calendar for 'See today'. AS_OF_DATE in the environment pins it (tests); a viewer can pick "
        "another day (X-As-Of).",
    )
    data_date: date | None = _rule(
        None,
        doc="The day after the latest BlueTide stock count: the projection starts here, from the "
        "counted stock, and what we know (the selling rate, the season pattern, late POs) is measured "
        "to here. Between it and a later day shown the stock is estimated. None = the same as the day shown.",
        source="ADR-034 (Ishan's answers 2026-11-26: show both the count and an estimate; POs due "
        "since the count aren't counted).",
    )
    business_timezone: str = _rule(
        "America/New_York",
        doc="The timezone 'today' is read in (Kestrel Bay is in New Bedford, MA).",
        source="Ishan 2026-11-26: 'This will be running in Boston timing.'",
    )
    stale_data_days: int = _rule(
        7,
        unit="days",
        doc="How old BlueTide's stock count can get before the today view asks for this week's upload.",
        source="Ishan's weekly loop (ADR-032): Dana uploads every Monday. ADR-034, ADR-037.",
    )
    very_stale_data_days: int = _rule(
        14,
        unit="days",
        doc="How old the stock count can get before the today view turns red (two missed uploads).",
        source="ADR-034 (Claude's default, flagged to Ishan).",
    )

    # ---- Stuck with (§6.11) ------------------------------------------------------------
    six_month_line_months: int = _rule(
        6,
        unit="months",
        doc="A lot with less than this much life left (by its expiry date) is inside "
        "the six-month line: discount it or move it now.",
        source="Dana 00:03:30: 'nobody will take it with less than six months left.' (A12, T15)",
    )
    overstock_weeks: int = _rule(
        26,
        unit="weeks",
        doc="More than this many weeks of supply on hand counts as overstock.",
        source="Assumption A14 (not asked). 26 weeks = 6 months of supply.",
    )
    harbor_long_weeks: int = _rule(
        12,
        unit="weeks",
        doc="Stock at Harbor Cold Storage when the item has more than this many weeks "
        "of supply: paying storage on stock that won't be needed for months.",
        source="Walt 00:03:30: 'Long stock sitting at Harbor is the worst case.' "
        "Threshold is assumption A14.",
    )
    harbor_pallet_cost_per_month: float = _rule(
        30.0,
        unit="dollars per pallet per month",
        doc="What Harbor Cold Storage charges to keep one pallet for a month. The Harbor page turns "
        "cases into pallets with the cases per pallet Dana types for each item.",
        source="Dana's reply (P.S.): 'Harbor charges $30 per pallet per month.' (A16)",
    )
    cases_per_pallet_max: int = _rule(
        1000,
        unit="cases",
        doc="Largest number of cases per pallet Dana can type, to catch a typo like 6000 for 60.",
        source="Assumption A48: a typo guard, far above any pallet of frozen seafood cases.",
    )

    # ---- How BlueTide marks things (labels from the call; used by the loader) ------------
    # Not numbers, but business facts all the same: kept here so no code or prefix is
    # hard-coded in logic (invariant #4) and each one has a source.
    legacy_code_prefix: str = _rule(
        "ZZ-",
        doc="Item codes starting with this are old-system leftovers: never ordered, any "
        "stock is a write-off.",
        source="Dana 00:04:40: 'Anything starting with ZZ is from the old system.' (T05)",
    )
    fresh_code_prefix: str = _rule(
        "FR-",
        doc="Item codes starting with this are fresh fish from the day boats: out of scope.",
        source="Dana 00:00:00: fresh is 'a separate thing ... I don't need help with it.' (T07)",
    )
    fresh_storage_value: str = _rule(
        "FRESH",
        doc="Items whose storage column says this are fresh: out of scope.",
        source="items.csv storage column (T07)",
    )
    discontinued_status_values: tuple[str, ...] = _rule(
        ("disc", "discontinued"),
        doc="Item status values (any capitalisation) that mean discontinued. A BLANK status "
        "does NOT mean discontinued.",
        source="T04: LOB-MEAT and PAN-PORT4 have blank status and are actively selling.",
    )
    active_status_values: tuple[str, ...] = _rule(
        ("active", "a"),
        doc="Item status values (any capitalisation) that mean active.",
        source="T04: items.csv uses 'Active', 'A' and 'active'.",
    )
    credit_order_prefix: str = _rule(
        "CM-",
        doc="Sales order numbers starting with this are credits (returns), not demand.",
        source="Marco 00:06:50: returns are entered by accounting as a credit. (T18)",
    )
    internal_customer_type: str = _rule(
        "INTERNAL",
        doc="Sales to customers of this type are building-to-building transfers, not demand.",
        source="Marco 00:06:50: transfers are entered as a sale to 'TRANSFER - PVD'. Matched by "
        "customer type, not name. (T16, ADR-014)",
    )
    adjustment_lot_prefix: str = _rule(
        "ADJ-",
        doc="On-hand lines with this lot prefix are stock adjustments, netted into sellable stock.",
        source="T13: ADJ-2211, ADJ-7360, ADJ-1069 (assumption A07).",
    )

    # ---- Item lifecycle (§6.4) ---------------------------------------------------------
    dormant_no_sales_days: int = _rule(
        60,
        unit="days",
        doc="An item with no real sales in this many days and no open PO is treated "
        "as stopped selling: never suggested for reorder.",
        source="T06. Dana 00:04:40: 'Some items we just stopped buying.' Confirmed by Dana for "
        "TIL-FIL, SHR-6170 and PAN-1012: 'we've stopped carrying all three' (A05).",
    )

    # ---- Demand forecast (§6.7) --------------------------------------------------------
    base_window_days: int = _rule(
        56,
        unit="days",
        doc="How far back we look to measure the current selling rate (last 8 weeks).",
        source="BUILD_PROMPT §6.7. Long enough to smooth weekly noise, short enough to "
        "reflect the current level.",
    )
    seasonal_window_days: int = _rule(
        365,
        unit="days",
        doc="History used to learn each category's month-by-month pattern.",
        source="BUILD_PROMPT §6.7. The exports hold one year of sales.",
    )
    seasonal_index_min: float = _rule(
        0.4,
        unit="x",
        doc="Lowest allowed seasonal multiplier (a month can't be forecast below 0.4x a normal month).",
        source="BUILD_PROMPT §6.7 / ADR-016. Clamp guards against noisy small categories.",
    )
    seasonal_index_max: float = _rule(
        2.5,
        unit="x",
        doc="Highest allowed seasonal multiplier.",
        source="BUILD_PROMPT §6.7 / ADR-016.",
    )

    open_orders_in_selling_rate: bool = _rule(
        False,
        doc="Whether open (not yet shipped) customer orders ALSO count toward the recent selling rate. "
        "They are always deducted from stock on their ship date. False (the setting) counts each "
        "order once. True would count holiday pre-bookings twice (once in the rate that drives the "
        "forecast, once when they ship), and would put the holiday bump in November instead of December.",
        source="Decided by Ishan 2026-11-26 (A23): count once. BUILD_PROMPT §6.2 counted them in the "
        "rate too. "
        "Data check: all 11,881 past orders shipped within 3 days of ordering, but this week's open orders "
        "are mostly holiday pre-bookings 1–4+ weeks ahead. Holiday protection is unaffected: SHR-1620 still "
        "plans 542 cs for December (last December's pace was ~487 cs) and is still flagged too late.",
    )

    # ---- Run-out projection and status (§6.8) -------------------------------------------
    projection_horizon_days: int = _rule(
        182,
        unit="days",
        doc="How far ahead the run-out projection looks. Beyond this we say 'more than 6 months'.",
        source="BUILD_PROMPT §6.8. 26 weeks covers the longest lead time (12 weeks) twice.",
    )
    cover_forecast_days: int = _rule(
        91,
        unit="days",
        doc="Weeks of cover = stock ÷ average weekly forecast over this many days ahead.",
        source="BUILD_PROMPT §6.8. 13 weeks of forward demand.",
    )
    order_this_week_days: int = _rule(
        7,
        unit="days",
        doc="If the latest safe order date is within this many days, the item is 'Order this week'.",
        source="BUILD_PROMPT §6.8. Dana orders every Monday (00:01:10).",
    )
    order_soon_days: int = _rule(
        21,
        unit="days",
        doc="If the latest safe order date is within this many days, the item is 'Order soon'.",
        source="BUILD_PROMPT §6.8. A three-week heads-up.",
    )
    late_po_dependency_days: int = _rule(
        14,
        unit="days",
        doc="If a late PO is due within this many days of an item's run-out date, the "
        "item is marked as depending on that PO.",
        source="BUILD_PROMPT §6.8 (depends_on_late_po).",
    )

    # ---- Incoming supply (§6.6) --------------------------------------------------------
    late_po_assumed_days: int | None = _rule(
        None,
        unit="days",
        doc="A late PO is one that should already be here (its re-derived arrival date is ON OR "
        "BEFORE today) but hasn't been received. None = it is NOT counted as coming until Dana "
        "types in a real date; it stays flagged as late, and any item that only a late PO would "
        "cover is called out. A number = assume late POs arrive that many days after today.",
        source="Dana's email (Q3): 'Flag them as late, but please don't assume they'll "
        "arrive within a week. If an item is only covered by a late PO, I want to see that.' "
        "Replaces the email default of 7 days (A03). 'On or before' decided by Ishan 2026-11-25 (A18).",
    )

    # ---- Fallbacks when Dana hasn't told us (§6.5) -------------------------------------
    default_lead_time_days: int = _rule(
        28,
        unit="days",
        doc="Lead time used only if a vendor has no lead time from Dana or BlueTide. "
        "Logged as a warning when used.",
        source="BUILD_PROMPT §6.5 fallback. Should never be needed with the seeded vendors.",
    )
    default_safety_days: int = _rule(
        7,
        unit="days",
        doc="Cushion used if a vendor has none set.",
        source="BUILD_PROMPT §6.5 fallback. Matches the non-import cushion (A02).",
    )
    default_order_cycle_days: int = _rule(
        7,
        unit="days",
        doc="Days between orders, used if a vendor has none set.",
        source="Dana 00:01:10: 'Every Monday.' (A13)",
    )

    # ---- Weekly uploads (ADR-032) ----------------------------------------------------------
    raw_rows_keep_loads: int = _rule(
        8,
        unit="loads",
        doc="How many loads keep their raw rows and data notes (and their uploaded file bytes). Older "
        "loads keep only their summary. Each load stores about 16,500 raw rows (~9 MB), so keeping all "
        "of them would fill the free database within a year of weekly uploads.",
        source="Ishan 2026-11-26 (step 3, default 8 confirmed with the plan). Measured: 47 MB of raw "
        "rows for 5 loads.",
    )
    history_keep_days: int = _rule(
        365,
        unit="days",
        doc="How far back past days can be viewed: each load keeps a compressed copy of its files (about "
        "0.36 MB) for this long, so a past day is rebuilt from the load that was current on it, even after "
        "newer uploads. The same copies let Dana undo a load.",
        source="Ishan 2026-11-29: 'use your recommendation of a year' (ADR-035). Measured: 0.36 MB a load, "
        "about 19 MB a year of weekly uploads.",
    )

    # ---- Validation bounds for Dana's edits (§8.5) --------------------------------------
    setting_days_min: int = _rule(
        1,
        unit="days",
        doc="Smallest lead time / cushion / order cycle Dana can type in.",
        source="BUILD_PROMPT §8.5 (validated 1–365 days).",
    )
    setting_days_max: int = _rule(
        365,
        unit="days",
        doc="Largest lead time / cushion / order cycle Dana can type in.",
        source="BUILD_PROMPT §8.5 (validated 1–365 days).",
    )

    # ---- Helpers -----------------------------------------------------------------------
    @property
    def day_zero(self) -> date:
        """The projection's first day: the data date, or today when there's no gap (ADR-034)."""
        return self.data_date or self.as_of_date

    @property
    def days_since_data(self) -> int:
        """How many days today is past the data date (0 = the count is from last night)."""
        return max(0, (self.as_of_date - self.day_zero).days)

    def describe(self) -> list[dict[str, Any]]:
        """Every rule with its current value, unit, explanation and source.

        Feeds `GET /api/v1/settings` (Phase 4). Example item:
        {"name": "six_month_line_months", "value": 6, "unit": "months", "doc": "...", "source": "..."}
        """
        out: list[dict[str, Any]] = []
        for f in fields(self):
            value = getattr(self, f.name)
            out.append(
                {
                    "name": f.name,
                    "value": value.isoformat() if isinstance(value, date) else value,
                    "unit": f.metadata.get("unit", ""),
                    "doc": f.metadata.get("doc", ""),
                    "source": f.metadata.get("source", ""),
                }
            )
        return out

    def fingerprint(self) -> str:
        """Short, stable hash of all values, logged with every computation (§10).

        If two log lines show different fingerprints, the rules changed between them.
        """
        payload = json.dumps(asdict(self), default=str, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:12]


@lru_cache
def get_business_rules() -> BusinessRules:
    """The rules with no clock and no data: the AS_OF_DATE override if set, else the fallback date.

    Requests use rules_for (the day shown), loads use rules_for_load. Cached: it holds no "today" that
    could go stale overnight (server_today reads the clock on every call).
    """
    override = get_settings().as_of_date
    return replace(BusinessRules(), as_of_date=override) if override else BusinessRules()


def server_today() -> date:
    """The calendar date for this server: the AS_OF_DATE override (tests, a fixed demo), else Boston's date.

    Used for "See today", the upper limit of "view as of", upload validation and how old the count is.
    It is NOT the day the app opens on (default_day, ADR-037).
    """
    override = get_settings().as_of_date
    return override or clock.business_today(get_business_rules().business_timezone)


def default_day(latest_data_date: date | None) -> date:
    """The day the app shows when a request names none (ADR-037): the latest load's data date.

    AS_OF_DATE, when set, pins it (tests, a fixed demo), as it pins the calendar. Before any load there's no
    data date, so it falls back to the calendar date. The caller looks up the load (config/ never reads the
    database). Example: latest count 2026-11-15 -> 2026-11-16, whatever Boston's date is.
    """
    override = get_settings().as_of_date
    return override or latest_data_date or server_today()


def data_date_of(snapshot_date: date | None) -> date | None:
    """The day after a stock count: the count is taken overnight, so Monday plans from Sunday's count."""
    return snapshot_date + timedelta(days=1) if snapshot_date else None


def rules_for_load(snapshot_date: date) -> BusinessRules:
    """The rules a LOAD runs with: "today" is the files' own data date (the day after their count).

    The loader's rules describe what the files say (an expired lot, a stale PO date, an item with no sales
    in 60 days) as of the count, not as of whenever the upload happens. Example: count 2026-11-15 -> 11-16.
    """
    day = data_date_of(snapshot_date)
    assert day is not None
    return replace(get_business_rules(), as_of_date=day, data_date=day)


@lru_cache(maxsize=64)
def rules_for(snapshot_date: date | None, today: date) -> BusinessRules:
    """The rules for a request (ADR-034): `today` is the day shown, `data_date` the day after the count.

    The day shown is the latest data date by default (ADR-037), Boston's date for "See today", or a viewed
    day.

    If the latest count is somehow newer than today (a clock override older than the data), today moves up
    to the data date: the data proves that day has come. Cached per (count, today).
    Example: count 2026-11-15, today 2026-11-27 -> data_date 11-16, as_of_date 11-27 (an 11-day estimate).
    """
    data = data_date_of(snapshot_date) or today
    return replace(get_business_rules(), as_of_date=max(today, data), data_date=data)
