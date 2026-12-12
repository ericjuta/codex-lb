"""Adapters between usage ORM rows and the `UsageWindowRow` value type.

The mapping itself is trivial, but it is shared by proxy, usage,
dashboard, and account-summary code. Pulling it into a single helper keeps
future ``UsageWindowRow`` changes from drifting across call sites.

Lives in ``app/modules/usage/`` rather than ``app/core/usage/types.py``
so that ``app/core/`` does not need to depend on ``app/db/models``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core import usage as usage_core
from app.core.usage.types import UsageWindowRow
from app.db.models import Account, AdditionalUsageHistory, UsageHistory


def usage_history_to_window_row(entry: UsageHistory | AdditionalUsageHistory) -> UsageWindowRow:
    """Build a ``UsageWindowRow`` from a usage ORM row.

    All fields map by name. Callers that need a ``UsageWindowRow`` from a
    usage row should route through this helper.
    """
    return UsageWindowRow(
        account_id=entry.account_id,
        used_percent=entry.used_percent,
        reset_at=entry.reset_at,
        window_minutes=entry.window_minutes,
        recorded_at=entry.recorded_at,
    )


@dataclass(frozen=True)
class CurrentUsage:
    primary: dict[str, UsageHistory]
    secondary: dict[str, UsageHistory]
    monthly: dict[str, UsageHistory]
    history_since: dict[str, datetime]

    def ordinary_rows(self) -> tuple[list[UsageWindowRow], list[UsageWindowRow]]:
        return usage_core.normalize_weekly_only_rows(
            [usage_history_to_window_row(entry) for entry in self.primary.values()],
            [usage_history_to_window_row(entry) for entry in self.secondary.values()],
        )


def select_current_usage(
    accounts: list[Account],
    primary: dict[str, UsageHistory],
    secondary: dict[str, UsageHistory],
    monthly: dict[str, UsageHistory],
) -> CurrentUsage:
    """Select before weekly remapping, without modifying repository snapshots."""
    current = CurrentUsage(primary.copy(), secondary.copy(), {}, {})
    for account in accounts:
        key = account.id
        month = monthly.get(key)
        if month is None:
            continue
        selected = usage_core.select_long_window_entry(
            account=account, primary_entry=primary.get(key), secondary_entry=secondary.get(key), monthly_entry=month
        )
        if selected is month:
            current.monthly[key] = month
            current.primary.pop(key, None)
            current.secondary.pop(key, None)
        elif month.used_percent is not None:
            # Projection history excludes the capture margin, but current rows can fall inside it.
            current.history_since[key] = month.recorded_at + timedelta(
                seconds=usage_core.SIBLING_FETCH_MARGIN_SECONDS, microseconds=1
            )
            for window in (current.primary, current.secondary):
                if key in window and window[key].recorded_at <= month.recorded_at:
                    del window[key]
    return current
