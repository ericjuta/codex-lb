import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# Never forward a command to a real daemon. Exercise the exact script passed
# via stdin, replacing just its loopback HTTP and procfs dependencies.
DOCKER = r"""#!/bin/bash
set -eu
echo "$*" >> trace
case "$1" in
 build) echo sha256:new > "${@: -2:1}" ;;
 image) echo revision ;;
 container)
   if [[ "$4" == *revision* ]]; then
     if [[ $CASE == revision ]]; then echo wrong; else echo revision; fi
   elif [[ -f restored ]]; then echo 'oldcid sha256:old true restored 0'
   elif [[ -f stopped ]]; then echo 'oldcid sha256:old false yesterday 2'
   elif [[ -f replaced ]]; then echo 'newcid sha256:new true today 0'
   else echo 'oldcid sha256:old true yesterday 2'; fi ;;
 run) [[ $CASE != policy ]] ;;
 volume|tag|rename) : ;;
 exec)
   [[ $2 == -i && $4 == python && $5 == - ]]
   if [[ $CASE == exec && $6 == drain ]]; then exit 1; fi
   exec "$PY" harness.py "$3" "$6" "$7" ;;
 stop) [[ $CASE != stop ]]; [[ $* == "stop --signal SIGTERM --timeout -1 "* ]]; touch stopped ;;
 create) [[ $CASE != create ]]; echo newcid ;;
 start)
   if [[ $2 == newcid ]]; then rm -f stopped; touch replaced; else
     rm -f replaced; if [[ $CASE != stop ]]; then touch restored; fi; fi ;;
 rm) [[ $2 == newcid ]] ;;
 *) exit 12 ;;
esac
"""

HARNESS = r"""
import http.client, io, json, os, pathlib, sys
from unittest.mock import patch
cid = sys.argv.pop(1)
case = os.environ['CASE']
class Connection:
    def __init__(self, host, port, timeout):
        assert host == '127.0.0.1' and timeout > 0
        self.port = port
    def request(self, method, path):
        self.path = path
        with open('trace', 'a') as log:
            print(cid, self.port, method, path, file=log)
    def getresponse(self):
        self.status = 200
        if self.port == 3455 and self.path.endswith('stop') and case == 'undo': self.status = 500
        if self.port == 3458 and self.path.endswith('start') and case == 'partial': self.status = 403
        if self.path.endswith('ready') and (case == 'both' or (cid == 'newcid' and
            ((case == 'worker' and self.port == 3462) or (case == 'public' and self.port == 2455)))):
            self.status = 503
        return self
    def read(self):
        draining = 'true' if sys.argv[1] == 'drain' else 'false'
        checks = dict.fromkeys(COUNTERS, '0')
        checks.update(database='ok', draining=draining, bridge_drain_active=draining,
                      http_bridge_active='false', http_bridge_restart_blocking='false')
        if self.path.endswith('start'): checks['draining'] = 'ok'
        if self.path.endswith('status') and self.port == 3462:
            if case in COUNTERS: checks[case] = '1'
            if case in ('unknown', 'undo'): del checks['in_flight']
            if case == 'invalid': checks['in_flight'] = 'n/a'
            if case == 'clears' and not pathlib.Path('busy').exists():
                pathlib.Path('busy').touch()
                checks['in_flight'] = '1'
            if case == 'error': checks['http_bridge_activity_error'] = 'Exception'
            if case == 'notdraining': checks['draining'] = 'false'
            if case == 'blocking': checks['http_bridge_restart_blocking'] = 'true'
        ring = dict(instance_id=str(3455 if self.port == 2455 else self.port), is_member=True,
                    ring_size=8, ring_fingerprint='common')
        if cid == 'newcid' and self.port == 3462:
            if case == 'duplicate': ring['instance_id'] = '3455'
            if case == 'split': ring['ring_fingerprint'] = 'different'
            if case == 'small': ring['ring_size'] = 7
            if case == 'nonmember': ring['is_member'] = False
        if cid == 'newcid' and self.port == 2455 and case == 'foreign': ring['instance_id'] = 'foreign'
        return json.dumps(dict(status='ok', checks=checks, bridge_ring=ring)).encode()
    def close(self): pass

def table(path):
    assert str(path) in ('/proc/net/tcp', '/proc/net/tcp6')
    data = 'sl local_address rem_address st\n'
    if path.name == 'tcp': data += '0: 00000000:0997 00000000:0000 0A\n1: 00000000:0997 00000000:1234 06\n'
    if case == path.name: data += '2: 00000000:0997 00000000:1234 01\n'
    if case == 'badtable': data += 'broken\n'
    return io.StringIO(data)
with patch.object(http.client, 'HTTPConnection', Connection), patch.object(pathlib.Path, 'open', table):
    exec(sys.stdin.read())
"""


def rollout(tmp_path: Path, case: str) -> str:
    for name, script in {
        "docker": DOCKER,
        "git": """#!/bin/bash
case "$*" in
  *--git-path*) echo lock ;;
  *HEAD*) echo revision ;;
  status*) exit 0 ;;
esac
""",
        "hook": """#!/bin/bash
echo "hook $*" >>trace
[[ $1 != "$CASE" ]]
""",
    }.items():
        file = tmp_path / name
        file.write_text(script)
        file.chmod(0o755)
    (tmp_path / ".env.local").touch()
    (tmp_path / "harness.py").write_text(HARNESS)
    env = {
        "PATH": f"{tmp_path}:/usr/bin:/bin",
        "PY": sys.executable,
        "CASE": case,
        "CODEX_LB_DRAIN_TIMEOUT": "4" if case == "clears" else "1",
        "CODEX_LB_READY_TIMEOUT": "1",
        "CODEX_LB_INGRESS_HOOK": str(tmp_path / "hook") if case != "missing" else "",
    }
    result = subprocess.run([ROOT / "update.sh"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=10)
    trace = (tmp_path / "trace").read_text() if (tmp_path / "trace").exists() else ""
    assert (result.returncode == 0) == (case in ("success", "clears")), (result.stderr, trace)
    assert "rm -f" not in trace and "kill " not in trace and "rm oldcid" not in trace
    return trace


def test_verified_cutover(tmp_path: Path) -> None:
    trace = rollout(tmp_path, "success")
    assert (
        trace.index("hook divert")
        < trace.index("exec -i oldcid")
        < trace.index("stop --signal")
        < trace.index("create --name")
    )
    for port in range(3455, 3463):
        assert f"oldcid {port} POST /internal/drain/start" in trace
        assert f"oldcid {port} GET /internal/drain/status" in trace
        assert f"newcid {port} GET /health/ready" in trace
    assert trace.index("newcid 2455 GET /health/ready") < trace.index("tag sha256:new") < trace.index("hook resume")
    assert "rename oldcid codex-lb-direct-rollback-oldcid" in trace


@pytest.mark.parametrize("case", ["missing", "policy", "divert"])
def test_gate(tmp_path: Path, case: str) -> None:
    trace = rollout(tmp_path, case)
    assert "exec " not in trace and "stop " not in trace
    assert ("hook resume" in trace) == (case == "divert")
    if case == "missing":
        assert not trace


@pytest.mark.parametrize(
    "case",
    [
        "exec",
        "partial",
        "error",
        "unknown",
        "invalid",
        "undo",
        "notdraining",
        "badtable",
        "tcp",
        "tcp6",
        "blocking",
        "in_flight",
        "http_bridge_pending_or_queued_requests",
        "http_bridge_pending_unknown_sessions",
        "http_bridge_inflight_session_creates",
        "http_bridge_background_cleanup_tasks",
        "http_bridge_live_sessions",
    ],
)
def test_abort_before_stop(tmp_path: Path, case: str) -> None:
    trace = rollout(tmp_path, case)
    assert "stop --" not in trace and "rename " not in trace
    for port in range(3455, 3463):
        assert trace.index(f"oldcid {port} POST /internal/drain/stop") < trace.index("hook resume")


@pytest.mark.parametrize(
    "case", ["create", "revision", "worker", "public", "both", "duplicate", "split", "small", "nonmember", "foreign"]
)
def test_rollback(tmp_path: Path, case: str) -> None:
    trace = rollout(tmp_path, case)
    if case != "create":
        assert (
            trace.index("stop --signal SIGTERM --timeout -1 newcid")
            < trace.index("rm newcid")
            < trace.index("start oldcid")
        )
    assert "rename oldcid codex-lb-direct\n" in trace and "tag sha256:new" not in trace
    if case == "both":
        assert "hook resume" not in trace
    else:
        assert trace.index("oldcid 2455 GET /health/ready") < trace.index("hook resume")


def test_resume_failure_is_not_success(tmp_path: Path) -> None:
    trace = rollout(tmp_path, "resume")
    assert "hook resume" in trace and "start oldcid" not in trace


def test_stop_failure_undo_on_original(tmp_path: Path) -> None:
    trace = rollout(tmp_path, "stop")
    assert "rename " not in trace and "create --name" not in trace
    assert trace.index("oldcid 3462 POST /internal/drain/stop") < trace.index("hook resume")


def test_waits_for_all_workers_again_after_busy_sample(tmp_path: Path) -> None:
    trace = rollout(tmp_path, "clears")
    assert trace.count("oldcid 3455 GET /internal/drain/status") == 2
    assert trace.count("oldcid 3462 GET /internal/drain/status") == 2
    assert trace.rindex("oldcid 3462 GET /internal/drain/status") < trace.index("stop --signal")
