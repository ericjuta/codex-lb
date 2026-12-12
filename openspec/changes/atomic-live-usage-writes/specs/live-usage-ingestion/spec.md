## ADDED Requirements

### Requirement: Atomic live usage persistence
The ingestor SHALL commit all normalized windows of one live account snapshot in one transaction with the same observation time. It SHALL update deduplication state and invalidate caches only after success.

#### Scenario: Both windows succeed
- **WHEN** a live snapshot contains primary and secondary windows
- **THEN** both rows commit together and only the primary row carries credits

#### Scenario: Second insert fails
- **WHEN** the secondary insert fails after the primary insert
- **THEN** neither row persists and the same snapshot remains eligible for retry

#### Scenario: Cancellation before commit
- **WHEN** ingestion is cancelled after the first insert but before commit
- **THEN** the transaction rolls back and cancellation propagates

#### Scenario: A transient SQLite lock interrupts the transaction
- **WHEN** a live snapshot write rolls back because SQLite is busy
- **THEN** the ingestor retries all windows together within the bounded lock retry policy using the original observation time
- **AND** a successful retry invalidates caches once without a second publication
