## ADDED Requirements

### Requirement: Trust dashboard proxy identity only from the captured peer
The dashboard MUST check the captured socket peer against configured proxy networks before retaining or accepting trusted identity headers. It MUST NOT substitute a forwarded address when capture is absent.

#### Scenario: Client address is not the peer
- **WHEN** the resolved client is in a trusted network but the captured peer is not
- **THEN** the identity header is stripped and grants no authenticated session

### Requirement: TOTP uses ASCII digits
Dashboard TOTP verification MUST reject non-ASCII digit codes as invalid without raising an internal error. Existing ASCII separators remain supported.

#### Scenario: Non-ASCII code submitted
- **WHEN** a TOTP code contains full-width digits
- **THEN** verification fails without modifying the session
