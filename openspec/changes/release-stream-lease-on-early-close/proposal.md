## Why
Stopping a Responses stream at a yield can strand an account stream lease. Cancellation before routing can leave a usage reservation open. After routing, error handling and disconnect cleanup can both try to release the same reservation.

## What Changes
Close the inner iterator at each Responses consumer boundary, including the startup probe and HTTP bridge bypass. Track local reservations through routing and recovery. Release only unassigned reservations on exit. Preserve public wire events and retry policy.

## Impact
Proxy admission control, Responses streaming API and bridge stream wrappers. An internal bridge response can indicate rejection before adoption. No schema or configuration changes.
