from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any, cast

import pytest
from starlette.requests import ClientDisconnect
from starlette.responses import StreamingResponse

from app.core.utils.sse import SSE_KEEPALIVE_FRAME, inject_sse_keepalives

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


@pytest.mark.parametrize("after_heartbeat", [False, True])
async def test_keepalive_propagates_source_timeout(after_heartbeat: bool) -> None:
    """Propagate source timeouts both immediately and between heartbeat reads."""
    release = asyncio.Event()
    failed = asyncio.Event()
    closed = asyncio.Event()
    failure = TimeoutError("provider budget expired")

    async def source() -> AsyncIterator[str]:
        """Deliver output, then fail with the original provider timeout."""
        try:
            yield "data: first\n\n"
            if after_heartbeat:
                await release.wait()
            raise failure
        finally:
            failed.set()
            closed.set()

    stream = inject_sse_keepalives(source(), 0.01 if after_heartbeat else 30)
    try:
        assert await anext(stream) == "data: first\n\n"
        if after_heartbeat:
            assert await anext(stream) == SSE_KEEPALIVE_FRAME
            release.set()
            await failed.wait()
        with pytest.raises(TimeoutError) as caught:
            await anext(stream)
        assert caught.value is failure
        assert closed.is_set()
    finally:
        await cast(AsyncGenerator[str, None], stream).aclose()


@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_streaming_response_does_not_flood_heartbeats_after_source_timeout(spec_version: str) -> None:
    """Stop the ASGI response instead of substituting heartbeats for failure."""
    bodies: list[bytes] = []
    closed = asyncio.Event()

    async def source() -> AsyncIterator[str]:
        """Close after the first output when the provider times out."""
        try:
            yield "data: first\n\n"
            raise TimeoutError("provider budget expired")
        finally:
            closed.set()

    async def send(message: Any) -> None:
        """Record response bodies and bound any erroneous heartbeat flood."""
        if message["type"] == "http.response.body":
            bodies.append(message["body"])
            # A finite assertion catches the pre-fix busy loop without hanging
            # this test's event loop or depending on an in-loop timeout.
            assert len(bodies) <= 3, "source timeout became an endless heartbeat stream"

    async def receive() -> Any:
        """Keep the client connected until the response finishes."""
        await asyncio.Event().wait()

    response = StreamingResponse(inject_sse_keepalives(source(), 30), media_type="text/event-stream")
    # ASGI 2.4 interprets OSError (including TimeoutError) as a disconnect.
    expected = ClientDisconnect if spec_version == "2.4" else TimeoutError
    with pytest.raises(expected):
        await response({"type": "http", "asgi": {"spec_version": spec_version}}, receive, send)
    assert bodies == [b"data: first\n\n"]
    assert closed.is_set()


@pytest.mark.parametrize("interval", [0, 30])
async def test_keepalive_closes_source_on_early_exit(interval: float) -> None:
    closed = asyncio.Event()

    async def source() -> AsyncIterator[str]:
        try:
            yield "data: first\n\n"
            await asyncio.Event().wait()
        finally:
            closed.set()

    owned = source()
    stream = inject_sse_keepalives(owned, interval)
    assert await anext(stream) == "data: first\n\n"
    await cast(AsyncGenerator[str, None], stream).aclose()
    assert closed.is_set()


@pytest.mark.parametrize("outcome", ["chunk", "eof", "error"])
async def test_settled_result_wins_idle_timer_race(monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    failure = RuntimeError("source failed")

    async def source() -> AsyncIterator[str]:
        if outcome == "error":
            raise failure
        if outcome == "chunk":
            yield "data: raced\n\n"

    async def idle_expiry(task: asyncio.Task[str], *, timeout: float) -> str:
        await asyncio.wait({task})
        raise TimeoutError("idle timer")

    monkeypatch.setattr("app.core.utils.sse.wait_on_shared_future", idle_expiry)
    stream = inject_sse_keepalives(source(), 5)
    if outcome == "error":
        with pytest.raises(RuntimeError) as caught:
            await anext(stream)
        assert caught.value is failure
    else:
        assert [chunk async for chunk in stream] == (["data: raced\n\n"] if outcome == "chunk" else [])


async def test_close_during_idle_cancels_and_joins_the_read() -> None:
    closed = asyncio.Event()

    async def source() -> AsyncIterator[str]:
        try:
            await asyncio.Event().wait()
            yield "never"
        finally:
            await asyncio.sleep(0)
            closed.set()

    stream = inject_sse_keepalives(source(), 0.01)
    assert await anext(stream) == SSE_KEEPALIVE_FRAME
    await cast(AsyncGenerator[str, None], stream).aclose()
    assert closed.is_set()


@pytest.mark.parametrize("mode", ["disabled", "after-chunk", "pending-read"])
async def test_cancelled_close_still_finishes_source_cleanup(mode: str) -> None:
    releasing = asyncio.Event()
    resume = asyncio.Event()
    released = asyncio.Event()

    async def source() -> AsyncIterator[str]:
        try:
            if mode != "pending-read":
                yield "data: first\n\n"
            await asyncio.Event().wait()
            yield "data: never\n\n"
        finally:
            releasing.set()
            await resume.wait()
            released.set()

    interval = {"disabled": 0, "after-chunk": 30, "pending-read": 0.01}[mode]
    stream = inject_sse_keepalives(source(), interval)
    expected = SSE_KEEPALIVE_FRAME if mode == "pending-read" else "data: first\n\n"
    assert await anext(stream) == expected
    closing = asyncio.create_task(cast(AsyncGenerator[str, None], stream).aclose())
    await asyncio.wait_for(releasing.wait(), 1)
    closing.cancel()
    await asyncio.sleep(0)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(closing, 1)
    assert released.is_set()
