## Context

Compact validation and affinity lookup can fail before the service enters its settlement handlers.

## Goals / Non-Goals

Keep local cleanup until handoff. Signal an unclaimed forwarded override to the origin. Leave direct compact requests unchanged.

## Decisions

Use the existing one-shot stream reservation holder. The service takes the reservation at the protected block. The route takes only an unclaimed remainder in its finally block. Removing that block would leak quota on early failures.

## Risks / Trade-offs

The handoff must stay inside the protected region. Count calls on both sides of this boundary to detect regressions.
