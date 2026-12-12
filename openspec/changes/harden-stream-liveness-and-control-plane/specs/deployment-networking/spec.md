## ADDED Requirements

### Requirement: Drain requires local peer and local resolved client
Internal drain start, stop and status MUST require both the captured socket peer and resolved client to be loopback. Missing peer capture MUST fail closed before side effects.

#### Scenario: Only one address is local
- **WHEN** exactly one of the captured and resolved addresses is loopback
- **THEN** drain controls return HTTP 403 without reading or changing drain state
