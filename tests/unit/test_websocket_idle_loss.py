from __future__ import annotations

import asyncio
from collections import deque
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock

import anyio
import pytest
from fastapi import WebSocket

from app.core.clients.proxy_websocket import UpstreamWebSocket
from app.modules.proxy._service.support import (
    _DownstreamWebSocketActivity,
    _WebSocketContinuityState,
    _WebSocketRequestState,
    _WebSocketUpstreamControl,
)
from app.modules.proxy._service.websocket.mixin import _close_after_idle_upstream_loss
from app.modules.proxy._service.websocket.protocol import _WebSocketServiceProtocol

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


@pytest.mark.parametrize("newer_anchor", [False, True])
async def test_idle_loss_retires_only_the_physical_upstream_anchor(newer_anchor: bool) -> None:
    control = _WebSocketUpstreamControl(completed_response_delivered=True)
    continuity = _WebSocketContinuityState(
        last_completed_response_id="resp_current",
        last_completed_connection_id="newer_connection" if newer_anchor else control.connection_id,
        last_completed_input_count=2,
        last_pending_function_call_ids=["call_current"],
    )
    socket = SimpleNamespace(close=AsyncMock())
    upstream = SimpleNamespace(close=AsyncMock())
    proxy = SimpleNamespace(_schedule_websocket_continuity_persist=Mock())
    activity = _DownstreamWebSocketActivity()
    await _close_after_idle_upstream_loss(
        cast(_WebSocketServiceProtocol, proxy),
        cast(WebSocket, socket),
        cast(UpstreamWebSocket, upstream),
        pending_requests=deque(),
        pending_lock=anyio.Lock(),
        client_send_lock=anyio.Lock(),
        upstream_control=control,
        downstream_activity=activity,
        continuity_state=continuity,
        codex_session_affinity=True,
    )
    socket.close.assert_awaited_once_with(code=1012, reason="Upstream connection lost; reconnect with full context")
    upstream.close.assert_awaited_once()
    assert proxy._schedule_websocket_continuity_persist.call_count == int(not newer_anchor)
    assert activity.disconnected
    assert continuity.last_completed_response_id == ("resp_current" if newer_anchor else None)
    assert continuity.last_pending_function_call_ids == (["call_current"] if newer_anchor else [])


@pytest.mark.parametrize("boundary", ["public", "not_completed", "pending", "replay"])
async def test_idle_notification_preserves_other_lifecycle_boundaries(boundary: str) -> None:
    control = _WebSocketUpstreamControl(completed_response_delivered=boundary != "not_completed")
    pending = deque()
    if boundary == "pending":
        pending.append(Mock(spec=_WebSocketRequestState))
    if boundary == "replay":
        control.replay_request_state = Mock(spec=_WebSocketRequestState)
    socket = SimpleNamespace(close=AsyncMock())
    upstream = SimpleNamespace(close=AsyncMock())
    proxy = SimpleNamespace(_schedule_websocket_continuity_persist=Mock())
    await _close_after_idle_upstream_loss(
        cast(_WebSocketServiceProtocol, proxy),
        cast(WebSocket, socket),
        cast(UpstreamWebSocket, upstream),
        pending_requests=pending,
        pending_lock=anyio.Lock(),
        client_send_lock=anyio.Lock(),
        upstream_control=control,
        downstream_activity=_DownstreamWebSocketActivity(),
        codex_session_affinity=boundary != "public",
    )
    socket.close.assert_not_awaited()
    if boundary == "pending":
        assert len(pending) == 1


async def test_request_admitted_while_close_waits_is_not_treated_as_idle() -> None:
    control = _WebSocketUpstreamControl(completed_response_delivered=True)
    socket = SimpleNamespace(close=AsyncMock())
    upstream = SimpleNamespace(close=AsyncMock())
    proxy = SimpleNamespace(_schedule_websocket_continuity_persist=Mock())
    pending = deque()
    send_lock = anyio.Lock()
    await send_lock.acquire()
    task = asyncio.create_task(
        _close_after_idle_upstream_loss(
            cast(_WebSocketServiceProtocol, proxy),
            cast(WebSocket, socket),
            cast(UpstreamWebSocket, upstream),
            pending_requests=pending,
            pending_lock=anyio.Lock(),
            client_send_lock=send_lock,
            upstream_control=control,
            downstream_activity=_DownstreamWebSocketActivity(),
            codex_session_affinity=True,
        )
    )
    try:
        await asyncio.sleep(0)
        pending.append(Mock(spec=_WebSocketRequestState))
    finally:
        send_lock.release()
    await task
    socket.close.assert_not_awaited()
    assert len(pending) == 1
