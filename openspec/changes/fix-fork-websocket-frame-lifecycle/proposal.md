## Why
Pretty-printed frames, message-size closes and loss of idle Codex context can cause hangs or unsafe retries.

## What Changes
Decode whole JSON frames, treat close 1009 as a terminal client error, and notify idle Codex clients to reconnect after context loss.
