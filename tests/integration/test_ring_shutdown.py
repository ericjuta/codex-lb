from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI

from app.modules.proxy.ring_membership import RingMembershipService

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_shutdown_does_not_cancel_registration_cleanup_twice(
    app_instance: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = asyncio.Event()
    cleaning = asyncio.Event()
    release = asyncio.Event()
    events: list[str] = []

    async def register(self: RingMembershipService, instance_id: str, *, endpoint_base_url: str | None) -> None:
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cleaning.set()
            await release.wait()
            events.append("cleaned")
            raise

    async def mark_stale(self: RingMembershipService, instance_id: str, **kwargs: int) -> None:
        events.append("stale")

    monkeypatch.setattr(RingMembershipService, "register", register)
    monkeypatch.setattr(RingMembershipService, "mark_stale", mark_stale)

    async def run() -> None:
        async with app_instance.router.lifespan_context(app_instance):
            await asyncio.wait_for(started.wait(), timeout=3)

    lifespan = asyncio.create_task(run())
    try:
        await asyncio.wait_for(cleaning.wait(), timeout=6)
        # Observe without cancelling the worker while it closes the connection.
        done, _ = await asyncio.wait({lifespan}, timeout=2.25)
        assert not done
        assert not events
    finally:
        release.set()
        done, _ = await asyncio.wait({lifespan}, timeout=5)
        assert done
        lifespan.result()
    assert events == ["cleaned", "stale"]


@pytest.mark.asyncio
async def test_shutdown_ages_ring_only_after_deferred_cleanup_finishes(
    app_instance: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = asyncio.Event()
    cleaning = asyncio.Event()
    release = asyncio.Event()
    events: list[str] = []

    async def register(self: RingMembershipService, instance_id: str, *, endpoint_base_url: str | None) -> None:
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cleaning.set()
            await asyncio.shield(release.wait())

    def mark_complete() -> None:
        events.append("complete")

    async def mark_stale(self: RingMembershipService, instance_id: str, **kwargs: int) -> None:
        events.append("stale")

    monkeypatch.setattr(RingMembershipService, "register", register)
    monkeypatch.setattr(RingMembershipService, "mark_stale", mark_stale)
    monkeypatch.setattr("app.core.startup.mark_bridge_registration_complete", mark_complete)

    async def run() -> None:
        async with app_instance.router.lifespan_context(app_instance):
            await asyncio.wait_for(started.wait(), timeout=3)

    lifespan = asyncio.create_task(run())
    try:
        await asyncio.wait_for(cleaning.wait(), timeout=5)
        # A row aged while registration still writes would look active again.
        await asyncio.sleep(2.5)
        assert events == []
    finally:
        release.set()
        done, _ = await asyncio.wait({lifespan}, timeout=5)
        assert done
        lifespan.result()
    assert events == ["stale"]
