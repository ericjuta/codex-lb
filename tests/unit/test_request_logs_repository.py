from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, ResourceClosedError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RequestLog
from app.db.session import SessionLocal
from app.modules.request_logs import repository as repository_module
from app.modules.request_logs.repository import RequestLogsRepository


def _sqlite_locked_error() -> OperationalError:
    return OperationalError("insert request log", {}, Exception("database is locked"))


class _RetryCommitSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.commits = 0
        self.rollbacks = 0
        self.refreshed: object | None = None

    def add(self, row: object) -> None:
        self.added.append(row)

    def in_transaction(self) -> bool:
        return True

    def get_bind(self) -> SimpleNamespace:
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    async def commit(self) -> None:
        self.commits += 1
        if self.commits == 1:
            raise _sqlite_locked_error()

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def refresh(self, row: object) -> None:
        self.refreshed = row


class _ScalarRows:
    def __init__(self, rows: list[RequestLog]) -> None:
        self._rows = rows

    def first(self) -> None:
        return None

    def scalars(self) -> list[RequestLog]:
        return self._rows


class _RetryUpdateSession:
    def __init__(self) -> None:
        self.execute_calls = 0
        self.commits = 0
        self.rollbacks = 0
        self.logs: list[RequestLog] = []

    def in_transaction(self) -> bool:
        return True

    def get_bind(self) -> SimpleNamespace:
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    async def execute(self, _: object) -> _ScalarRows:
        self.execute_calls += 1
        if self.execute_calls % 2 == 1:
            return _ScalarRows([])
        log = RequestLog(
            account_id=None,
            request_id="req_retry_model_update",
            model="internal-host-model",
            input_tokens=1000,
            output_tokens=500,
            latency_ms=1,
            status="success",
            error_code=None,
        )
        self.logs.append(log)
        return _ScalarRows([log])

    async def commit(self) -> None:
        self.commits += 1
        if self.commits == 1:
            raise _sqlite_locked_error()

    async def rollback(self) -> None:
        self.rollbacks += 1


async def _no_sleep(_: float) -> None:
    return None


@pytest.mark.asyncio
async def test_add_log_ignores_closed_transaction(monkeypatch) -> None:
    async with SessionLocal() as session:
        repo = RequestLogsRepository(session)

        async def _commit_failure() -> None:
            raise ResourceClosedError("This transaction is closed")

        async def _refresh_failure(_: object) -> None:
            raise AssertionError("refresh should not be called after commit failure")

        monkeypatch.setattr(session, "commit", _commit_failure)
        monkeypatch.setattr(session, "refresh", _refresh_failure)

        log = await repo.add_log(
            account_id=None,
            request_id="req",
            model="gpt-5.2",
            input_tokens=1000,
            output_tokens=500,
            latency_ms=1,
            status="success",
            error_code=None,
            plan_type="plus",
        )

        assert log.request_id == "req"
        assert log.cost_usd is not None


@pytest.mark.asyncio
async def test_add_log_persists_request_kind(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        repo = RequestLogsRepository(session)

        saved = await repo.add_log(
            account_id=None,
            request_id="req_kind",
            model="gpt-5.2",
            input_tokens=10,
            output_tokens=5,
            latency_ms=1,
            status="success",
            error_code=None,
            request_kind="warmup",
        )

        persisted = await session.scalar(select(RequestLog).where(RequestLog.id == saved.id))
        assert persisted is not None
        assert persisted.request_kind == "warmup"


@pytest.mark.asyncio
async def test_add_log_retries_sqlite_lock_with_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.db.sqlite_retry.asyncio.sleep", _no_sleep)
    session = _RetryCommitSession()
    repo = RequestLogsRepository(cast(AsyncSession, session))

    log = await repo.add_log(
        account_id=None,
        request_id="req_retry_log",
        model="gpt-5.2",
        input_tokens=1000,
        output_tokens=500,
        latency_ms=1,
        status="success",
        error_code=None,
    )

    assert isinstance(log, RequestLog)
    assert session.commits == 2
    assert session.rollbacks == 1
    assert len(session.added) == 2
    assert session.added[-1] is log
    assert session.refreshed is None


@pytest.mark.asyncio
async def test_update_model_for_request_retries_sqlite_lock_with_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.db.sqlite_retry.asyncio.sleep", _no_sleep)
    monkeypatch.setattr("app.modules.request_logs.repository.lock_fold_state", AsyncMock(return_value=None))
    session = _RetryUpdateSession()
    repo = RequestLogsRepository(cast(AsyncSession, session))

    updated = await repo.update_model_for_request("req_retry_model_update", "gpt-5.4")

    assert updated == 1
    assert session.execute_calls == 4
    assert session.commits == 2
    assert session.rollbacks == 1
    assert session.logs[-1].model == "gpt-5.4"


@pytest.mark.asyncio
async def test_add_log_persists_archive_request_id(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        repo = RequestLogsRepository(session)

        explicit = await repo.add_log(
            account_id=None,
            request_id="resp_downstream",
            archive_request_id="req_archive_origin",
            model="gpt-5.2",
            input_tokens=10,
            output_tokens=5,
            latency_ms=1,
            status="success",
            error_code=None,
        )
        fallback = await repo.add_log(
            account_id=None,
            request_id="req_archive_same",
            model="gpt-5.2",
            input_tokens=10,
            output_tokens=5,
            latency_ms=1,
            status="success",
            error_code=None,
        )

        explicit_persisted = await session.scalar(select(RequestLog).where(RequestLog.id == explicit.id))
        fallback_persisted = await session.scalar(select(RequestLog).where(RequestLog.id == fallback.id))

    assert explicit_persisted is not None
    assert explicit_persisted.request_id == "resp_downstream"
    assert explicit_persisted.archive_request_id == "req_archive_origin"
    assert fallback_persisted is not None
    assert fallback_persisted.archive_request_id == "req_archive_same"


@pytest.mark.asyncio
async def test_aggregate_request_activity_bounds_raw_tail_by_requested_at(monkeypatch) -> None:
    session = AsyncMock()
    session.get_bind = MagicMock(return_value=SimpleNamespace(dialect=SimpleNamespace(name="sqlite")))
    since = datetime(2026, 7, 1)
    until = datetime(2026, 7, 2)
    session.execute.return_value = SimpleNamespace(all=lambda: [SimpleNamespace(label="2026-07-01", request_count=2)])
    monkeypatch.setattr(
        repository_module,
        "sum_labeled_hourly_window",
        AsyncMock(
            return_value=(
                {"2026-07-01": 3},
                [("2026-07-01", (since, until))],
            )
        ),
    )
    hourly_reader = AsyncMock(side_effect=AssertionError("activity must not materialize hourly rows"))
    monkeypatch.setattr(repository_module, "read_hourly_window", hourly_reader)

    result = await RequestLogsRepository(session).aggregate_request_activity([("2026-07-01", since, until)])

    assert [(day.date, day.requests) for day in result] == [("2026-07-01", 5)]
    hourly_reader.assert_not_awaited()
    statement = str(session.execute.await_args.args[0])
    assert "request_logs.requested_at >=" in statement
    assert "request_logs.requested_at <" in statement


@pytest.mark.asyncio
async def test_aggregate_request_activity_batches_folded_windows_and_merges_raw_complements(monkeypatch) -> None:
    session = AsyncMock()
    since = datetime(2026, 7, 1)
    windows = [
        (f"2026-07-{index + 1:03d}", since + timedelta(days=index), since + timedelta(days=index + 1))
        for index in range(repository_module._REQUEST_ACTIVITY_SQL_BATCH_SIZE + 1)
    ]
    folded_batch_sizes: list[int] = []

    async def _sum_labeled_hourly_window(_session, window_batch, *, filters):
        del _session, filters
        folded_batch_sizes.append(len(window_batch))
        folded_counts = {}
        if len(folded_batch_sizes) == 1:
            folded_counts[windows[0][0]] = 2
        else:
            folded_counts[windows[-1][0]] = 5
        return folded_counts, [(label, (start, end)) for label, start, end in window_batch]

    monkeypatch.setattr(repository_module, "sum_labeled_hourly_window", _sum_labeled_hourly_window)
    raw_rows = iter(
        [
            [SimpleNamespace(label=windows[0][0], request_count=4)],
            [SimpleNamespace(label=windows[-1][0], request_count=6)],
        ]
    )

    async def _execute(_statement):
        return SimpleNamespace(all=lambda: next(raw_rows))

    session.execute.side_effect = _execute

    result = await RequestLogsRepository(session).aggregate_request_activity(windows)

    assert folded_batch_sizes == [repository_module._REQUEST_ACTIVITY_SQL_BATCH_SIZE, 1]
    assert session.execute.await_count == 2
    assert [(day.date, day.requests) for day in result] == [
        (windows[0][0], 6),
        (windows[-1][0], 11),
    ]


@pytest.mark.asyncio
async def test_add_log_persists_ttft_phase_and_prewarm_fields(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        repo = RequestLogsRepository(session)

        saved = await repo.add_log(
            account_id=None,
            request_id="req_phase",
            model="gpt-5.2",
            input_tokens=50000,
            output_tokens=5,
            latency_ms=1000,
            status="success",
            error_code=None,
            latency_first_token_ms=900,
            latency_response_created_ms=210,
            latency_first_upstream_event_ms=180,
            latency_response_create_gate_wait_ms=50,
            latency_bridge_queue_wait_ms=40,
            prewarm_status="success",
            prewarm_latency_ms=120,
            prewarm_canary_bucket="treatment",
            prewarm_eligible_reason="first_turn_50k_gap_2m",
            session_previous_gap_ms=180000,
        )

        persisted = await session.scalar(select(RequestLog).where(RequestLog.id == saved.id))

    assert persisted is not None
    assert persisted.latency_response_created_ms == 210
    assert persisted.latency_first_upstream_event_ms == 180
    assert persisted.latency_response_create_gate_wait_ms == 50
    assert persisted.latency_bridge_queue_wait_ms == 40
    assert persisted.prewarm_status == "success"
    assert persisted.prewarm_latency_ms == 120
    assert persisted.prewarm_canary_bucket == "treatment"
    assert persisted.prewarm_eligible_reason == "first_turn_50k_gap_2m"
    assert persisted.session_previous_gap_ms == 180000


@pytest.mark.asyncio
async def test_find_latest_account_id_for_response_id_prefers_session_then_falls_back_to_api_key_scope() -> None:
    session = AsyncMock()
    repo = RequestLogsRepository(session)
    executed_sql: list[str] = []
    returned_values = iter(
        [
            ("acc_latest", None, None),
            ("acc_scoped", None, None),
            ("acc_session", None, "sid_terminal_a"),
            None,
            ("acc_scoped", None, None),
            None,
        ]
    )

    async def _execute(statement):
        executed_sql.append(str(statement))
        value = next(returned_values)
        return SimpleNamespace(one_or_none=lambda: value)

    session.execute.side_effect = _execute

    owner_any = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id=None,
    )
    owner_scoped = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id="api_key_1",
    )
    owner_session = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id="api_key_1",
        session_id="sid_terminal_a",
    )
    owner_session_fallback = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id="api_key_1",
        session_id="sid_terminal_b",
    )
    owner_missing = await repo.find_latest_account_id_for_response_id(
        response_id="resp_missing_owner",
        api_key_id=None,
    )

    assert owner_any == "acc_latest"
    assert owner_scoped == "acc_scoped"
    assert owner_session == "acc_session"
    assert owner_session_fallback == "acc_scoped"
    assert owner_missing is None
    assert "request_logs.api_key_id = :api_key_id_1" not in executed_sql[0]
    assert "request_logs.api_key_id = :api_key_id_1" in executed_sql[1]
    assert "request_logs.session_id = :session_id_1" in executed_sql[2]
    assert "request_logs.session_id = :session_id_1" in executed_sql[3]
    assert "request_logs.session_id = :session_id_1" not in executed_sql[4]


@pytest.mark.asyncio
async def test_find_latest_account_id_for_response_id_ignores_blank_response_id() -> None:
    session = AsyncMock()
    repo = RequestLogsRepository(session)

    owner = await repo.find_latest_account_id_for_response_id(
        response_id="   ",
        api_key_id="api_key_1",
        session_id="sid_terminal_a",
    )

    assert owner is None
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_find_latest_account_id_for_response_id_ignores_blank_session_id_scope() -> None:
    session = AsyncMock()
    repo = RequestLogsRepository(session)
    executed_sql: list[str] = []

    async def _execute(statement):
        executed_sql.append(str(statement))
        return SimpleNamespace(one_or_none=lambda: ("acc_scoped", None, None))

    session.execute.side_effect = _execute

    owner = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id="api_key_1",
        session_id="   ",
    )

    assert owner == "acc_scoped"
    assert len(executed_sql) == 1
    assert "request_logs.session_id = :session_id_1" not in executed_sql[0]


@pytest.mark.asyncio
async def test_find_latest_account_id_for_response_id_falls_back_when_session_scope_owner_is_blank() -> None:
    session = AsyncMock()
    repo = RequestLogsRepository(session)
    executed_sql: list[str] = []
    returned_values = iter([("   ", None, "sid_terminal_a"), ("acc_fallback", None, None)])

    async def _execute(statement):
        executed_sql.append(str(statement))
        return SimpleNamespace(one_or_none=lambda: next(returned_values))

    session.execute.side_effect = _execute

    owner = await repo.find_latest_account_id_for_response_id(
        response_id="resp_lookup_owner",
        api_key_id="api_key_1",
        session_id="sid_terminal_a",
    )

    assert owner == "acc_fallback"
    assert len(executed_sql) == 2
    assert "request_logs.session_id = :session_id_1" in executed_sql[0]
    assert "request_logs.session_id = :session_id_1" not in executed_sql[1]
