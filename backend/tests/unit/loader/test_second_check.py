"""The second check (loader/check.py, ADR-036): the real data passes, and each check catches its own kind of
problem when it gets past the cleaning rules (here put straight into the clean data, as a rule bug would)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from app.config.business_rules import BusinessRules
from app.loader.check import blocking_failures, second_check
from app.loader.pipeline import build_dataset
from app.loader.read_raw import read_all_raw
from app.loader.reference import load_reference
from app.loader.types import CleanDataset, LoadResult
from app.loader.write import write_load


@pytest.fixture(scope="module")
def loaded() -> tuple[LoadResult, dict]:
    raw = read_all_raw()
    return build_dataset(raw, load_reference(), BusinessRules()), raw


def _run(result: LoadResult, raw: dict, dataset: CleanDataset) -> dict[str, object]:
    return {c.key: c for c in second_check(dataset, result.issues, raw)}


def test_the_real_data_passes_every_check(loaded: tuple[LoadResult, dict]) -> None:
    result, _ = loaded
    assert [(c.key, c.passed) for c in result.checks] == [
        ("unique", True),
        ("references", True),
        ("one_night", True),
        ("sane_values", True),
        ("accounted", True),
        ("recount", True),
    ]
    assert blocking_failures(result.checks) == []


def test_a_lot_counted_twice_is_caught_twice(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    checks = _run(result, raw, replace(d, lots=(*d.lots, d.lots[0])))
    assert not checks["unique"].passed and not checks["recount"].passed
    assert "appears 2 times" in checks["unique"].examples[0]


def test_a_lot_for_an_unknown_item_is_caught(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    checks = _run(result, raw, replace(d, lots=(replace(d.lots[0], item_code="NOPE-1"), *d.lots[1:])))
    assert not checks["references"].passed and "isn't in the item list" in checks["references"].examples[0]


def test_stock_from_another_night_is_caught(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    older = replace(d.lots[0], snapshot_date=d.snapshot_date - timedelta(days=1))
    assert not _run(result, raw, replace(d, lots=(older, *d.lots[1:])))["one_night"].passed


def test_an_odd_value_warns_but_doesnt_block(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    lot = next(x for x in d.lots if not x.is_adjustment and x.qty_source > 0)
    bad = replace(lot, qty_source=-lot.qty_source)
    checks = _run(result, raw, replace(d, lots=tuple(bad if x is lot else x for x in d.lots)))
    assert not checks["sane_values"].passed and not checks["sane_values"].blocks


def test_a_row_dropped_without_a_note_is_caught(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    noted = {i.source for i in result.issues}
    # A line with no note: only its clean row accounts for it.
    quiet = next(x for x in d.sales if x.source not in noted)
    checks = _run(result, raw, replace(d, sales=tuple(x for x in d.sales if x is not quiet)))
    assert not checks["accounted"].passed
    assert "neither in the clean data nor in the notes" in checks["accounted"].examples[0]


def test_a_wrong_quantity_is_caught_by_the_recount(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    off = replace(d.lots[0], qty_source=d.lots[0].qty_source + 1)
    checks = _run(result, raw, replace(d, lots=(off, *d.lots[1:])))
    assert not checks["recount"].passed and checks["unique"].passed


def test_nothing_is_written_when_a_blocking_check_fails(loaded: tuple[LoadResult, dict]) -> None:
    result, raw = loaded
    d = result.dataset
    bad = replace(result, checks=second_check(replace(d, lots=(*d.lots, d.lots[0])), result.issues, raw))
    with pytest.raises(RuntimeError, match="the second check failed"):
        write_load(None, 0, bad, ())  # type: ignore[arg-type]  # refuses before touching the database
