## ADDED Requirements

### Requirement: Enforced reasoning covers conversation updates
The proxy MUST reject any explicit configuration_update reasoning effort conflicting with the enforced key effort before reservation or dispatch. Accepted items MUST remain unchanged.

#### Scenario: Earlier conflict
- **WHEN** a low-only key receives updates selecting high then low
- **THEN** the proxy returns 403 reasoning_effort_not_allowed

### Requirement: Encrypted output selection
Responses MUST forward output.encrypted_content in include without relaxing validation for unknown entries.

#### Scenario: Combined includes
- **WHEN** both output and reasoning encrypted content are requested
- **THEN** both selectors reach upstream in order

### Requirement: JSON mode retains instruction messages
For ordinary json_object requests the adapter MUST retain system and developer messages mentioning JSON (case-insensitive substring) in input as developer messages, preserving position and content.

#### Scenario: User does not mention JSON
- **WHEN** only the system message mentions JSON
- **THEN** that message remains in input as developer without modifying user text
