from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.usage.types import UsageWindowRow
from app.db.models import Account, UsageHistory
from app.modules.usage.mappers import select_current_usage, usage_history_to_window_row

pytestmark = pytest.mark.unit


def _entry(
    *,
    account_id: str = "acc1",
    used_percent: float = 42.5,
    reset_at: int | None = 1_700_000_000,
    window_minutes: int | None = 60,
    recorded_at: datetime | None = None,
) -> UsageHistory:
    entry = UsageHistory()
    entry.account_id = account_id
    entry.used_percent = used_percent
    entry.reset_at = reset_at
    entry.window_minutes = window_minutes
    entry.recorded_at = recorded_at or datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
    return entry


def test_maps_all_window_fields() -> None:
    entry = _entry()
    row = usage_history_to_window_row(entry)
    assert isinstance(row, UsageWindowRow)
    assert row.account_id == "acc1"
    assert row.used_percent == pytest.approx(42.5)
    assert row.reset_at == 1_700_000_000
    assert row.window_minutes == 60
    assert row.recorded_at == datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)


def test_passes_through_nullable_fields() -> None:
    entry = _entry(reset_at=None, window_minutes=None)
    row = usage_history_to_window_row(entry)
    assert row.reset_at is None
    assert row.window_minutes is None
    # Required fields stay populated.
    assert row.account_id == "acc1"
    assert row.used_percent == pytest.approx(42.5)


def test_returns_distinct_rows_per_entry() -> None:
    a = _entry(account_id="acc-a", used_percent=10.0)
    b = _entry(account_id="acc-b", used_percent=20.0)
    rows = [usage_history_to_window_row(e) for e in (a, b)]
    assert [r.account_id for r in rows] == ["acc-a", "acc-b"]
    assert [r.used_percent for r in rows] == [pytest.approx(10.0), pytest.approx(20.0)]


@pytest.mark.parametrize(
    ("primary_seconds", "secondary_seconds", "keep_primary"),
    [(5, 6, True), (6, 5, True), (1, 6, True), (0, 6, False), (-1, 6, False)],
)
def test_select_current_usage_after_monthly_is_superseded(
    primary_seconds: int, secondary_seconds: int, keep_primary: bool
) -> None:
    monthly = _entry(window_minutes=43_800)
    account = Account(id=monthly.account_id, plan_type="promax")
    primary = _entry(
        window_minutes=300, used_percent=10, recorded_at=monthly.recorded_at + timedelta(seconds=primary_seconds)
    )
    secondary = _entry(
        window_minutes=10_080, used_percent=20, recorded_at=monthly.recorded_at + timedelta(seconds=secondary_seconds)
    )

    current = select_current_usage([account], {account.id: primary}, {account.id: secondary}, {account.id: monthly})

    assert current.primary == ({account.id: primary} if keep_primary else {})
    assert current.secondary == {account.id: secondary}
    assert current.monthly == {}
    assert current.history_since == {account.id: monthly.recorded_at + timedelta(seconds=5, microseconds=1)}
