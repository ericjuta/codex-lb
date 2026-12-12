# Direct update runbook (#874)

Use a clean, CI-approved checkout at the repository root and an independent operator session. This replaces an existing Linux Docker deployment only. It requires Bash, GNU timeout, flock, a Docker CLI with `stop --signal` and unlimited timeout support, Python in both images, readable TCP and TCP6 proc tables and the existing eight-worker bridge topology. The candidate uses eight workers. Keep the same volume, database, instance naming and network settings. Confirm migration compatibility and take a backup first.

## Operator-owned ingress control

Set `CODEX_LB_INGRESS_HOOK` in the invoking environment to an absolute path to a trusted executable outside the service. There is no default. The script passes two arguments:

- `divert CONTAINER_NAME`: block or reroute all new ingress, including alternate paths, direct clients and WebSocket upgrades. Let existing connections finish. Verify the diversion before returning zero. Keep it in effect across container replacement until resume.
- `resume CONTAINER_NAME`: restore and verify routing. Make this safe to repeat, including after partial or failed diversion. Exit nonzero on failure.

Both calls have a 60-second timeout. The updater trusts the hook's exit status. A no-op hook or automatic expiry defeats safety. Socket and worker samples are not an atomic admission barrier. Serialize changes across hosts and checkouts; the local lock covers one checkout only.

## Failure and recovery

`CODEX_LB_DRAIN_TIMEOUT` defaults to 300 seconds. The updater includes idle bridge sessions and cleanup tasks in the drain gate. Long-lived connections or sessions can therefore prevent deployment. On failure it attempts drain stop and status on all workers, reports incomplete undo, and calls resume. Check the worker states manually on any undo error. `CODEX_LB_READY_TIMEOUT` defaults to 120 seconds per startup. Both settings take positive whole seconds up to 99999. Readiness must converge to eight distinct worker IDs with one fingerprint and a matching public member.

Docker stop waits indefinitely for SIGTERM shutdown. Do not force removal. If cutover fails, the updater tries to restart the exact previous container and verifies readiness before resume. If recovery cannot be verified, keep traffic diverted. Inspect the logged container IDs and backup name, resolve the failure, verify readiness and then run the hook's resume action manually. A host crash or uncatchable signal can also require manual recovery. A failed resume does not trigger another replacement. Retain the stopped backup and its pinned image until rollback is no longer needed. Container recovery does not undo database migrations.

After rollout, check external routing and streaming and non-streaming Responses. Readiness does not prove inference, bridge forwarding or billing settlement. Review logs including stderr and compare reservation status against the exact UTC container start boundary.

## Optional single-host hook

`scripts/direct_bridge_ingress.sh` is pinned to the current codex-lb-net ID. Review and install an operator-owned copy outside the checkout. Requires noninteractive sudo for nft; never grant general nft access to untrusted users. Verify the workers remain loopback-only, host and Tailscale reach the container via that bridge, no alternate interfaces exist and no other service uses those ports on the bridge. New TCP opens stall during diversion. Do not restart Docker, modify networking or reload the firewall during rollout. The rule is not reboot-persistent.

For manual recovery inspect `sudo nft list table bridge codex_lb_874`. The table comment identifies the rollout. Only after verifying the correct container, readiness, ring and absence of a competing rollout, pass the comment as CODEX_LB_ROLLOUT_ID to the trusted hook with `resume codex-lb-direct`. Recheck both local and remote access. A failed readiness check after rule deletion does not restore the barrier.

Isolated Linux bridge and veth test: the exact rule dropped three test opens (2455, 3455, 3462), preserved a prior echo connection, allowed 5432 and admitted 2455 after removal. This does not prove live Docker/Tailscale routing.
