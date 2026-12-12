from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import TokenEncryptor
from app.core.usage import live_hub
from app.core.usage.live_snapshots import LiveRateLimitSnapshot, LiveUsageWindow
from app.core.utils.time import utcnow
from app.db.models import Account, AccountStatus, UsageHistory
from app.db.session import SessionLocal
from app.modules.accounts.repository import AccountsRepository
from app.modules.usage import live_ingest
from app.modules.usage.repository import UsageRepository

pytestmark = pytest.mark.integration


def _make_account(account_id: str, email: str, *, chatgpt_account_id: str | None = None) -> Account:
    encryptor = TokenEncryptor()
    return Account(
        id=account_id,
        chatgpt_account_id=chatgpt_account_id,
        email=email,
        plan_type="plus",
        access_token_encrypted=encryptor.encrypt("access"),
        refresh_token_encrypted=encryptor.encrypt("refresh"),
        id_token_encrypted=encryptor.encrypt("id"),
        last_refresh=utcnow(),
        status=AccountStatus.ACTIVE,
    )


def _snapshot() -> LiveRateLimitSnapshot:
    now_epoch = int(utcnow().timestamp())
    return LiveRateLimitSnapshot(
        primary=LiveUsageWindow(used_percent=33.0, window_minutes=300, reset_at=now_epoch + 300),
        secondary=LiveUsageWindow(used_percent=44.0, window_minutes=10080, reset_at=now_epoch + 5 * 24 * 3600),
        credits_has=True,
        credits_unlimited=False,
        credits_balance=7.5,
    )


async def _wait_for_rows(account_id: str, *, timeout: float = 5.0) -> tuple[UsageHistory | None, UsageHistory | None]:
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        async with SessionLocal() as session:
            repo = UsageRepository(session)
            primary = await repo.latest_entry_for_account(account_id, window="primary")
            secondary = await repo.latest_entry_for_account(account_id, window="secondary")
        if primary is not None and secondary is not None:
            return primary, secondary
        if asyncio.get_event_loop().time() >= deadline:
            return primary, secondary
        await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_live_ingestor_writes_usage_rows_for_internal_account(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(_make_account("acc_live_internal", "live-internal@example.com"))

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        ingestor.publish(_snapshot(), account_id="acc_live_internal")
        primary, secondary = await _wait_for_rows("acc_live_internal")
    finally:
        await ingestor.stop()

    assert primary is not None and secondary is not None
    assert primary.used_percent == pytest.approx(33.0)
    assert primary.window_minutes == 300
    assert primary.credits_has is True
    assert primary.credits_balance == pytest.approx(7.5)
    assert secondary.used_percent == pytest.approx(44.0)
    assert secondary.window_minutes == 10080
    assert primary.recorded_at == secondary.recorded_at


@pytest.mark.asyncio
async def test_live_ingestor_invalidates_rate_limit_header_cache(monkeypatch, db_setup) -> None:
    del db_setup
    from app.modules.usage import live_ingest as live_ingest_module

    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(_make_account("acc_live_headers", "live-headers@example.com"))

    invalidations: list[int] = []

    class _SpyHeadersCache:
        async def invalidate(self) -> None:
            invalidations.append(1)

    monkeypatch.setattr(live_ingest_module, "get_rate_limit_headers_cache", lambda: _SpyHeadersCache())

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        ingestor.publish(_snapshot(), account_id="acc_live_headers")
        primary, secondary = await _wait_for_rows("acc_live_headers")
        deadline = asyncio.get_event_loop().time() + 5.0
        while not invalidations and asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(0.05)
    finally:
        await ingestor.stop()

    assert primary is not None and secondary is not None
    assert invalidations == [1]


@pytest.mark.asyncio
async def test_live_ingestor_trailing_invalidation_covers_throttled_writes(monkeypatch, db_setup) -> None:
    del db_setup
    from app.modules.usage import live_ingest as live_ingest_module

    async with SessionLocal() as session:
        repo = AccountsRepository(session)
        await repo.upsert(_make_account("acc_live_trail_a", "live-trail-a@example.com"))
        await repo.upsert(_make_account("acc_live_trail_b", "live-trail-b@example.com"))

    invalidations: list[float] = []

    class _SpyHeadersCache:
        async def invalidate(self) -> None:
            invalidations.append(asyncio.get_event_loop().time())

    monkeypatch.setattr(live_ingest_module, "get_rate_limit_headers_cache", lambda: _SpyHeadersCache())
    monkeypatch.setattr(live_ingest_module, "_CACHE_INVALIDATION_MIN_INTERVAL_SECONDS", 0.2)

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        # Two accounts write inside one throttle window: the second write
        # must still be covered by a trailing invalidation.
        ingestor.publish(_snapshot(), account_id="acc_live_trail_a")
        ingestor.publish(_snapshot(), account_id="acc_live_trail_b")
        deadline = asyncio.get_event_loop().time() + 5.0
        while len(invalidations) < 2 and asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(0.05)
    finally:
        await ingestor.stop()

    assert len(invalidations) >= 2


@pytest.mark.asyncio
async def test_live_ingestor_carries_credits_on_secondary_only_snapshots(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(
            _make_account("acc_live_secondary_only", "live-secondary-only@example.com")
        )

    now_epoch = int(utcnow().timestamp())
    snapshot = LiveRateLimitSnapshot(
        primary=None,
        secondary=LiveUsageWindow(used_percent=44.0, window_minutes=10080, reset_at=now_epoch + 5 * 24 * 3600),
        credits_has=True,
        credits_unlimited=False,
        credits_balance=9.25,
    )

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        ingestor.publish(snapshot, account_id="acc_live_secondary_only")
        deadline = asyncio.get_event_loop().time() + 5.0
        secondary = None
        while secondary is None and asyncio.get_event_loop().time() < deadline:
            async with SessionLocal() as session:
                secondary = await UsageRepository(session).latest_entry_for_account(
                    "acc_live_secondary_only", window="secondary"
                )
            if secondary is None:
                await asyncio.sleep(0.05)
    finally:
        await ingestor.stop()

    assert secondary is not None
    assert secondary.credits_has is True
    assert secondary.credits_balance == pytest.approx(9.25)


@pytest.mark.asyncio
@pytest.mark.parametrize("minutes,placeholder", [(43200, False), (43800, True)])
async def test_live_ingestor_normalizes_monthly_only_snapshots(async_client, db_setup, minutes, placeholder) -> None:
    del db_setup
    account = _make_account("acc_live_monthly", "live-monthly@example.com")
    account.plan_type = "team"
    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(account)

    now_epoch = int(utcnow().timestamp())
    snapshot = LiveRateLimitSnapshot(
        primary=LiveUsageWindow(used_percent=42.0, window_minutes=minutes, reset_at=now_epoch + 30 * 24 * 3600),
        secondary=LiveUsageWindow(used_percent=0, window_minutes=0, reset_at=None) if placeholder else None,
        credits_has=True,
        credits_unlimited=False,
        credits_balance=8.75,
    )

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        ingestor.publish(snapshot, account_id="acc_live_monthly")
        deadline = asyncio.get_event_loop().time() + 5.0
        monthly = None
        while monthly is None and asyncio.get_event_loop().time() < deadline:
            async with SessionLocal() as session:
                monthly = await UsageRepository(session).latest_entry_for_account("acc_live_monthly", window="monthly")
            if monthly is None:
                await asyncio.sleep(0.05)
        async with SessionLocal() as session:
            primary = await UsageRepository(session).latest_entry_for_account("acc_live_monthly", window="primary")
            secondary = await UsageRepository(session).latest_entry_for_account("acc_live_monthly", window="secondary")
    finally:
        await ingestor.stop()

    assert monthly is not None
    assert monthly.used_percent == pytest.approx(42.0)
    assert monthly.credits_has is True
    assert primary is None
    assert secondary is None

    response = await async_client.get("/api/accounts")
    assert response.status_code == 200
    summary = response.json()["accounts"][0]
    assert summary["windowMinutesMonthly"] == minutes
    assert summary["resetAtMonthly"] is not None
    assert summary["usage"]["monthlyRemainingPercent"] == 58
    assert summary["windowMinutesPrimary"] is None
    assert summary["windowMinutesSecondary"] is None
    assert summary["capacityCreditsMonthly"] is None
    assert summary["remainingCreditsMonthly"] is None


@pytest.mark.asyncio
async def test_live_ingestor_resolves_chatgpt_account_id(db_setup) -> None:
    del db_setup
    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(
            _make_account("acc_live_resolved", "live-resolved@example.com", chatgpt_account_id="workspace-live-1")
        )

    ingestor = live_ingest.LiveUsageIngestor(queue_size=8, write_min_interval_seconds=0.0)
    ingestor.start()
    try:
        ingestor.publish(_snapshot(), chatgpt_account_id="workspace-live-1")
        primary, secondary = await _wait_for_rows("acc_live_resolved")
    finally:
        await ingestor.stop()

    assert primary is not None and secondary is not None


@pytest.mark.asyncio
async def test_live_ingestion_kill_switch_disables_publishing(monkeypatch, db_setup) -> None:
    del db_setup
    from app.core.config.settings import get_settings

    monkeypatch.setenv("CODEX_LB_LIVE_USAGE_INGESTION_ENABLED", "false")
    get_settings.cache_clear()
    try:
        assert live_ingest.start_live_usage_ingestor() is None
        captured: list[object] = []
        live_hub.register_live_usage_publisher(None)
        live_hub.publish_live_usage(_snapshot(), account_id="acc-any")
        assert captured == []
    finally:
        await live_ingest.stop_live_usage_ingestor()
        get_settings.cache_clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [False, True])
async def test_live_snapshot_rolls_back_and_can_retry(db_setup, monkeypatch: pytest.MonkeyPatch, cancel: bool) -> None:
    account_id = "acc_live_atomic"
    async with SessionLocal() as session:
        await AccountsRepository(session).upsert(_make_account(account_id, "atomic@example.com"))

    ingestor = live_ingest.LiveUsageIngestor(queue_size=2, write_min_interval_seconds=60)
    invalidate = AsyncMock()
    monkeypatch.setattr(ingestor, "_invalidate_caches_throttled", invalidate)
    item = live_ingest._QueuedSnapshot(account_id, None, _snapshot(), utcnow())
    commit = AsyncSession.commit
    flushed = asyncio.Event()

    async def interrupt_write(session: AsyncSession) -> None:
        # Force separate inserts even when the driver batches rows.
        rows = [row for row in session.new if isinstance(row, UsageHistory)]
        for row in rows:
            if row.window == "primary":
                await session.flush([row])
            elif row.window == "secondary":
                flushed.set()
                if cancel:
                    await asyncio.Event().wait()
                del row.used_percent  # Force a NOT NULL violation on the second insert.
        await commit(session)

    with monkeypatch.context() as patch:
        patch.setattr(AsyncSession, "commit", interrupt_write)
        if cancel:
            task = asyncio.create_task(ingestor._ingest(item))
            await asyncio.wait_for(flushed.wait(), timeout=5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(IntegrityError):
                await ingestor._ingest(item)

    invalidate.assert_not_awaited()
    async with SessionLocal() as session:
        repo = UsageRepository(session)
        for window in ("primary", "secondary"):
            assert await repo.latest_entry_for_account(account_id, window=window) is None

    await ingestor._ingest(item)
    invalidate.assert_awaited_once()
    primary, secondary = await _wait_for_rows(account_id)
    assert primary is not None and secondary is not None
    assert primary.recorded_at == secondary.recorded_at == item.observed_at
    assert secondary.credits_balance is None


@pytest.mark.asyncio
async def test_live_snapshot_retries_one_sqlite_lock(db_setup, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3

    from app.db.sqlite_retry import session_uses_sqlite

    account_id = "acc_live_retry"
    async with SessionLocal() as session:
        if not session_uses_sqlite(session):
            pytest.skip("SQLite lock retry")
        await AccountsRepository(session).upsert(_make_account(account_id, "lock@example.com"))
    ingestor = live_ingest.LiveUsageIngestor(queue_size=2, write_min_interval_seconds=60)
    invalidate = AsyncMock()
    monkeypatch.setattr(ingestor, "_invalidate_caches_throttled", invalidate)
    commit = AsyncSession.commit
    attempts: list[list[UsageHistory]] = []

    async def lock_once(session: AsyncSession) -> None:
        rows = [row for row in session.new if isinstance(row, UsageHistory) and row.account_id == account_id]
        if rows:
            attempts.append(rows)
            if len(attempts) == 1:
                await session.flush([rows[0]])
                raise sqlite3.OperationalError("database is locked")
        await commit(session)

    monkeypatch.setattr(AsyncSession, "commit", lock_once)
    ingestor.start()
    try:
        ingestor.publish(_snapshot(), account_id=account_id)
        primary, secondary = await _wait_for_rows(account_id)
    finally:
        await ingestor.stop()
    assert primary is not None and secondary is not None
    assert len(attempts) == 2
    assert primary.recorded_at == secondary.recorded_at == attempts[0][0].recorded_at
    invalidate.assert_awaited_once()
