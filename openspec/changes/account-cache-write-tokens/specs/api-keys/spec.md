## ADDED Requirements

### Requirement: Cache-write accounting
Request logs and API-key reservations SHALL preserve reported cache writes separately from reads and leave absent counts null. Settlement SHALL charge writes within remaining input once at the applicable write rate or effective input rate, truncating only the combined microdollars.

#### Scenario: Mixed input
- **WHEN** ten input tokens include four reads and three writes
- **THEN** only three tokens are billed as ordinary input and token quotas count ten input tokens

#### Scenario: Long priority request with a write-only price override
- **WHEN** the card has a long priority write price but no long priority input/output pair
- **THEN** writes use the long priority write price and ordinary tokens retain their existing rates

#### Scenario: Replay and readback
- **WHEN** a previously settled reservation is finalized again
- **THEN** neither token nor cost limits advance again and the log includes write cost in non-read input

#### Scenario: Database rollback
- **WHEN** a database with historical logs is upgraded, downgraded and upgraded again
- **THEN** both nullable write columns are recreated without inferred counts and persisted costs survive unchanged

#### Scenario: Astra 6.3 standard cache writes
- **WHEN** a standard short-context GPT-6.3 Astra response reports cache writes
- **THEN** those writes cost $10 per million instead of the $8 ordinary input rate
