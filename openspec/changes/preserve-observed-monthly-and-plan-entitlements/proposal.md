## Why

A Team account can report 96% of a 43,800-minute quota used without a known credit allowance. Dropping it loses routing and recovery evidence; keeping it after an upgrade can mask current limits. `promax` and `self_serve_business_prolite` also need distinct plan identities.

## What Changes

- Apply the same monthly selection to dashboard totals, usage windows and projection inputs before weekly normalization.
- Adapt `bdf5f9805` to the fork's advisory quota routing and persisted cooldown rules. Share current monthly evidence selection across summaries, routing and reconciliation. Leave warm-up and paid refresh suppression capacity-gated.
- Adapt `9649ec705` and `2d06b49ef` for plan recognition, explicit bootstrap eligibility, Pro Max credit estimates and readable plan labels. Preserve existing GPT-5.6 and GPT-6 entitlement sets. No schema, billing, telemetry, or health policy change.
