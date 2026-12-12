## Why

A multi-item delta can look self-contained. Dropping its anchor can silently erase earlier turns.

## What Changes

Require proof of full context before replay without a WebSocket anchor. Persist coverage with the existing snapshot.

## Impact

Direct WebSocket and HTTP retries that use WebSocket continuity. No database migration.
