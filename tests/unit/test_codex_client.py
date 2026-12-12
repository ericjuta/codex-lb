from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from typing import Any, cast

import aiohttp
import pytest
from aiohttp.client_reqrep import ConnectionKey
from python_socks import ProxyType

from app.core.clients import codex as codex_module
from app.core.clients.codex import (
    CodexClient,
    CodexTransportError,
    create_codex_session,
    require_route_or_direct_egress_opt_in,
)
from app.core.clients.http import _reset_shared_ssl_context, _shared_ssl_context
from app.core.upstream_proxy import ResolvedProxyEndpoint, ResolvedUpstreamRoute
from tests.unit._proxy_test_helpers import runtime_basic_auth_url

pytestmark = pytest.mark.unit

_ROUTE_PROXY_BASIC_TOKEN = "Basic " + base64.b64encode(b"u:p").decode("latin1")


def _assert_credentialed_proxy_call(call: dict[str, Any]) -> None:
    assert call["proxy"] == "http://proxy.test:8080"
    assert call["proxy_headers"] == {"Proxy-Authorization": _ROUTE_PROXY_BASIC_TOKEN}


def _assert_credential_free_proxy_call(call: dict[str, Any], proxy_url: str) -> None:
    assert call["proxy"] == proxy_url
    assert "proxy_headers" not in call


@dataclass
class _Response:
    status_code: int = 200
    content: bytes = b'{"ok": true}'
    headers: dict[str, str] | None = None

    def json(self) -> dict[str, bool]:
        return {"ok": True}


class _Session:
    def __init__(self, *, fail_first: bool = False, fail_all: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_first = fail_first
        self.fail_all = fail_all

    async def request(self, method: str, url: str, **kwargs: Any) -> _Response:
        self.calls.append({"method": method, "url": url, **kwargs})
        if self.fail_all:
            raise OSError("proxy " + runtime_basic_auth_url("u", "p", "proxy.test:8080") + " failed")
        if self.fail_first and len(self.calls) == 1:
            raise OSError("proxy failed before response")
        return _Response(headers={"content-type": "application/json"})

    async def ws_connect(self, url: str, **kwargs: Any) -> object:
        self.calls.append({"url": url, **kwargs})
        return object()


class _HandshakeFailure(Exception):
    status = 426


class _WsFailSession:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def ws_connect(self, url: str, **kwargs: Any) -> object:
        self.calls.append({"url": url, **kwargs})
        raise _HandshakeFailure("Upgrade Required")


class _WsContext:
    def __init__(self) -> None:
        self.websocket = object()
        self.exited = False

    async def __aenter__(self) -> object:
        return self.websocket

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.exited = True


class _SocksWsSession:
    latest: "_SocksWsSession | None" = None

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.calls: list[dict[str, Any]] = []
        self.context = _WsContext()
        self.closed = False
        _SocksWsSession.latest = self

    def ws_connect(self, url: str, **kwargs: Any) -> _WsContext:
        self.calls.append({"url": url, **kwargs})
        return self.context

    async def close(self) -> None:
        self.closed = True


class _SocksConnector:
    calls: list[dict[str, Any]] = []

    def __init__(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


@pytest.fixture
def route() -> ResolvedUpstreamRoute:
    return ResolvedUpstreamRoute(
        mode="account_bound",
        pool_id="pool_1",
        endpoint=ResolvedProxyEndpoint("ep_1", "http", "proxy.test", 8080, "u", "p"),
        fallbacks=(ResolvedProxyEndpoint("ep_2", "http", "proxy-two.test", 8081),),
    )


def test_create_codex_session_uses_keepalive_socket_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    keepalive_socket_factory = object()
    connector_kwargs: dict[str, Any] = {}
    session_kwargs: dict[str, Any] = {}

    class _Connector:
        def __init__(self, **kwargs: Any) -> None:
            connector_kwargs.update(kwargs)

    class _ClientSession:
        def __init__(self, **kwargs: Any) -> None:
            session_kwargs.update(kwargs)

    monkeypatch.setattr("app.core.clients.http._keepalive_socket_factory", keepalive_socket_factory)
    monkeypatch.setattr("app.core.clients.codex.aiohttp.TCPConnector", _Connector)
    monkeypatch.setattr("app.core.clients.codex.aiohttp.ClientSession", _ClientSession)

    session = create_codex_session(max_clients=7)

    assert isinstance(session, _ClientSession)
    assert connector_kwargs["limit"] == 7
    assert connector_kwargs["socket_factory"] is keepalive_socket_factory
    assert session_kwargs["connector"] is not None
    assert session_kwargs["trust_env"] is False
    assert session_kwargs["timeout"].total is None


@pytest.mark.asyncio
async def test_request_requires_route() -> None:
    client = CodexClient(_Session())
    with pytest.raises(ValueError, match="resolved upstream proxy route"):
        await client.request("GET", "https://upstream.test", route=cast(Any, None))


def test_direct_egress_requires_explicit_opt_in() -> None:
    with pytest.raises(ValueError, match="allow_direct_egress=True"):
        require_route_or_direct_egress_opt_in(
            route=None,
            allow_direct_egress=False,
            operation="test operation",
        )

    require_route_or_direct_egress_opt_in(
        route=None,
        allow_direct_egress=True,
        operation="test operation",
    )


@pytest.mark.asyncio
async def test_request_passes_resolver_proxy_and_builtin_fingerprint(route: ResolvedUpstreamRoute) -> None:
    session = _Session()
    client = CodexClient(session)

    response = await client.request("POST", "https://upstream.test", route=route, json={"x": 1})

    _assert_credentialed_proxy_call(session.calls[0])
    assert session.calls[0]["json"] == {"x": 1}
    assert response.content == b'{"ok": true}'


@pytest.mark.asyncio
async def test_streaming_request_can_opt_out_of_response_buffering(route: ResolvedUpstreamRoute) -> None:
    session = _Session()
    client = CodexClient(session)

    result = await client.request_with_route_metadata(
        "POST",
        "https://upstream.test",
        route=route,
        buffer_response=False,
        json={"x": 1},
    )

    _assert_credentialed_proxy_call(session.calls[0])
    assert "buffer_response" not in session.calls[0]
    assert isinstance(result.response, _Response)


@pytest.mark.asyncio
async def test_request_converts_legacy_files_payload_to_form_data(route: ResolvedUpstreamRoute) -> None:
    session = _Session()
    client = CodexClient(session)

    await client.request_with_route_metadata(
        "POST",
        "https://upstream.test/transcribe",
        route=route,
        files={"file": ("audio.wav", b"abc", "audio/wav")},
        data={"prompt": "summarize"},
    )

    assert "files" not in session.calls[0]
    assert isinstance(session.calls[0]["data"], aiohttp.FormData)
    _assert_credentialed_proxy_call(session.calls[0])


@pytest.mark.asyncio
@pytest.mark.parametrize("override", ["akamai", "extra_fp", "impersonate", "ja3", "proxies", "proxy", "proxy_headers"])
async def test_runtime_route_and_fingerprint_overrides_are_rejected(
    route: ResolvedUpstreamRoute,
    override: str,
) -> None:
    client = CodexClient(_Session())
    with pytest.raises(ValueError, match="controlled centrally"):
        await client.request("GET", "https://upstream.test", route=route, **{override: "bad"})


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["POST", "GET"])
async def test_credentialed_route_requires_tls_target_for_request(route: ResolvedUpstreamRoute, method: str) -> None:
    session = _Session()
    client = CodexClient(session)

    with pytest.raises(CodexTransportError, match="https/wss upstream target") as exc_info:
        await client.request(method, "http://upstream.test", route=route, json={"x": 1})

    assert session.calls == []
    assert "proxy.test" not in str(exc_info.value)
    assert exc_info.value.failure_phase == "connect"
    assert exc_info.value.retryable_same_contract is False


@pytest.mark.asyncio
async def test_credentialed_route_requires_tls_target_for_ws_connect(route: ResolvedUpstreamRoute) -> None:
    session = _Session()
    client = CodexClient(session)

    with pytest.raises(CodexTransportError, match="https/wss upstream target"):
        await client.ws_connect("ws://upstream.test", route=route)

    assert session.calls == []


@pytest.mark.asyncio
async def test_credentialed_route_requires_tls_target_for_ws_open_with_fallback(route: ResolvedUpstreamRoute) -> None:
    session = _Session()
    client = CodexClient(session)

    with pytest.raises(CodexTransportError, match="https/wss upstream target"):
        await client.open_ws_with_route_metadata("ws://upstream.test", route=route)

    assert session.calls == []


@pytest.mark.asyncio
async def test_credential_free_route_allows_plaintext_target() -> None:
    route = ResolvedUpstreamRoute(
        mode="account_bound",
        pool_id="pool_1",
        endpoint=ResolvedProxyEndpoint("ep_1", "https", "proxy.test", 8080),
    )
    session = _Session()
    client = CodexClient(session)

    await client.request("GET", "http://upstream.test", route=route)

    _assert_credential_free_proxy_call(session.calls[0], "https://proxy.test:8080")


@pytest.mark.asyncio
async def test_pre_response_failure_uses_same_pool_fallback(route: ResolvedUpstreamRoute) -> None:
    session = _Session(fail_first=True)
    client = CodexClient(session)

    result = await client.request_with_route_metadata("GET", "https://upstream.test", route=route)

    assert result.fallback_used is True
    assert result.route.endpoint_id == "ep_2"
    _assert_credentialed_proxy_call(session.calls[0])
    _assert_credential_free_proxy_call(session.calls[1], "http://proxy-two.test:8081")


@pytest.mark.asyncio
async def test_non_idempotent_request_failure_does_not_fallback(route: ResolvedUpstreamRoute) -> None:
    session = _Session(fail_first=True)
    client = CodexClient(session)

    with pytest.raises(RuntimeError) as exc_info:
        await client.request_with_route_metadata("POST", "https://upstream.test", route=route, json={"x": 1})

    assert "ep_1" in str(exc_info.value)
    assert len(session.calls) == 1
    _assert_credentialed_proxy_call(session.calls[0])


@pytest.mark.asyncio
async def test_transport_errors_do_not_expose_proxy_credentials(route: ResolvedUpstreamRoute) -> None:
    client = CodexClient(_Session(fail_all=True))

    with pytest.raises(RuntimeError) as exc_info:
        await client.request("GET", "https://upstream.test", route=route)

    message = str(exc_info.value)
    assert "ep_2" in message
    assert "OSError" in message
    assert "u:p" not in message
    assert "proxy.test:8080" not in message


@pytest.mark.asyncio
async def test_websocket_transport_error_preserves_handshake_status(route: ResolvedUpstreamRoute) -> None:
    session = _WsFailSession()
    client = CodexClient(session)

    with pytest.raises(RuntimeError) as exc_info:
        await client.open_ws_with_route_metadata("wss://upstream.test", route=route)

    assert getattr(exc_info.value, "status_code") == 426
    assert len(session.calls) == 2


@pytest.mark.asyncio
async def test_websocket_definitive_handshake_status_can_disable_route_replay(
    route: ResolvedUpstreamRoute,
) -> None:
    session = _WsFailSession()
    client = CodexClient(session)

    with pytest.raises(RuntimeError) as exc_info:
        await client.open_ws_with_route_metadata(
            "wss://upstream.test",
            route=route,
            retry_handshake_status=False,
        )

    assert getattr(exc_info.value, "status_code") == 426
    assert len(session.calls) == 1


@pytest.mark.asyncio
async def test_websocket_network_error_can_disable_route_fallback(
    route: ResolvedUpstreamRoute,
) -> None:
    class _NetworkFailSession:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def ws_connect(self, url: str, **kwargs: Any) -> object:
            self.calls.append({"url": url, **kwargs})
            raise OSError("network unavailable")

    session = _NetworkFailSession()
    client = CodexClient(session)

    with pytest.raises(RuntimeError) as exc_info:
        await client.open_ws_with_route_metadata(
            "wss://upstream.test",
            route=route,
            retry_network_errors=False,
        )

    assert getattr(exc_info.value, "status_code", None) is None
    assert getattr(exc_info.value, "retryable_same_contract") is False
    assert len(session.calls) == 1
    assert "retry_network_errors" not in session.calls[0]


@pytest.mark.asyncio
async def test_websocket_network_error_uses_route_fallback_by_default(
    route: ResolvedUpstreamRoute,
) -> None:
    class _FailFirstNetworkSession:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def ws_connect(self, url: str, **kwargs: Any) -> object:
            self.calls.append({"url": url, **kwargs})
            if len(self.calls) == 1:
                raise OSError("network unavailable")
            return object()

    session = _FailFirstNetworkSession()
    result = await CodexClient(session).open_ws_with_route_metadata(
        "wss://upstream.test",
        route=route,
    )

    assert len(session.calls) == 2
    assert result.fallback_used is True
    assert result.route.endpoint_id == "ep_2"


@pytest.mark.asyncio
async def test_websocket_awaitable_connect_failure_preserves_original_transport_error(
    route: ResolvedUpstreamRoute,
) -> None:
    connection_key = ConnectionKey("proxy.test", 8080, False, False, None, None, None)

    class _AwaitableWsContext:
        def __init__(self) -> None:
            self._connection = self._connect()
            self.exited = False

        def __await__(self) -> Any:
            return self._connection.__await__()

        async def _connect(self) -> object:
            raise aiohttp.ClientProxyConnectionError(
                connection_key,
                ConnectionRefusedError("connection refused"),
            )

        async def __aenter__(self) -> object:
            return await self._connection

        async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
            self.exited = True
            raise AssertionError("failed websocket context entry must not be exited")

    class _AwaitableFailSession:
        def __init__(self) -> None:
            self.context = _AwaitableWsContext()

        def ws_connect(self, *_args: object, **_kwargs: object) -> _AwaitableWsContext:
            return self.context

    session = _AwaitableFailSession()

    with pytest.raises(CodexTransportError) as exc_info:
        await CodexClient(session).open_ws_with_route_metadata(
            "wss://upstream.test",
            route=route,
            retry_network_errors=False,
        )

    assert str(exc_info.value) == (
        "Codex upstream websocket failed via proxy endpoint ep_1: ClientProxyConnectionError"
    )
    assert exc_info.value.status_code is None
    assert exc_info.value.failure_phase == "connect"
    assert exc_info.value.retryable_same_contract is False
    assert session.context.exited is False


@pytest.mark.asyncio
async def test_websocket_success_returns_caller_owned_entered_context(
    route: ResolvedUpstreamRoute,
) -> None:
    class _WsContextSession:
        def __init__(self) -> None:
            self.context = _WsContext()

        def ws_connect(self, *_args: object, **_kwargs: object) -> _WsContext:
            return self.context

    session = _WsContextSession()
    result = await CodexClient(session).open_ws_with_route_metadata("wss://upstream.test", route=route)

    assert result.websocket is session.context.websocket
    assert result.context is session.context

    await result.context.__aexit__(None, None, None)

    assert session.context.exited is True


@pytest.mark.asyncio
async def test_websocket_connector_error_preserves_pre_dispatch_retry_provenance(
    route: ResolvedUpstreamRoute,
) -> None:
    connection_key = ConnectionKey("upstream.test", 443, True, True, None, None, None)

    class _ConnectorFailSession:
        def ws_connect(self, *_args: object, **_kwargs: object) -> object:
            raise aiohttp.ClientConnectorError(connection_key, ConnectionRefusedError("connection refused"))

    client = CodexClient(_ConnectorFailSession())

    with pytest.raises(RuntimeError) as exc_info:
        await client.open_ws_with_route_metadata("wss://upstream.test", route=route)

    assert getattr(exc_info.value, "failure_phase") == "connect"
    assert getattr(exc_info.value, "retryable_same_contract") is True


@pytest.mark.asyncio
@pytest.mark.parametrize("scheme", ["socks5", "socks5h"])
async def test_socks_websocket_uses_proxy_connector_and_closes_session(
    monkeypatch: pytest.MonkeyPatch,
    scheme: str,
) -> None:
    route = ResolvedUpstreamRoute(
        mode="account_bound",
        pool_id="pool_1",
        endpoint=ResolvedProxyEndpoint("ep_1", scheme, "proxy.test", 1080, "u;session", "p@x:y"),
    )
    _SocksConnector.calls = []
    _SocksWsSession.latest = None
    keepalive_socket_factory = object()
    monkeypatch.setattr("app.core.clients.http._keepalive_socket_factory", keepalive_socket_factory)
    monkeypatch.setattr("app.core.clients.codex.ProxyConnector", _SocksConnector)
    monkeypatch.setattr("app.core.clients.codex.aiohttp.ClientSession", _SocksWsSession)
    client = CodexClient(_Session())

    result = await client.open_ws_with_route_metadata("wss://upstream.test", route=route, heartbeat=30)

    session = _SocksWsSession.latest
    assert session is not None
    assert _SocksConnector.calls[0]["ssl"] is not None
    assert _SocksConnector.calls[0]["socket_factory"] is keepalive_socket_factory
    assert _SocksConnector.calls[0] | {"ssl": "present", "socket_factory": "present"} == {
        "host": "proxy.test",
        "port": 1080,
        "proxy_type": ProxyType.SOCKS5,
        "username": "u;session",
        "password": "p@x:y",
        "rdns": True,
        "ssl": "present",
        "socket_factory": "present",
    }
    assert session.calls == [{"url": "wss://upstream.test", "heartbeat": 30}]
    assert "proxy" not in session.calls[0]
    assert result.websocket is session.context.websocket

    await result.context.__aexit__(None, None, None)

    assert session.context.exited is True
    assert session.closed is True


@pytest.mark.asyncio
async def test_socks_websocket_cancel_during_enter_closes_local_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    route = ResolvedUpstreamRoute(
        mode="account_bound",
        pool_id="pool_1",
        endpoint=ResolvedProxyEndpoint("ep_1", "socks5h", "proxy.test", 1080, "u", "p"),
    )
    entered = asyncio.Event()

    class _HangingWsContext:
        def __init__(self) -> None:
            self.exited = False
            self.owned = False

        async def __aenter__(self) -> object:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("hanging enter must be cancelled")

        async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
            self.exited = True

    class _HangingSocksWsSession:
        latest: "_HangingSocksWsSession | None" = None

        def __init__(self, **kwargs: Any) -> None:
            del kwargs
            self.context = _HangingWsContext()
            self.closed = 0
            _HangingSocksWsSession.latest = self

        def ws_connect(self, url: str, **kwargs: Any) -> _HangingWsContext:
            del url, kwargs
            return self.context

        async def close(self) -> None:
            self.closed += 1

    _SocksConnector.calls = []
    monkeypatch.setattr("app.core.clients.codex.ProxyConnector", _SocksConnector)
    monkeypatch.setattr("app.core.clients.codex.aiohttp.ClientSession", _HangingSocksWsSession)
    client = CodexClient(_Session())

    task = asyncio.create_task(client.open_ws_with_route_metadata("wss://upstream.test", route=route))
    await asyncio.wait_for(entered.wait(), timeout=1)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    session = _HangingSocksWsSession.latest
    assert session is not None
    assert session.closed == 1
    assert session.context.exited is False
    assert session.context.owned is False


@pytest.mark.asyncio
async def test_socks_session_owned_response_releases_before_closing_session() -> None:
    order: list[str] = []

    async def _noop() -> None:
        return None

    class _Content:
        async def iter_chunked(self, size: int):
            del size
            yield b"data: first\n\n"
            yield b"data: second\n\n"

    class _RawResponse:
        status = 200
        headers: dict[str, str] = {}
        content = _Content()

        def release(self) -> Any:
            order.append("release")
            return _noop()

    class _OwnedSession:
        async def close(self) -> None:
            order.append("session_close")

    owned = codex_module._SessionOwnedResponse(_RawResponse(), cast(Any, _OwnedSession()))

    async for _ in owned.content.iter_chunked(1024):
        break
    await owned.release()

    assert order[:2] == ["release", "session_close"]
    assert all(order[index] == "release" and order[index + 1] == "session_close" for index in range(0, len(order), 2))


@pytest.mark.asyncio
async def test_session_owned_content_closes_session_if_release_cancelled() -> None:
    closed = asyncio.Event()
    release_started = asyncio.Event()

    class _Content:
        async def iter_chunked(self, size: int):
            del size
            yield b"chunk"

    class _RawResponse:
        content = _Content()

        async def release(self) -> None:
            release_started.set()
            await asyncio.Event().wait()

    class _OwnedSession:
        async def close(self) -> None:
            closed.set()

    owned = codex_module._SessionOwnedContent(_RawResponse(), cast(Any, _OwnedSession()))
    iterator = owned.iter_chunked(1024)
    assert await iterator.__anext__() == b"chunk"
    close_task = asyncio.create_task(iterator.aclose())
    await release_started.wait()
    close_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await close_task
    assert closed.is_set()


@pytest.mark.asyncio
async def test_create_codex_session_connectors_share_one_ssl_context() -> None:
    _reset_shared_ssl_context()
    first = create_codex_session()
    second = create_codex_session()
    try:
        assert first.connector._ssl is second.connector._ssl
        assert first.connector._ssl is _shared_ssl_context()
    finally:
        await first.close()
        await second.close()
        _reset_shared_ssl_context()


@pytest.mark.asyncio
async def test_socks_proxy_connector_reuses_shared_ssl_context() -> None:
    _reset_shared_ssl_context()
    endpoint = ResolvedProxyEndpoint("ep_1", "socks5h", "proxy.test", 1080)
    connector = codex_module._socks_proxy_connector(endpoint)
    try:
        assert connector._ssl is _shared_ssl_context()
        assert connector._rdns is True
    finally:
        await connector.close()
        _reset_shared_ssl_context()


@pytest.mark.asyncio
@pytest.mark.parametrize("buffer_response", [False, True])
async def test_request_via_socks_proxy_closes_session_on_cancellation(
    monkeypatch: pytest.MonkeyPatch,
    buffer_response: bool,
) -> None:
    close_calls = 0

    class _FakeSession:
        def __init__(self, **kwargs: Any) -> None:
            pass

        async def request(self, method: str, url: str, **kwargs: Any) -> Any:
            raise asyncio.CancelledError

        async def close(self) -> None:
            nonlocal close_calls
            close_calls += 1

    monkeypatch.setattr(codex_module, "_socks_proxy_connector", lambda endpoint: object())
    monkeypatch.setattr(codex_module.aiohttp, "ClientSession", _FakeSession)

    endpoint = ResolvedProxyEndpoint("ep_1", "socks5h", "proxy.test", 1080)
    with pytest.raises(asyncio.CancelledError):
        await codex_module._request_via_socks_proxy(
            "POST",
            "https://api.example.test/responses",
            endpoint,
            buffer_response=buffer_response,
        )

    assert close_calls == 1


@pytest.mark.asyncio
async def test_request_via_socks_proxy_unbuffered_transfers_session_ownership(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_calls = 0
    raw_response = object()

    class _FakeSession:
        def __init__(self, **kwargs: Any) -> None:
            pass

        async def request(self, method: str, url: str, **kwargs: Any) -> Any:
            return raw_response

        async def close(self) -> None:
            nonlocal close_calls
            close_calls += 1

    monkeypatch.setattr(codex_module, "_socks_proxy_connector", lambda endpoint: object())
    monkeypatch.setattr(codex_module.aiohttp, "ClientSession", _FakeSession)

    endpoint = ResolvedProxyEndpoint("ep_1", "socks5h", "proxy.test", 1080)
    response = await codex_module._request_via_socks_proxy(
        "POST",
        "https://api.example.test/responses",
        endpoint,
        buffer_response=False,
    )

    assert isinstance(response, codex_module._SessionOwnedResponse)
    assert close_calls == 0


@pytest.mark.asyncio
async def test_exhausted_fallback_transport_error_carries_last_attempted_route(
    route: ResolvedUpstreamRoute,
) -> None:
    client = CodexClient(_Session(fail_all=True))

    with pytest.raises(CodexTransportError) as exc_info:
        await client.request_with_route_metadata(
            "GET",
            "https://upstream.test",
            route=route,
            buffer_response=False,
            json={"x": 1},
        )

    assert exc_info.value.route is not None
    assert exc_info.value.route.endpoint_id == "ep_2"
    assert exc_info.value.fallback_used is True


@pytest.mark.asyncio
async def test_exhausted_websocket_fallback_transport_error_carries_last_attempted_route(
    route: ResolvedUpstreamRoute,
) -> None:
    client = CodexClient(_WsFailSession())

    with pytest.raises(CodexTransportError) as exc_info:
        await client.open_ws_with_route_metadata("wss://upstream.test", route=route)

    assert exc_info.value.route is not None
    assert exc_info.value.route.endpoint_id == "ep_2"
    assert exc_info.value.fallback_used is True
