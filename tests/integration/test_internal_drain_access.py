from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core import shutdown
from app.modules.health.api import router

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@pytest.mark.parametrize(
    "peer, forwarded, allowed",
    [
        ("203.0.113.24", "127.0.0.1", False),
        ("2001:db8::24", "::1", False),
        ("127.0.0.1", "203.0.113.24", False),
        ("127.0.0.1", "127.0.0.1", True),
        ("::1", "::1", True),
    ],
)
async def test_drain_requires_local_peer_and_client(app_instance, monkeypatch, peer, forwarded, allowed):
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    transport = ASGITransport(app=app_instance, client=(peer, 50000))
    expected = 200 if allowed else 403
    try:
        async with AsyncClient(
            transport=transport, base_url="http://lb.example", headers={"X-Forwarded-For": forwarded}
        ) as client:
            assert (await client.post("/internal/drain/start")).status_code == expected
            assert shutdown.is_draining() is allowed
            assert shutdown.is_bridge_drain_active() is allowed
            shutdown.set_draining(True)
            assert (await client.get("/internal/drain/status")).status_code == expected
            assert (await client.post("/internal/drain/stop")).status_code == expected
            assert shutdown.is_draining() is not allowed
    finally:
        shutdown.reset()


async def test_drain_denied_without_capture():
    app = FastAPI()
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lb.example") as client:
        assert (await client.get("/internal/drain/status")).status_code == 403
