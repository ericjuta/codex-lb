Anchor a relative reset at observation: a 10s hint followed by 7s of settlement leaves 3s, not 10s. Expired hints must not start fallback cooldowns. Health persistence is best-effort only after publication; cancellation still propagates.

## Fork boundaries

- Adapted upstream 23fec6832, fdfafcdb9 and 460886421. The fork has no separate accepted-output-free replay path. Do not enable one. An eligible pre-created, unanchored bridge request can reconnect immediately; explicit anchors and required file owners keep their existing restrictions. The original account and model travel with a deferred penalty even if the session changes accounts.
- The final upstream streaming change preserves a numeric absolute reset, not an override to bridge fail-closed `stream_incomplete` responses. Do not expose masked owner failures. Keep the original error code and message when rendering exhausted streaming attempts.
- Ordinary health exceptions after a terminal are logged with traceback; cancellation is not an ordinary exception. Pending penalties require confirmed settlement or release. Preserve the existing fallback for invalid or missing hints and retain fractional deadlines until the persisted integer is computed.
