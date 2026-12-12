## Why
#874: Forced replacement can disconnect streams and leave usage reservations open. A single health request cannot establish worker quiescence.

## What Changes
Require external diversion, per-process drain and TCP evidence before graceful replacement. Retain the previous container and verify the replacement before restoring traffic.

## Impact
Breaking change for direct update.sh operators. No API or schema change.
