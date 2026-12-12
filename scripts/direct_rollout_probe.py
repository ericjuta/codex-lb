"""Stream over docker exec -i to run inside either revision, without dependencies."""

import json
import signal
import sys
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import TypedDict

WORKERS = range(3455, 3463)
PUBLIC = 2455
COUNTERS = (
    "in_flight",
    "http_bridge_live_sessions",
    "http_bridge_pending_or_queued_requests",
    "http_bridge_pending_unknown_sessions",
    "http_bridge_inflight_session_creates",
    "http_bridge_stale_inflight_session_creates",
    "http_bridge_background_cleanup_tasks",
)


class Ring(TypedDict):
    ring_size: int
    is_member: bool
    ring_fingerprint: str
    instance_id: str
    error: str | None


class Response(TypedDict):
    status: str
    checks: dict[str, str]
    bridge_ring: Ring | None


def request(port: int, path: str, method: str = "GET") -> Response:
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request(method, path)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"{port} {path}: HTTP {response.status}")
        data: Response = json.loads(response.read())
        if data["status"] != "ok" or not isinstance(data["checks"], dict):
            raise ValueError(f"{port} {path}: invalid response")
        return data
    finally:
        conn.close()


def public_clients() -> int:
    # A WebSocket is not counted by the HTTP in-flight middleware. Check both
    # address families in the container namespace, not the host's docker-proxy.
    clients = listeners = 0
    for table in ("tcp", "tcp6"):
        with Path("/proc/net", table).open() as stream:
            if next(stream).split()[1:4] not in (
                ["local_address", "rem_address", "st"],
                ["local_address", "remote_address", "st"],
            ):
                raise ValueError(f"invalid {table} header")
            for row in stream:
                _, local, _, state, *_ = row.split()
                port = int(local.split(":")[1], 16)
                if port == 3463 and state == "0A":
                    raise ValueError("unexpected ninth worker listener")
                if port == PUBLIC:
                    if state == "0A":  # LISTEN
                        listeners += 1
                    elif state != "06":  # TIME_WAIT has no live client
                        clients += 1
    if not listeners:
        raise ValueError("missing public listener")
    return clients


def busy(port: int) -> list[str]:
    checks = request(port, "/internal/drain/status")["checks"]
    if "http_bridge_activity_error" in checks or any(checks[k] != "true" for k in ("draining", "bridge_drain_active")):
        raise ValueError(f"{port}: drain not confirmed or bridge snapshot unavailable")
    blockers = []
    for key in COUNTERS:
        value = checks[key]
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
            raise ValueError(f"{port}: invalid {key}")
        if int(value):
            blockers.append(key)
    for key in ("http_bridge_active", "http_bridge_restart_blocking"):
        if checks[key] not in ("true", "false"):
            raise ValueError(f"{port}: invalid {key}")
        if checks[key] == "true":
            blockers.append(key)
    return blockers


def drain() -> None:
    for port in WORKERS:
        if request(port, "/internal/drain/start", "POST")["checks"]["draining"] != "ok":
            raise ValueError(f"{port}: drain refused")
    while True:
        blockers = {port: reasons for port in WORKERS if (reasons := busy(port))}
        clients = public_clients()
        if not blockers and not clients:
            return
        print(f"Waiting: public clients={clients}, worker blockers={blockers}", file=sys.stderr)
        time.sleep(1)


def check_resumed(port: int) -> None:
    checks = request(port, "/internal/drain/status")["checks"]
    if checks["draining"] != "false" or checks["bridge_drain_active"] != "false":
        raise ValueError(f"{port}: still draining")


def undo() -> None:
    failed = []
    for port in WORKERS:
        try:
            if request(port, "/internal/drain/stop", "POST")["checks"]["draining"] != "false":
                failed.append(port)
        except Exception:
            failed.append(port)
    for port in WORKERS:
        try:
            check_resumed(port)
        except Exception:
            failed.append(port)
    if failed:
        raise ValueError(f"could not undo drain on {failed}")


def member(port: int) -> tuple[str, str]:
    response = request(port, "/health/ready")
    ring = response["bridge_ring"]
    if (
        response["checks"]["database"] != "ok"
        or not ring
        or ring.get("error") is not None
        or ring["ring_size"] != len(WORKERS)
        or ring["is_member"] is not True
    ):
        raise ValueError(f"{port}: not ready on an eight-member ring")
    identity, fingerprint = ring["instance_id"], ring["ring_fingerprint"]
    if not all(isinstance(value, str) and value.strip() for value in (identity, fingerprint)):
        raise ValueError(f"{port}: missing ring identity")
    return identity, fingerprint


def ready() -> None:
    while True:
        try:
            for port in WORKERS:
                check_resumed(port)
            members = [member(worker) for worker in WORKERS]
            if len({identity for identity, _ in members}) != len(WORKERS):
                raise ValueError("duplicate worker identities")
            if len({fingerprint for _, fingerprint in members}) != 1 or member(PUBLIC) not in members:
                raise ValueError("inconsistent bridge ring")
            public_clients()  # also require the expected listener topology
            return
        except (OSError, HTTPException, ValueError) as exc:
            print(f"Waiting for readiness: {exc}", file=sys.stderr)
            time.sleep(1)


if __name__ == "__main__":
    action, timeout = sys.argv[1:]
    signal.signal(signal.SIGALRM, lambda *_: sys.exit(f"{action} timed out"))
    signal.alarm(int(timeout))
    {"drain": drain, "undo": undo, "ready": ready}[action]()
    print(f"{action} OK")
