## Why

Separate commits can leave a new primary window paired with stale secondary data.

## What Changes

Use the existing account snapshot transaction for live ingestion. Test rollback and retry.

## Impact

Only live usage persistence changes. No schema or API changes.
