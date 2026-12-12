## ADDED Requirements

### Requirement: Local compact trigger reservation ownership
The Responses route MUST release a local compaction trigger reservation only if the compact service has not taken ownership.

#### Scenario: Failure before handoff
- **WHEN** compact validation fails before the service takes ownership
- **THEN** the route releases the reservation exactly once

#### Scenario: Service releases quota
- **WHEN** compact processing fails after handoff without billable usage
- **THEN** the service releases the reservation once and the route does not retry release

#### Scenario: Service records usage
- **WHEN** compact processing finalizes billable usage
- **THEN** the route does not attempt release

#### Scenario: Forwarded compact rejection
- **WHEN** a verified forwarded trigger with a reservation raises NotImplementedError, AppError or ProxyResponseError before adoption
- **THEN** the route MUST decline ownership to the origin without releasing the override
- **AND** after handoff only the compact service settles it

#### Scenario: Transient settlement failures
- **WHEN** both initial settlement and fallback release fail for a compact trigger
- **THEN** the service makes one last release attempt while retaining the settlement error
- **AND** the route does not release the adopted reservation
