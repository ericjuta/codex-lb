# direct-rollout Specification

## Purpose
Protect client connections and bridge work during direct Docker updates and keep a verified recovery path.

## Requirements

### Requirement: Prove quiescence before replacement
The direct updater SHALL require a successful external diversion hook and use in-container Python on each loopback port 3455 through 3462 to start and confirm drain. It MUST observe no public TCP clients on 2455 (including WebSockets), in-flight requests or bridge activity before stopping the running container.

#### Scenario: Missing diversion
- **WHEN** no hook is configured
- **THEN** the updater exits before building or draining

#### Scenario: Incomplete drain
- **WHEN** diversion or a worker probe fails, evidence is incomplete, or work persists to the deadline
- **THEN** the updater leaves the old container running, reverses attempted drain on all workers and calls resume after attempted diversion

### Requirement: Recoverable replacement
The updater SHALL preserve the previous image and container, never force termination, and verify the replacement revision, eight workers and public readiness before resuming ingress.

#### Scenario: Verification fails
- **WHEN** the replacement cannot start or pass verification
- **THEN** the updater attempts graceful rollback and resumes only after a verified recovery

#### Scenario: Successful update
- **WHEN** all verification checks pass
- **THEN** the updater restores ingress and reports success only if resume succeeds

### Requirement: Consistent bridge ring
The updater SHALL verify eight distinct member instance IDs on one eight-member ring with a common nonempty fingerprint. Public readiness MUST report a member of that same ring. This applies to both replacement and recovery.

#### Scenario: Inconsistent readiness
- **WHEN** all ports return HTTP 200 but worker IDs repeat or ring views disagree until the deadline
- **THEN** the updater rejects that container as not ready
