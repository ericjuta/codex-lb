## Why

Avoid terminal-only answer bursts when no reasoning replay candidate exists.

## What Changes

Stream leading WebSocket assistant messages and messages beyond the continuation limit. Keep tool calls and speculative reasoning rounds buffered. Never replay committed output.

## Impact

WebSocket continuation only. No HTTP or billing change.
