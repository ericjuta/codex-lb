from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any, cast

import pytest

from app.modules.proxy import api as proxy_api_module

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
@pytest.mark.parametrize("pending_pull", [False, True], ids=["probe-completed", "probe-pending"])
@pytest.mark.parametrize(
    "failed_send", ["http.response.start", "http.response.body", None], ids=["headers", "heartbeat", "body-close"]
)
async def test_responses_disconnect_releases_probed_source(
    monkeypatch: pytest.MonkeyPatch, pending_pull: bool, failed_send: str | None
) -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from fastapi.responses import StreamingResponse
    from starlette.requests import ClientDisconnect
    from starlette.types import Message

    from app.core.openai.requests import ResponsesRequest

    pull_started = asyncio.Event()
    probe_task: asyncio.Task[str] | None = None
    lifecycle: list[str] = []

    async def stream_source() -> AsyncGenerator[str, None]:
        try:
            pull_started.set()
            if pending_pull:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    await asyncio.sleep(0)
                    lifecycle.append("pull settled")
            yield 'data: {"type":"response.created"}\n\n'
        finally:
            await asyncio.sleep(0)
            lifecycle.append("lease released")

    async def wait_for_probe(task: asyncio.Task[str], **_kwargs: Any) -> bool:
        nonlocal probe_task
        probe_task = task
        if pending_pull:
            await pull_started.wait()
            return False
        await task
        return True

    source = stream_source()
    service = SimpleNamespace(stream_responses=lambda *_args, **_kwargs: source)
    request = SimpleNamespace(headers={}, client=None)
    monkeypatch.setattr(proxy_api_module, "_wait_for_first_stream_probe", wait_for_probe)
    monkeypatch.setattr(proxy_api_module, "_opportunistic_admission_denial", AsyncMock(return_value=None))

    async def send(message: Message) -> None:
        if message["type"] == failed_send:
            if failed_send == "http.response.body":
                assert message["body"] == proxy_api_module.CODEX_KEEPALIVE_FRAME.encode()
            assert lifecycle == []
            raise OSError("client disconnected")

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    response = None
    try:
        response = await proxy_api_module._stream_responses(
            cast(Any, request),
            ResponsesRequest.model_validate({"model": "gpt-5.5", "instructions": "test", "input": []}),
            cast(Any, SimpleNamespace(service=service)),
            None,
            skip_limit_enforcement=True,
            include_rate_limit_headers=False,
            native_codex_heartbeat=True,
        )
        assert isinstance(response, StreamingResponse)
        if failed_send is None:
            body = cast(AsyncGenerator[str, None], response.body_iterator)
            assert await anext(body) == proxy_api_module.CODEX_KEEPALIVE_FRAME
            await body.aclose()
        else:
            with pytest.raises(ClientDisconnect):
                await response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send)

        expected = ["pull settled", "lease released"] if pending_pull else ["lease released"]
        assert lifecycle == expected
    finally:
        if isinstance(response, StreamingResponse):
            await cast(Any, response.body_iterator).aclose()
        if probe_task is not None and not probe_task.done():
            probe_task.cancel()
            await asyncio.gather(probe_task, return_exceptions=True)
        await source.aclose()


@pytest.mark.asyncio
async def test_startup_cancellation_closes_source_even_when_first_pull_returns() -> None:
    started = asyncio.Event()
    released = asyncio.Event()

    async def stream_source() -> AsyncGenerator[str, None]:
        try:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                yield 'data: {"type":"response.created"}\n\n'
        finally:
            await asyncio.sleep(0)
            released.set()

    source = stream_source()
    probe = asyncio.create_task(proxy_api_module._probe_stream_startup_error(source, timeout_seconds=60))
    await asyncio.wait_for(started.wait(), timeout=2)
    probe.cancel()
    with pytest.raises(asyncio.CancelledError):
        await probe
    assert released.is_set()


@pytest.mark.asyncio
async def test_public_error_terminal_closes_source_without_another_pull() -> None:
    released = asyncio.Event()

    async def stream_source() -> AsyncGenerator[str, None]:
        try:
            yield 'data: {"type":"error","message":"upstream failure"}\n\n'
            pytest.fail("unexpected pull after error")
        finally:
            released.set()

    source = stream_source()
    stream = proxy_api_module._normalize_public_responses_stream(
        proxy_api_module._stream_proxy_errors_as_response_failed(source)
    )
    blocks = [block async for block in stream]
    assert "response.failed" in blocks[-1]
    assert released.is_set()


@pytest.mark.asyncio
async def test_cancellation_during_probe_close_waits_for_lease_release() -> None:
    closing = asyncio.Event()
    allow_release = asyncio.Event()
    released = asyncio.Event()

    async def stream_source() -> AsyncGenerator[str, None]:
        try:
            yield 'data: {"type":"response.created"}\n\n'
        finally:
            closing.set()
            await allow_release.wait()
            released.set()

    probe, error = await proxy_api_module._probe_stream_startup_error(stream_source())
    assert error is None
    await anext(probe)
    close = asyncio.create_task(probe.aclose())
    await asyncio.wait_for(closing.wait(), timeout=2)
    close.cancel()
    await asyncio.sleep(0)
    allow_release.set()
    with pytest.raises(asyncio.CancelledError):
        await close
    assert released.is_set()
