## ADDED Requirements

### Requirement: Dedicated bridge diversion
The operator hook MUST block new TCP connections to the public and worker ports on the dedicated Docker bridge without severing existing sessions or blocking database access. It MUST verify diversion before success and check readiness after resume.

#### Scenario: Existing stream during cutover
- **WHEN** the operator diverts ingress
- **THEN** a new connection cannot open while an established stream can finish and database traffic continues
