from __future__ import annotations

from datetime import timedelta

from app.core import usage as usage_core
from app.core.utils.time import utcnow
from app.db.models import Account
from app.modules.accounts.repository import AccountsRepository
from app.modules.request_logs.repository import RequestLogsRepository
from app.modules.usage.builders import (
    build_usage_cost_from_aggregate,
    build_usage_history_response,
    build_usage_metrics_from_aggregate,
    build_usage_summary_response,
    build_usage_window_response,
)
from app.modules.usage.mappers import CurrentUsage, select_current_usage, usage_history_to_window_row
from app.modules.usage.repository import UsageRepository
from app.modules.usage.schemas import (
    UsageHistoryResponse,
    UsageSummaryResponse,
    UsageWindowResponse,
)


class UsageService:
    def __init__(
        self,
        usage_repo: UsageRepository,
        logs_repo: RequestLogsRepository,
        accounts_repo: AccountsRepository,
    ) -> None:
        self._usage_repo = usage_repo
        self._logs_repo = logs_repo
        self._accounts_repo = accounts_repo

    async def get_usage_summary(self) -> UsageSummaryResponse:
        now = utcnow()
        accounts = await self._accounts_repo.list_accounts()

        current = await self._current_usage(accounts)
        primary_rows, secondary_rows = current.ordinary_rows()
        secondary_minutes = usage_core.resolve_window_minutes("secondary", secondary_rows)
        # Aggregate the window in SQL instead of hydrating every RequestLog
        # ORM row (a 7-day secondary window is easily 10^5+ full rows).
        logs_aggregate = None
        if secondary_minutes:
            logs_aggregate = await self._logs_repo.aggregate_usage_metrics_since(
                now - timedelta(minutes=secondary_minutes)
            )
        return build_usage_summary_response(
            accounts=accounts,
            primary_rows=primary_rows,
            secondary_rows=secondary_rows,
            monthly_rows=[usage_history_to_window_row(entry) for entry in current.monthly.values()],
            logs_secondary=[],
            metrics_override=build_usage_metrics_from_aggregate(logs_aggregate),
            cost_override=build_usage_cost_from_aggregate(logs_aggregate),
        )

    async def get_usage_history(self, hours: int) -> UsageHistoryResponse:
        now = utcnow()
        since = now - timedelta(hours=hours)
        accounts = await self._accounts_repo.list_accounts()
        usage_rows = [row.to_window_row() for row in await self._usage_repo.aggregate_since(since, window="primary")]

        return build_usage_history_response(
            hours=hours,
            usage_rows=usage_rows,
            accounts=accounts,
            window="primary",
        )

    async def get_usage_window(self, window: str) -> UsageWindowResponse:
        window_key = (window or "").lower()
        if window_key not in {"primary", "secondary"}:
            raise ValueError("window must be 'primary' or 'secondary'")
        accounts = await self._accounts_repo.list_accounts()
        current = await self._current_usage(accounts)
        primary_rows, secondary_rows = current.ordinary_rows()
        usage_rows = primary_rows if window_key == "primary" else secondary_rows
        window_minutes = usage_core.resolve_window_minutes(window_key, usage_rows)
        return build_usage_window_response(
            window_key=window_key,
            window_minutes=window_minutes,
            usage_rows=usage_rows,
            accounts=accounts,
        )

    async def _current_usage(self, accounts: list[Account]) -> CurrentUsage:
        return select_current_usage(
            accounts,
            await self._usage_repo.latest_by_account(window="primary"),
            await self._usage_repo.latest_by_account(window="secondary"),
            await self._usage_repo.latest_by_account(window="monthly"),
        )
