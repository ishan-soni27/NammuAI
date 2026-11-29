"""Rows that appear twice in a future export (T32, T24; ADR-036), on copies of the real files changed in memory.

Ishan (2026-11-29): "if you notice duplicate item rows in future imports, it should clean the data correctly."
Today's files only repeat item rows (T03) and PO rows (T24); these tests repeat everything else. An exact copy is
left out with a note; the same identifier with different values keeps the conservative row and is flagged:
lots the smaller quantity, sales lines the larger, PO lines the one with less still to come, the rest the first.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest

from app.config.business_rules import BusinessRules
from app.config.settings import REPO_ROOT
from app.loader.pipeline import build_dataset
from app.loader.read_raw import RAW_FILES, read_all_raw, read_raw_bytes
from app.loader.reference import load_reference
from app.loader.types import LoadResult

RAW = REPO_ROOT / "data" / "raw"
SHR_NB = b"2026-11-15,SHR-1620,WHITE SHRIMP 16/20 EZ PEEL 10X2LB,NB"


def _load(slot: str, change: Callable[[bytes], bytes]) -> LoadResult:
    raw = read_all_raw()
    raw[slot] = read_raw_bytes(change((RAW / RAW_FILES[slot]).read_bytes()), RAW_FILES[slot], slot)
    return build_dataset(raw, load_reference(), BusinessRules())


def _repeat(match: bytes, old: bytes | None = None, new: bytes | None = None) -> Callable[[bytes], bytes]:
    """Add a copy of the first row containing `match` at the end (optionally with one value changed)."""

    def change(content: bytes) -> bytes:
        lines = content.split(b"\r\n")
        row = next(line for line in lines[1:] if match in line)
        extra = row.replace(old, new, 1) if old is not None and new is not None else row
        return b"\r\n".join([*lines[:-1], extra, lines[-1]])

    return change


@pytest.fixture(scope="module")
def baseline() -> LoadResult:
    return build_dataset(read_all_raw(), load_reference(), BusinessRules())


def _new_notes(result: LoadResult, baseline: LoadResult, rule: str) -> list:
    before = {(i.rule_code, i.message) for i in baseline.issues}
    return [i for i in result.issues if i.rule_code == rule and (i.rule_code, i.message) not in before]


def _nb_lot(result: LoadResult) -> Decimal:
    return next(
        lot.qty_source
        for lot in result.dataset.lots
        if lot.item_code == "SHR-1620" and lot.location_code == "NB"
    )


def test_a_copied_stock_row_is_counted_once(baseline: LoadResult) -> None:
    r = _load("inventory_on_hand", _repeat(SHR_NB))
    assert len(r.dataset.lots) == len(baseline.dataset.lots) and _nb_lot(r) == 260
    [note] = _new_notes(r, baseline, "repeated_lot")
    assert (note.trap_id, note.action) == ("T32", "excluded")


def test_the_same_lot_with_two_quantities_keeps_the_smaller_and_flags_it(baseline: LoadResult) -> None:
    r = _load("inventory_on_hand", _repeat(SHR_NB, b",260,", b",200,"))
    assert len(r.dataset.lots) == len(baseline.dataset.lots) and _nb_lot(r) == 200
    [note] = _new_notes(r, baseline, "repeated_lot_differs")
    assert note.action == "flagged" and "smaller quantity" in note.message


def test_a_copied_sales_line_is_demand_once(baseline: LoadResult) -> None:
    r = _load("sales_lines", _repeat(b"SO-251062,1,"))
    assert len(r.dataset.sales) == len(baseline.dataset.sales)
    assert len(_new_notes(r, baseline, "repeated_sales_line")) == 1


def test_the_same_sales_line_with_two_quantities_keeps_the_larger(baseline: LoadResult) -> None:
    r = _load("sales_lines", _repeat(b"SO-251062,1,", b",120,CS", b",90,CS"))
    line = next(s for s in r.dataset.sales if s.order_no == "SO-251062" and s.line_no == 1)
    assert line.qty == 120 and len(r.dataset.sales) == len(baseline.dataset.sales)
    [note] = _new_notes(r, baseline, "repeated_sales_line_differs")
    assert note.action == "flagged" and "larger quantity" in note.message


def test_the_same_po_line_with_two_quantities_keeps_less_still_to_come(baseline: LoadResult) -> None:
    r = _load("purchase_orders", _repeat(b"PO-260443,1,", b",600,", b",650,"))
    line = next(p for p in r.dataset.po_lines if p.po_no == "PO-260443" and p.line_no == 1)
    assert line.qty_ordered == 600 and len(r.dataset.po_lines) == len(baseline.dataset.po_lines)
    [note] = _new_notes(r, baseline, "duplicate_po_row_differs")
    assert note.trap_id == "T24" and note.action == "flagged"


@pytest.mark.parametrize(
    ("slot", "match", "rule"),
    [("customers", b"G01,", "repeated_customer"), ("vendors", b"BXE,", "repeated_supplier")],
)
def test_a_copied_customer_or_supplier_is_kept_once(
    baseline: LoadResult, slot: str, match: bytes, rule: str
) -> None:
    r = _load(slot, _repeat(match))
    assert len(r.dataset.customers) == len(baseline.dataset.customers)
    assert len(r.dataset.vendors) == len(baseline.dataset.vendors)
    assert len(_new_notes(r, baseline, rule)) == 1
