"""The second check (ADR-036). Ishan (2026-11-29): "a checker ... for the data after it has been cleaned
to serve as a second check to make sure that the system is working correctly".

Runs after the cleaning rules on every load, upload check, undo and laptop load. It doesn't reuse the rules:
it looks at the finished clean data (and, for the recount, the raw stock file) with its own simpler logic,
so a bug in a rule shows up here instead of on Monday's screen.

  1. unique        no item, supplier, customer, lot (in the night), sales line, PO line or price twice
  2. references    every lot, sale and PO line points to an item, building, customer and supplier that exist
  3. one_night     the stock is from one night only: the newest in the file
  4. sane_values   quantities, prices and dates look sensible                         (warns, never blocks)
  5. accounted     every row of every file is in the clean data or has a note: nothing silently dropped
  6. recount       stock per item and unit, recounted straight from the raw stock file, matches the clean lots

A failed check 1, 2, 3, 5 or 6 blocks the load (Ishan's "go", 2026-11-29); check 4 only warns.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.loader.types import CleanDataset, Issue, RawFile, SourceRef

EXAMPLES = 5


@dataclass(frozen=True)
class Check:
    key: str
    title: str  # what it checks, in plain words
    blocks: bool  # a failure stops the load
    problems: int
    examples: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return self.problems == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "blocks": self.blocks,
            "passed": self.passed,
            "problems": self.problems,
            "examples": list(self.examples),
        }


def _check(key: str, title: str, blocks: bool, problems: list[str]) -> Check:
    return Check(key, title, blocks, len(problems), tuple(problems[:EXAMPLES]))


def _repeats(what: str, keys: Iterable[Hashable]) -> list[str]:
    counts = Counter(keys)
    return [f"{what} {k} appears {n} times" for k, n in counts.items() if n > 1]


def check_unique(d: CleanDataset) -> Check:
    problems = [
        *_repeats("Item", (i.item_code for i in d.items)),
        *_repeats("Supplier", (v.vendor_code for v in d.vendors)),
        *_repeats("Customer", (c.customer_code for c in d.customers)),
        *_repeats("Lot", ((x.item_code, x.location_code, x.lot_no) for x in d.lots)),
        *_repeats("Sales line", ((s.order_no.upper(), s.line_no) for s in d.sales)),
        *_repeats("PO line", ((p.po_no.upper(), p.line_no) for p in d.po_lines)),
        *_repeats("Price", ((p.item_code, p.tier, p.effective_from) for p in d.prices)),
    ]
    return _check("unique", "Nothing appears twice", True, problems)


def check_references(d: CleanDataset) -> Check:
    items = {i.item_code for i in d.items}
    places = {x.code for x in d.locations}
    customers = {c.customer_code for c in d.customers}
    vendors = {v.vendor_code for v in d.vendors}
    problems = []
    for x in d.lots:
        if x.item_code not in items:
            problems.append(f"Lot {x.lot_no} is for item {x.item_code}, which isn't in the item list")
        if x.location_code not in places:
            problems.append(f"Lot {x.lot_no} is at {x.location_code}, which isn't a known building")
    for s in d.sales:
        if s.item_code not in items:
            problems.append(f"Sales {s.order_no} line {s.line_no} is for unknown item {s.item_code}")
        if s.customer_code not in customers:
            problems.append(f"Sales {s.order_no} line {s.line_no} is for unknown customer {s.customer_code}")
    for p in d.po_lines:
        if p.item_code not in items:
            problems.append(f"{p.po_no} line {p.line_no} is for unknown item {p.item_code}")
        if p.vendor_code not in vendors:
            problems.append(f"{p.po_no} line {p.line_no} is from unknown supplier {p.vendor_code}")
    return _check("references", "Everything points to something that exists", True, problems)


def _night(text: str) -> date | None:
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def check_one_night(d: CleanDataset, stock_file: RawFile) -> Check:
    nights = [n for n in (_night(r.get("snapshot_date")) for r in stock_file.records) if n]
    newest = max(nights) if nights else None
    problems = []
    if newest is not None and d.snapshot_date != newest:
        problems.append(
            f"The clean stock is from {d.snapshot_date}, but the newest night in the file is {newest}"
        )
    for x in d.lots:
        if x.snapshot_date != d.snapshot_date:
            problems.append(
                f"Lot {x.lot_no} of {x.item_code} is from {x.snapshot_date}, not {d.snapshot_date}"
            )
    return _check("one_night", "Stock is from one night only", True, problems)


def check_sane_values(d: CleanDataset) -> Check:
    problems = []
    for x in d.lots:
        if x.qty_source < 0 and not x.is_adjustment:
            problems.append(f"Lot {x.lot_no} of {x.item_code} has a negative quantity ({x.qty_source})")
        if x.expiry_date and x.pack_date and x.expiry_date < x.pack_date:
            problems.append(f"Lot {x.lot_no} of {x.item_code} expires before it was packed")
    for p in d.po_lines:
        if p.qty_received > p.qty_ordered:
            problems.append(f"{p.po_no} line {p.line_no}: received {p.qty_received}, more than ordered")
        if p.qty_remaining_sell_uom is not None and p.qty_remaining_sell_uom < 0:
            problems.append(f"{p.po_no} line {p.line_no}: a negative quantity still to come")
    for s in d.sales:
        if s.demand_class == "real_demand" and s.qty <= 0:
            problems.append(f"Sales {s.order_no} line {s.line_no} counts as demand with quantity {s.qty}")
        if s.ship_date and s.ship_date < s.order_date:
            problems.append(f"Sales {s.order_no} line {s.line_no} ships before it was ordered")
    for price in d.prices:
        if price.price < 0:
            problems.append(f"Price {price.tier} for {price.item_code} is negative")
    return _check("sane_values", "Numbers and dates look sensible", False, problems)


def _where(source: SourceRef) -> tuple[str, int, int | None]:
    return (source.file, source.line, source.origin)


def check_accounted(d: CleanDataset, issues: tuple[Issue, ...], raw: dict[str, RawFile]) -> Check:
    used = {
        _where(row.source)
        for rows in (d.vendors, d.items, d.customers, d.lots, d.sales, d.po_lines, d.prices)
        for row in rows
    }
    noted = {_where(i.source) for i in issues if i.source is not None}
    problems = []
    for f in raw.values():
        missing = [
            r.source for r in f.records if _where(r.source) not in used and _where(r.source) not in noted
        ]
        for src in missing:
            problems.append(f"{f.file_name} line {src.line} is neither in the clean data nor in the notes")
    return _check("accounted", "Every row is used or has a note", True, problems)


def _qty(text: str) -> Decimal | None:
    try:
        return Decimal(text.strip().replace(",", ""))
    except (InvalidOperation, AttributeError):
        return None


def check_recount(d: CleanDataset, stock_file: RawFile) -> Check:
    """Stock per item and unit from the raw file, counted the simple way: the newest night only, items and
    buildings that exist, readable quantities, and a lot listed twice counted once (its smaller quantity)."""
    aliases = {a.alias_code.strip().upper(): a.item_code for a in d.aliases}
    items = {i.item_code for i in d.items}
    places = {x.code for x in d.locations}
    nights = [n for n in (_night(r.get("snapshot_date")) for r in stock_file.records) if n]
    newest = max(nights) if nights else None
    lots: dict[tuple[str, str, str, str], Decimal] = {}
    for r in stock_file.records:
        if _night(r.get("snapshot_date")) != newest:
            continue
        code = r.get("item_code").strip().upper()
        code = aliases.get(code, code)
        qty = _qty(r.get("qty"))
        place = r.get("location").strip()
        if code not in items or place not in places or qty is None:
            continue
        key = (code, place, r.get("lot_no").strip(), r.get("uom").strip().upper())
        lots[key] = min(qty, lots[key]) if key in lots else qty
    raw_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for (code, _place, _lot, uom), qty in lots.items():
        raw_totals[(code, uom)] += qty
    clean_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for x in d.lots:
        clean_totals[(x.item_code, x.uom_source.upper())] += x.qty_source
    problems = [
        f"{code}: {raw_totals.get((code, uom), Decimal(0))} {uom} in the raw file, "
        f"{clean_totals.get((code, uom), Decimal(0))} in the clean data"
        for code, uom in sorted(set(raw_totals) | set(clean_totals))
        if raw_totals.get((code, uom), Decimal(0)) != clean_totals.get((code, uom), Decimal(0))
    ]
    return _check("recount", "Stock per item matches a recount of the raw file", True, problems)


def second_check(d: CleanDataset, issues: tuple[Issue, ...], raw: dict[str, RawFile]) -> tuple[Check, ...]:
    stock = raw["inventory_on_hand"]
    return (
        check_unique(d),
        check_references(d),
        check_one_night(d, stock),
        check_sane_values(d),
        check_accounted(d, issues, raw),
        check_recount(d, stock),
    )


def blocking_failures(checks: Iterable[Check]) -> list[Check]:
    return [c for c in checks if c.blocks and not c.passed]
