from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.core.utils.sse import parse_sse_data_json
from app.db.models import ApiKeyUsageReservation
from app.db.session import SessionLocal
from app.dependencies import get_proxy_service_for_app
from app.modules.proxy import service as proxy_service
from app.modules.proxy.load_balancer import AccountSelection
from tests.integration.test_http_responses_bridge import (
    _cleanup_http_bridge_sessions,  # noqa: F401
    _collect_sse_events,
    _FakeBridgeUpstreamWebSocket,
    _FakeUpstreamMessage,
    _get_account,
    _import_account,
    _install_bridge_settings_with_limits,
)

pytestmark = pytest.mark.integration


class _TooBigUpstream(_FakeBridgeUpstreamWebSocket):
    def __init__(self, after_output: bool) -> None:
        super().__init__()
        self.after_output = after_output
        self.retired = asyncio.Event()

    async def close(self) -> None:
        await super().close()
        self.retired.set()

    async def send_text(self, text: str) -> None:
        self.sent_text.append(text)
        if self.after_output:
            for event in (
                {
                    "type": "response.created",
                    "response": {"id": "resp_too_big", "object": "response", "status": "in_progress"},
                },
                {
                    "type": "response.output_text.delta",
                    "response_id": "resp_too_big",
                    "delta": "partial",
                    "output_index": 0,
                    "content_index": 0,
                },
            ):
                await self._messages.put(_FakeUpstreamMessage("text", text=json.dumps(event, indent=2)))
        await self._messages.put(_FakeUpstreamMessage("close", close_code=1009))


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/v1/responses", "/v1/responses/", "/backend-api/codex/responses"])
@pytest.mark.parametrize("after_output", [False, True])
async def test_close_1009_is_terminal_and_same_account_can_recover(
    async_client, app_instance, monkeypatch, path: str, after_output: bool
) -> None:
    _install_bridge_settings_with_limits(monkeypatch, enabled=True)
    account = await _get_account(await _import_account(async_client, "acc_size", "size@example.com"))
    rejected = _TooBigUpstream(after_output)
    healthy = _FakeBridgeUpstreamWebSocket()
    connect = AsyncMock(side_effect=[rejected, healthy])
    monkeypatch.setattr(proxy_service, "connect_responses_websocket", connect)
    service = get_proxy_service_for_app(app_instance)
    monkeypatch.setattr(service, "_ensure_fresh_with_budget", AsyncMock(return_value=account))
    exclusions: list[set[str]] = []

    async def select_only_account(*args, **kwargs):
        excluded: set[str] = set(kwargs.get("exclude_account_ids") or ())
        exclusions.append(excluded)
        if excluded:
            return AccountSelection(account=None, error_code="no_accounts", error_message="No eligible account")
        return AccountSelection(account=account, error_message=None)

    monkeypatch.setattr(service, "_select_account_with_budget", select_only_account)
    health = AsyncMock()
    monkeypatch.setattr(service, "_handle_stream_error", health)
    settings = await async_client.put("/api/settings", json={"apiKeyAuthEnabled": True})
    assert settings.status_code == 200
    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "bridge-size",
            "limits": [{"limitType": "total_tokens", "limitWindow": "weekly", "maxValue": 1_000_000}],
        },
    )
    assert created.status_code == 200
    key = created.json()
    headers = {"x-codex-turn-state": "turn_state_size", "Authorization": f"Bearer {key['key']}"}
    body = {
        "model": "gpt-5.4",
        "instructions": "test",
        "input": "hello",
        "stream": True,
        "prompt_cache_key": "close-1009-series",
    }

    response = await async_client.post(path, json=body, headers=headers)

    if not after_output and path.startswith("/v1/"):
        assert response.status_code == 400
    if response.status_code == 400:
        assert not after_output
        error = response.json()["error"]
    else:
        assert response.status_code == 200
        events = [e for block in response.text.split("\n\n") if (e := parse_sse_data_json(block)) is not None]
        failures = [e for e in events if e["type"] in {"error", "response.failed"}]
        assert len(failures) == 1
        failure = failures[0]
        detail = failure["response"] if failure["type"] == "response.failed" else failure
        assert isinstance(detail, dict)
        error = detail["error"]
        if after_output:
            assert [e["delta"] for e in events if e["type"] == "response.output_text.delta"] == ["partial"]
    assert isinstance(error, dict)
    assert error["code"] == "payload_too_large"
    assert error["type"] == "invalid_request_error"
    assert error["param"] == "input"
    assert len(rejected.sent_text) == 1
    connect.assert_awaited_once()
    health.assert_not_awaited()
    assert exclusions and not any(exclusions)
    await asyncio.wait_for(rejected.retired.wait(), timeout=3)
    assert rejected.closed

    # The reader delivers response.completed before finishing reservation settlement.
    finalized = asyncio.Event()
    finalize = service._finalize_websocket_request_state

    async def finalize_healthy_turn(*args, **kwargs):
        await finalize(*args, **kwargs)
        finalized.set()

    monkeypatch.setattr(service, "_finalize_websocket_request_state", finalize_healthy_turn)
    events = await _collect_sse_events(async_client, path, json_body=body, headers=headers)
    await asyncio.wait_for(finalized.wait(), timeout=5)
    assert events[-1]["type"] == "response.completed"
    assert connect.await_count == 2 and len(healthy.sent_text) == 1
    assert connect.await_args_list[0].args[2] == connect.await_args_list[1].args[2]
    health.assert_not_awaited()
    assert not any(exclusions)
    await service.drain_persistence_tasks(timeout_seconds=5)
    async with SessionLocal() as db:
        statuses = (
            await db.scalars(
                select(ApiKeyUsageReservation.status).where(ApiKeyUsageReservation.api_key_id == key["id"])
            )
        ).all()
    assert sorted(statuses) == ["finalized", "released"]
    for session in service._http_bridge_sessions.values():
        assert not session.pending_requests and session.queued_request_count == 0
        assert not session.response_create_gate.locked()
