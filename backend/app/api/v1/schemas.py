"""Response and request models for /api/v1 (Pydantic v2).

Purpose
    The API's public shapes in one file, so the frontend's TypeScript types
    (`frontend/src/api/types.ts`) have one place to mirror. These models also generate the
    OpenAPI docs at /api/v1/docs.

Naming
    Fields that reach the UI use Dana's words where it matters (`order_at_least`,
    `on_hold`, `promised_to_customers`, `stuck_tags`, BUILD_PROMPT §12). Quantities are in the
    item's selling unit (`sell_uom`: CS or LB) unless the name says otherwise.

How to change this ("show a new number on the dashboard", §17)
    Engine output (`planning/types.py`) → add the field here → fill it in
    `services/presenters.py` → add it to `frontend/src/api/types.ts` → render it.
"""

from __future__ import annotations

import datetime as dt
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Status = Literal[
    "OUT_OF_STOCK",
    "TOO_LATE",
    "OVERDUE",
    "ORDER_THIS_WEEK",
    "ORDER_SOON",
    "OK",
    "NO_RECENT_SALES",
    "NOT_PLANNED",
]


class HealthResponse(BaseModel):
    """GET /api/v1/health."""

    status: Literal["ok", "degraded"] = Field(
        description="'ok' when the database is reachable and migrated, otherwise 'degraded'."
    )
    db: Literal["ok", "down", "not_configured"]
    schema_ready: bool = Field(description="False until database migrations have been run.")
    as_of: date = Field(
        description="The day the app opens on: the day after the latest stock count (ADR-037). AS_OF_DATE "
        "pins it for tests and demos; before any load, Boston's calendar date."
    )
    calendar_today: date = Field(
        description="Boston's calendar date (AS_OF_DATE pins it too): 'See today' and the last day "
        "'view as of' can show."
    )
    snapshot_date: date | None = Field(
        default=None, description="The date of BlueTide's stock count in the latest load (null before one)."
    )
    data_date: date | None = Field(
        default=None, description="The day after that count: the projection's day 0 (a past day is earlier)."
    )
    days_since_count: int | None = Field(
        default=None, description="How old the stock count is on the day the app opens on (as_of), in days."
    )
    calendar_days_since_count: int | None = Field(
        default=None, description="How old the stock count is on Boston's calendar date, in days."
    )
    stale_after_days: int | None = Field(
        default=None, description="The today view asks for this week's upload after this (calendar days)."
    )
    very_stale_after_days: int | None = Field(
        default=None, description="The today view turns red after this (calendar days)."
    )
    history_from: date | None = Field(
        default=None, description="The earliest day 'view as of' can show (a year of loads is kept, ADR-035)."
    )
    count_dates: list[date] = Field(
        default_factory=list, description="BlueTide counts that can be viewed, oldest first (ADR-035)."
    )
    last_load_at: datetime | None = Field(
        description="When BlueTide data was last loaded successfully (UTC). Null before the first load."
    )
    version: str = Field(description="Short git commit of the running API, or 'local'.")


# ---- Shared pieces ---------------------------------------------------------------------------


class HandledNoteOut(BaseModel):
    id: int
    item_code: str
    qty: float | None
    eta: date | None
    note: str | None
    created_at: datetime
    created_by: str
    counts_as_incoming: bool = Field(
        description="True when it has both a quantity and a date that hasn't passed (§6.10, A25)."
    )
    date_passed: bool = Field(
        default=False,
        description="Its arrival date is before today: not counted; the item is back in its status group.",
    )
    bluetide_now_shows: list[str] = Field(
        default_factory=list,
        description="Open POs BlueTide now shows for this item since the note: 'Clear your note?' (§6.10).",
    )


class RunwayOut(BaseModel):
    """The runway bar (§9.1): how long stock lasts vs when a new order would land."""

    stock_lasts_days: int | None = Field(description="Days until run-out; null = beyond the horizon.")
    lead_time_days: int
    cushion_days: int
    horizon_days: int


class ItemCard(BaseModel):
    """One row of the Monday screen (and of GET /items)."""

    item_code: str
    description: str
    category: str
    sell_uom: str
    vendor_code: str
    vendor_name: str
    country: str | None
    lifecycle_status: str
    status: Status
    run_out_date: date | None
    order_by_date: date | None
    new_order_arrival: date
    back_in_stock_date: date | None
    lead_time_days: int
    cushion_days: int
    order_at_least: float
    short_qty: float = Field(description="TOO_LATE only: demand you'd miss before stock comes back.")
    sellable: float = Field(description="Sellable at BlueTide's latest stock count.")
    sellable_now: float = Field(
        description="Estimated sellable at the start of today (ADR-034): the count less expected sales and "
        "scheduled orders since. Equal to `sellable` when the count is from last night."
    )
    count_date: date | None = Field(default=None, description="The date of that stock count.")
    days_overdue: int | None = Field(default=None, description="OVERDUE only: days since the order-by date.")
    on_hold: float
    promised_to_customers: float = Field(description="Open orders still to ship from today.")
    on_the_way: float = Field(description="Incoming with a date (counted).")
    late_qty: float = Field(description="Late POs with no date (shown, not counted).")
    weeks_of_cover: float | None
    covered_only_by_late_po: bool
    instruction: str | None = Field(
        default=None,
        description="Only for items a late PO alone would cover: what to do, in one sentence (ADR-033).",
    )
    if_late_arrive_status: Status | None
    if_late_arrive_order_at_least: float | None
    handled_note: HandledNoteOut | None
    runway: RunwayOut


class LateLineOut(BaseModel):
    item_code: str
    description: str
    sell_uom: str
    po_no: str | None
    line_no: int | None
    reference: str
    qty: float
    bluetide_date: date | None
    flags: list[str]


class OnHoldOut(BaseModel):
    item_code: str
    description: str
    sell_uom: str
    qty: float


class LateInventoryOut(BaseModel):
    """P0 #2a: stock that might still come but isn't counted (late POs) or can't be sold yet (QA hold)."""

    late_pos: list[LateLineOut]
    on_hold: list[OnHoldOut]


class StuckLotOut(BaseModel):
    lot_no: str
    location_code: str
    location_name: str
    qty: float
    expiry_date: date | None
    value_at_cost: float | None
    tags: list[str]
    primary_tag: str
    at_harbor: bool


class StuckItemOut(BaseModel):
    item_code: str
    description: str
    sell_uom: str
    primary_tag: str
    qty: float
    qty_at_harbor: float
    value_at_cost: float
    lots: list[StuckLotOut]


class TrustStripOut(BaseModel):
    """What BlueTide counts as on hand that we did NOT count, by unit (§9.2)."""

    on_hold: dict[str, float]
    damaged: dict[str, float]
    expired: dict[str, float]
    old_zz_stock: dict[str, float]
    late_po_qty: dict[str, float]


class SummaryOut(BaseModel):
    out_of_stock: int = 0
    too_late: int
    overdue: int = 0
    order_this_week: int
    order_soon: int
    handled: int
    fine: int
    covered_only_by_late_po: int
    inside_six_months_value: float
    inside_six_months_value_at_harbor: float
    stuck_value: float
    sentences: list[str] = Field(description="The one-screen summary in plain English (§9.2).")


class DashboardOut(BaseModel):
    """GET /api/v1/dashboard: everything the Monday screen shows."""

    as_of: date
    data_snapshot_date: date | None
    data_date: date | None = Field(default=None, description="The day after that count (the plan's day 0).")
    days_since_count: int | None = Field(default=None, description="How old the stock count is today.")
    last_load_at: datetime | None
    summary: SummaryOut
    order_items: list[ItemCard] = Field(
        description="OUT_OF_STOCK, TOO_LATE, OVERDUE, ORDER_THIS_WEEK, ORDER_SOON, most urgent first."
    )
    handled_items: list[ItemCard] = Field(description="Items Dana marked as handled (never hidden, §6.10).")
    fine_items: list[ItemCard]
    late_inventory: LateInventoryOut
    stuck_items: list[StuckItemOut]
    trust_strip: TrustStripOut


# ---- Item drill-down --------------------------------------------------------------------------


class VendorTermsOut(BaseModel):
    vendor_code: str
    vendor_name: str
    country: str | None
    lead_time_days: int
    lead_time_source: str
    lead_time_days_bluetide: int | None
    cushion_days: int
    order_cycle_days: int


class LotOut(BaseModel):
    lot_no: str
    location_code: str
    location_name: str
    qty: float | None
    qty_source: float
    uom_source: str
    pack_date: date | None
    expiry_date: date | None
    received_date: date | None
    unit_cost: float | None
    value_at_cost: float | None
    counted: bool
    reason: str = Field(description="Plain English: why it is or isn't counted as sellable.")
    stuck_tags: list[str]


class CommittedOut(BaseModel):
    order_no: str
    customer_name: str
    ship_date: date | None
    qty: float


class IncomingOut(BaseModel):
    source: str
    reference: str
    po_no: str | None
    line_no: int | None
    qty: float
    eta: date | None
    eta_source: str
    bluetide_date: date | None
    is_late: bool
    flags: list[str]


class DemandOut(BaseModel):
    selling_per_week: float
    measured_over_days: int
    season_now: float = Field(description="How seasonal the measured weeks were (1.0 = an average month).")
    normal_per_week: float
    season_by_month: dict[int, float]
    monthly_history: dict[str, float]


class PointOut(BaseModel):
    day: date
    stock: float


class ItemSettingsOut(BaseModel):
    item_code: str
    lifecycle_override: str | None
    safety_days_override: int | None
    cases_per_pallet: int | None = None
    note: str | None
    updated_at: datetime | None
    updated_by: str | None


class BreakdownRowOut(BaseModel):
    """One line of the numbers-only "why" (ADR-033). `link` is the item-page table with the source rows."""

    key: str
    label: str
    qty: float | None
    unit: str | None
    date: dt.date | None  # (dt.date: a field called "date" can't also use the bare name as its type)
    detail: str | None
    link: str | None


class SeasonMarkerOut(BaseModel):
    label: str
    start: date
    end: date


class ItemDetailOut(BaseModel):
    """GET /api/v1/items/{item_code}: the full 'why' (§9.3)."""

    as_of: date
    card: ItemCard
    lifecycle_reason: str
    vendor: VendorTermsOut
    sellable_by_location: dict[str, float]
    damaged: float
    expired: float
    lots: list[LotOut]
    promised: list[CommittedOut]
    incoming: list[IncomingOut]
    late: list[IncomingOut]
    demand: DemandOut
    projection: list[PointOut]
    if_late_arrive_projection: list[PointOut] | None
    breakdown: list[BreakdownRowOut]
    settings: ItemSettingsOut | None
    aliases: list[str]
    handled_notes: list[HandledNoteOut]
    season_markers: list[SeasonMarkerOut] = Field(
        description="Busy seasons to shade on the chart (business_rules)."
    )


# ---- Dana's edits --------------------------------------------------------------------------------


class VendorOut(BaseModel):
    vendor_code: str
    name: str
    country: str | None
    lead_time_days_bluetide: int | None
    lead_time_bluetide_text: str | None
    lead_time_days: int
    cushion_days: int
    order_cycle_days: int
    source: str
    note: str | None
    updated_at: datetime | None
    updated_by: str | None


class VendorPatchIn(BaseModel):
    """Only the fields sent are changed. Days must be within the limits in business_rules.py."""

    lead_time_days: int | None = None
    cushion_days: int | None = None
    order_cycle_days: int | None = None
    note: str | None = Field(default=None, max_length=500)


class PoEtaPatchIn(BaseModel):
    eta: date | None = Field(description="The real arrival date; null clears it (back to the computed date).")
    note: str | None = Field(default=None, max_length=500)


class PoEtaOut(BaseModel):
    po_no: str
    line_no: int
    item_code: str
    eta: date | None
    note: str | None
    updated_at: datetime | None
    updated_by: str | None


class HandledIn(BaseModel):
    qty: float | None = Field(default=None, gt=0)
    eta: date | None = None
    note: str | None = Field(default=None, max_length=500)


class HandledClearIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class ItemSettingsPatchIn(BaseModel):
    """Only the fields sent are changed; send null to clear one."""

    lifecycle_override: Literal["active", "dormant", "discontinued"] | None = None
    safety_days_override: int | None = None
    cases_per_pallet: int | None = None  # for Harbor storage cost (ADR-031)
    note: str | None = Field(default=None, max_length=500)


# ---- Harbor storage (P1 #1; ADR-031) ------------------------------------------------------------


class HarborLotOut(BaseModel):
    lot_no: str
    location_name: str
    cases: float
    expiry_date: date | None


class HarborItemOut(BaseModel):
    """One item's stock at Harbor now, and its cost a month once cases per pallet is known."""

    item_code: str
    description: str
    sell_uom: str
    cases: float
    lots: list[HarborLotOut]
    cases_per_pallet: int | None
    pallets: int | None
    cost_per_month: float | None
    stuck_tag: str | None  # why its Harbor stock is on the stuck list, if it is
    unconverted_lots: int  # sold by the pound with no pounds per case: can't be put on pallets


class HarborTotalsOut(BaseModel):
    items: int
    cases: float
    priced_items: int  # items with cases per pallet (the only ones in pallets and cost)
    pallets: int
    cost_per_month: float


class HarborRowOut(BaseModel):
    """A calculation Dana saved to her table, exactly as worked out."""

    id: int
    kind: Literal["at_harbor", "what_if"]
    as_of_date: date
    item_code: str
    description: str
    cases: float
    lots: int
    cases_per_pallet: int
    pallets: int
    rate_per_pallet_month: float
    cost_per_month: float
    created_at: datetime
    created_by: str


class HarborOut(BaseModel):
    as_of: date
    rate_per_pallet_month: float
    cases_per_pallet_max: int
    location_names: list[str]
    items: list[HarborItemOut]
    totals: HarborTotalsOut
    saved: list[HarborRowOut]


class HarborRowIn(BaseModel):
    item_code: str = Field(min_length=1, max_length=60)
    cases_per_pallet: int
    cases: float | None = Field(default=None, gt=0)  # None = what's at Harbor now; a number = a what-if


class HarborRowsIn(BaseModel):
    rows: list[HarborRowIn] = Field(min_length=1, max_length=500)


# ---- Data notes, activity, settings ----------------------------------------------------------------


class IssueRuleOut(BaseModel):
    rule_code: str
    severity: str
    action: str
    count: int
    example: str


class IssueTrapOut(BaseModel):
    trap_id: str | None
    title: str
    count: int
    rules: list[IssueRuleOut]


class CheckOut(BaseModel):
    """One part of the second check on the cleaned data (loader/check.py, ADR-036)."""

    key: str
    title: str
    blocks: bool = Field(description="A failure stops the load (warnings don't).")
    passed: bool
    problems: int
    examples: list[str]


class DataIssueSummaryOut(BaseModel):
    load_run_id: int | None
    total: int
    by_trap: list[IssueTrapOut]
    checks: list[CheckOut] = Field(default_factory=list, description="The second check on the latest load.")


class DataIssueOut(BaseModel):
    id: int
    source_file: str
    source_line_number: int | None
    trap_id: str | None
    rule_code: str
    severity: str
    action: str
    item_code: str | None
    field: str | None
    original_value: str | None
    new_value: str | None
    message: str
    raw: dict[str, Any] | None = Field(description="The original CSV row, exactly as exported.")


class Page(BaseModel):
    total: int
    limit: int
    offset: int


class DataIssuePage(Page):
    items: list[DataIssueOut]


class AuditOut(BaseModel):
    id: int
    occurred_at: datetime
    actor: str
    action: str
    entity_type: str
    entity_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str | None
    viewed_as_of: str | None = Field(
        default=None, description="Made while viewing this past day, with editing turned on (ADR-035)."
    )


class ImportActivityOut(BaseModel):
    """One import on the Activity page (ADR-036): an upload from the website or a load from the laptop."""

    when: datetime
    who: str
    how: Literal["upload", "laptop"]
    count_date: date | None = Field(description="BlueTide's stock count in the files.")
    files: list[str]
    result: Literal["loaded", "undone", "discarded", "failed", "in_progress"]
    undone_by: str | None = None
    undone_at: datetime | None = None
    load_run_id: int | None = None


class EventOut(BaseModel):
    id: int
    occurred_at: datetime
    level: str
    source: str
    event: str
    request_id: str | None
    details: dict[str, Any] | None


class LoadRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    as_of_date: date
    git_sha: str | None
    files: list[dict[str, Any]]
    summary: dict[str, Any]
    restored_from_run_id: int | None = None  # an undo: this load put back that load's files (ADR-035)
    undone_at: datetime | None = None
    undone_by: str | None = None


class RuleOut(BaseModel):
    name: str
    value: Any
    unit: str
    doc: str
    source: str


class ClientEventIn(BaseModel):
    level: Literal["INFO", "WARNING", "ERROR"] = "ERROR"
    event: str = Field(max_length=200)
    details: dict[str, Any] = Field(default_factory=dict)


# ---- On the way (ADR-032) -------------------------------------------------------------------------


class OnTheWayLineOut(BaseModel):
    """One open BlueTide PO line, as the plan counts it (the On the way page and its download)."""

    po_no: str
    line_no: int
    item_code: str
    description: str
    sell_uom: str
    vendor_name: str
    qty: float = Field(description="Still to come, in the item's selling unit.")
    eta: date | None = Field(description="Our arrival date. None = late: not counted until Dana sets one.")
    eta_source: str = Field(
        description='"Set by <name>", "Real lead time", "BlueTide date" or "Late: date unknown".'
    )
    bluetide_date: date | None
    is_late: bool
    flags: list[str]


# ---- Imports: BlueTide's files from the website (ADR-029) -----------------------------------------


class ImportSlotOut(BaseModel):
    slot: str
    label: str
    expected_name: str


class ImportFileOut(BaseModel):
    slot: str
    file_name: str
    rows: int
    size_bytes: int
    sha256: str


class ImportCreateIn(BaseModel):
    kind: Literal["bluetide"] = "bluetide"  # Dana's own templates were cut (ADR-032)


class ImportLoadIn(BaseModel):
    confirm_code: str = Field(min_length=1, max_length=40)


class ImportOut(BaseModel):
    id: int
    kind: Literal["bluetide"]
    status: Literal["open", "checked", "loaded", "failed", "discarded", "undone"]
    created_at: datetime
    created_by: str
    slots: list[ImportSlotOut]
    files: list[ImportFileOut]
    report: dict[str, Any] | None
    confirm_code: str | None  # only after a check with nothing blocking
    load_run_id: int | None
    error: str | None
    max_file_bytes: int = Field(default=0, description="The largest file one upload can take (per file).")


class LoadBriefOut(BaseModel):
    """One load, as the undo dialog describes it."""

    load_run_id: int
    snapshot_date: date | None
    loaded_at: datetime | None
    loaded_by: str = Field(description='Who loaded it: a name, "the laptop loader", or "undo".')


class UndoPreviewOut(BaseModel):
    """What "Undo the last load" would do (ADR-035), or why it can't."""

    possible: bool
    reason: str | None = None
    undo: LoadBriefOut | None = Field(default=None, description="The load that would be undone.")
    restore: LoadBriefOut | None = Field(default=None, description="The load whose files come back.")


class UndoIn(BaseModel):
    load_run_id: int = Field(
        description="The load to undo: must still be the latest (a stale page is refused)."
    )


class UndoOut(BaseModel):
    undone_load_run_id: int
    restored_from_run_id: int
    new_load_run_id: int
    snapshot_date: date
