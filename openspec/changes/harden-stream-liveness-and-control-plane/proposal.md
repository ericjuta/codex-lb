## Why

A failed source read can busy-loop as SSE heartbeats. Forwarded addresses are not socket identities, Unicode TOTP digits can raise during comparison, and the metrics listener changes process logging while the account status gauge goes unset.

## What Changes

- Distinguish idle from failed reads and close owned streams on disconnect.
- Bind trusted dashboard identity and drain controls to captured peers, and reject malformed TOTP input.
- Keep existing logging and publish full account status counts on routing refresh.

## Impact

Responses streaming, admin authentication, internal drain and Prometheus metrics. No migration or new operator setting.
