#!/usr/bin/env bash
# Opt-in only. Run as the deploying user; sudo is restricted here to nft invocations.
set -euo pipefail
[[ $# == 2 && $2 == codex-lb-direct ]] || exit 2
bridge=br-58c7228df007
table=codex_lb_874
owner=${CODEX_LB_ROLLOUT_ID:?missing rollout ID}
[[ $owner =~ ^[a-f0-9-]{36}$ ]] || exit 2
nft() { sudo -n /usr/sbin/nft "$@"; }
case "$1" in
  divert)
    network=$(docker network inspect codex-lb-net -f '{{.Driver}} {{.Id}}')
    [[ $network == 'bridge 58c7228df007f09db81526f28718105b48da88e080539d8f932c0299e7608567' ]]
    [[ -d /sys/class/net/$bridge/bridge ]]
    addr=$(docker inspect -f '{{if eq (len .NetworkSettings.Networks) 1}}{{(index .NetworkSettings.Networks "codex-lb-net").IPAddress}}{{end}}' "$2")
    [[ -n $addr ]]
    verify() {
      python3 - "$addr" "$1" <<'PY'
import socket, sys
for port in (2455,):
    try:
        with socket.create_connection((sys.argv[1], port), 0.8):
            if sys.argv[2] != 'open':
                raise SystemExit(f'{port} not diverted')
    except TimeoutError:
        if sys.argv[2] != 'blocked':
            raise
PY
    }
    verify open
    nft -f - <<RULES
create table bridge $table { comment "$owner"; }
add chain bridge $table gate { type filter hook postrouting priority 0; policy accept; }
add rule bridge $table gate meta obrname "$bridge" tcp dport { 2455, 3455-3462 } tcp flags & (syn | ack) == syn counter drop
RULES
    verify blocked
    nft list chain bridge "$table" gate | grep -Eq 'counter packets [1-9][0-9]* bytes [0-9]+ drop'
    ;;
  resume)
    tables=$(nft list tables)
    if grep -Fxq "table bridge $table" <<<"$tables"; then
      nft list table bridge "$table" | grep -Fq "comment \"$owner\"" || exit 1
      nft delete table bridge "$table"
    fi
    curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:2455/health/ready >/dev/null
    ;;
  *) exit 2 ;;
esac
