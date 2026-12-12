## Local verification

190 passed in the following focused run, including both bridge routes with fake upstream sockets and database-backed owner/reset assertions. No live upstream requests.

```bash
.venv/bin/pytest -q tests/unit/test_proxy_{utils,http_bridge}.py tests/unit/test_load_balancer.py tests/unit/test_defer_cancellation_shield_leak.py tests/integration/test_{http_responses_bridge,proxy_transient_retry,proxy_responses}.py -k 'deferred_quota_reset or keyed_retry_health or websocket_event_upstream_error or health_failure_keeps_one_terminal or health_write_failure_keeps_one_terminal or response_failed_event_from_upstream_error or post_refresh or keyed_owner_rewrite or precreated or owner_quota or usage_limit or quota_error or account_health or ordered_settlement or websocket_reservation or deferred_health or file_backed_verified_anchor or handle_quota_exceeded or handle_rate_limit or settle or health_write or defer_cancellation' --tb=short
```

Checked the following files (only health-related hunks in shared files). Ruff lint, formatting, ty and diff whitespace checks passed.

```bash
files=(app/core/{balancer/logic,openai/chat_responses}.py app/modules/proxy/helpers.py app/modules/proxy/_service/{api_key_usage,support,websocket/{helpers,mixin},http_bridge/upstream_events,streaming/retry}.py tests/unit/test_proxy_{utils,http_bridge}.py tests/integration/test_{proxy_responses,proxy_transient_retry,http_responses_bridge}.py)
.venv/bin/ruff check --output-format concise "${files[@]}"
.venv/bin/ruff format --check "${files[@]}"
.venv/bin/ty check --output-format concise "${files[@]}"
git diff --check -- "${files[@]}"
```

Strict OpenSpec validation passed for this change and the 39 existing specifications. Keep the delta available for integrated review with the sibling proxy changes before archiving.
