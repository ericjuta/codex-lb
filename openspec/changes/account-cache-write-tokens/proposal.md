## Why
Cache writes can have distinct prices. Charging them as ordinary input misstates spend.

## What Changes
Persist nullable write counts on logs and reservations and share pricing with settlement.

## Impact
Proxy, background writers, API keys and database. Downgrade discards write counts, not settled costs.
