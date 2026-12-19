## ADDED Requirements

### Requirement: Backoff fallback sees budget-filtered accounts and model cooldowns

The proxy account selector MUST treat accounts excluded by the drain budget filter as hard-blocked for the backoff fallback decision. An account in an active model-scoped cooldown MUST join the error-backoff fallback pool, and its cooldown expiry MUST participate in fallback ordering. When the remaining budget-safe pool contains only backed-off accounts and another account is hard-blocked or budget-excluded, selection MUST probe the backed-off account instead of returning "No available accounts". When backoff fallback is disabled, selection MUST still return a retry hint from the hard-blocked or cooling state when one is known.

#### Scenario: One backed-off account and one over-budget account

- **GIVEN** a drain routing strategy selects from one account in model error backoff
- **AND** the other serving account is over the primary budget threshold and excluded by the budget filter
- **WHEN** selection runs with backoff fallback enabled
- **THEN** selection probes the backed-off account instead of returning "No available accounts"

#### Scenario: Model-cooldown account is a fallback candidate

- **GIVEN** one account is in an active model cooldown and another is in model error backoff
- **WHEN** no account is otherwise available
- **THEN** the backoff fallback selects the candidate with the earliest recovery
- **AND** the model cooldown expiry is included in that comparison
