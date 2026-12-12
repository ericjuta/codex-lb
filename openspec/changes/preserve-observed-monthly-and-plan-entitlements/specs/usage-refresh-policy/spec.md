## ADDED Requirements

### Requirement: Current monthly quota evidence is independent of credit estimates

Polling and live ingestion MUST classify a primary window of 40,320 through 46,080 minutes inclusive as monthly only when the secondary is absent or has zero duration. Account summaries, routing pressure and background recovery MUST honor current observed monthly usage even without a monthly capacity estimate. They MUST retain the existing free monthly ledger preference, advisory routing policy and post-block safeguards.

#### Scenario: Paid monthly-only quota
- **WHEN** Team reports a 43,800-minute primary at 96% used with a zero-duration secondary
- **THEN** the account exposes 4% monthly remaining with the observed duration and reset, no primary or secondary usage and no monthly credit estimate

#### Scenario: Ordinary windows are retained
- **WHEN** the primary duration is outside the range or a secondary has positive or unknown duration
- **THEN** the windows are not converted to monthly-only

#### Scenario: Monthly quota replaces old short-window evidence
- **WHEN** a monthly-only observation arrives more than five seconds after the last primary observation
- **THEN** that old primary no longer supplies usage pressure or recovery evidence
- **AND** current monthly exhaustion cannot be cleared by that primary observation

#### Scenario: An exhausted monthly snapshot cannot prove recovery
- **WHEN** a blocked account reports exhausted, unexpired monthly usage and no spendable credit override
- **THEN** reconciliation MUST NOT restore it on the strength of a healthy primary within the same five-second capture margin or credits from a replaced window
- **AND** usable credits on the monthly observation itself still permit quota recovery

#### Scenario: New quota after plan change
- **WHEN** an account without estimated monthly capacity has a non-monthly primary or secondary more than five seconds newer than its monthly row
- **THEN** that monthly row no longer controls presentation, routing or reconciliation
- **AND** a zero-duration placeholder alone does not supersede it

#### Scenario: Dashboard and usage totals follow the current windows
- **WHEN** the account summary selects monthly usage
- **THEN** dashboard overview and usage summaries and windows MUST exclude that account’s primary and secondary observations before weekly normalization
- **AND** depletion and weekly pace MUST NOT load those histories for that account

#### Scenario: Ordinary windows resume after monthly usage
- **WHEN** a qualifying ordinary observation supersedes monthly usage after the five-second margin
- **THEN** summaries MUST exclude the replaced monthly observation and include current ordinary windows
- **AND** projections MUST use the resumed windows without samples from before the monthly transition

#### Scenario: Ordinary windows straddle the capture margin
- **WHEN** Pro Max reports primary and secondary usage five and six seconds after a monthly observation, in either order
- **THEN** current usage MUST include both ordinary windows and exclude the monthly observation
- **AND** projection history MUST include only samples more than five seconds after the monthly observation

### Requirement: Business Pro Lite and Pro Max remain distinct plans

Account and rate-limit handling MUST recognize `self_serve_business_prolite` and `promax` case-insensitively, preserve their canonical identifiers and display them as Business Pro Lite and Pro Max respectively.

#### Scenario: Business Pro Lite refresh
- **WHEN** an eligible workspace-less account reports `self_serve_business_prolite`
- **THEN** its quota and distinct paid plan are recorded without assigning estimated credits or inheriting personal Pro or Pro Lite entitlements
- **AND** the bootstrap catalog explicitly allows GPT-5.4 but does not extend GPT-5.6 access to this plan

#### Scenario: Pro Max accounting and routing
- **WHEN** a `promax` account contributes to account and aggregate credit estimates or capacity-aware routing
- **THEN** it uses Pro capacity of 1,500 primary and 50,400 secondary credits
- **AND** it is eligible for Pro-gated models while retaining its own plan identity
