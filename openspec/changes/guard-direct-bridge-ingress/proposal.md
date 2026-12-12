## Why
Worker drains do not block WebSocket upgrades from new direct connections.

## What Changes
Add an opt-in host bridge admission hook, not enabled by default.

## Impact
Linux nftables; only the dedicated codex-lb bridge and inference listeners. Existing connections must still drain.
