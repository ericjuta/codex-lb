## 1. Stream ownership
- [x] 1.1 Cascade close through Responses wrappers and HTTP bridge bypass.
- [x] 1.2 Settle outstanding startup pulls and close the source on ASGI exit.
- [x] 1.3 Verify disconnect, cancellation and normal terminal behavior and validate specs.

## 2. Local Responses settlement
- [x] 2.1 Track transfer to direct retry, bridge submission and forwarding. Release only unassigned local reservations.
- [x] 2.2 Close recovery iterators and verify counted settlement under error, disconnect and cancellation.
- [x] 2.3 Release unassigned forwarded overrides on stream close after HTTP 200. Verify settlement counts and limit the decline marker to verified forwards rejected before adoption.
- [x] 2.4 Guard collected Responses reservations. Count origin releases on decline and during receiver finalization.
- [x] 2.5 Preserve application errors and mark rejections only before the receiver adopts the forwarded reservation.
- [x] 2.6 Limit the decline marker requirement to verified forwards that carry a reservation.
- [x] 2.7 Finish the collected-path release when the request is cancelled during it (review #825).
