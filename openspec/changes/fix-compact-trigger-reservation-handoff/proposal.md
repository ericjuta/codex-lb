## Why

The Responses trigger route releases local quota even after compact settlement. The database can hide this extra call because settlement is idempotent.

## What Changes

Decline forwarded overrides on early rejection. Transfer ownership once at the start of protected compact processing. Count settlement calls in route tests, including failures before transfer.

## Capabilities

### Modified Capabilities
- `api-keys`: Specify cleanup ownership for local compaction triggers.

## Impact

Changes the Responses route and compact service. No wire or schema changes.
