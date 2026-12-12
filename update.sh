#!/usr/bin/env bash
set -euo pipefail

container_name="${CODEX_LB_CONTAINER_NAME:-codex-lb-direct}"
image_name="${CODEX_LB_IMAGE_NAME:-codex-lb-server}"
volume_name="${CODEX_LB_VOLUME_NAME:-codex-lb-data}"
env_file="${CODEX_LB_ENV_FILE:-.env.local}"

# The hook must finish diversion before returning, and keep it in effect
# until resume. Never substitute a health check or an acknowledgement flag.
hook=${CODEX_LB_INGRESS_HOOK:-}
drain_timeout=${CODEX_LB_DRAIN_TIMEOUT:-300}
ready_timeout=${CODEX_LB_READY_TIMEOUT:-120}
probe_file="$(dirname "$0")/scripts/direct_rollout_probe.py"
fail() { echo "update: $*" >&2; exit 1; }
[[ $hook = /* && -f $hook && -x $hook ]] || fail 'Set CODEX_LB_INGRESS_HOOK to an absolute executable path'
for seconds in "$drain_timeout" "$ready_timeout"; do
  [[ $seconds =~ ^[1-9][0-9]{0,4}$ ]] || fail 'Timeouts must be positive whole seconds (max 99999)'
done
[[ -r $probe_file && -r $env_file ]] || fail 'Missing probe or environment file'
[[ ${CODEX_LB_DIRECT_UVICORN_WORKERS:-8} == 8 ]] || fail 'This rollout requires eight workers'
exec 9>"$(git rev-parse --git-path direct-rollout.lock)"
flock -n 9 || fail 'Another direct rollout holds the lock'
git_sha=$(git rev-parse HEAD)
changes=$(git status --porcelain)
[[ -z $changes ]] || fail 'Build from a clean checkout'

snapshot() {
  docker container inspect --format '{{.Id}} {{.Image}} {{.State.Running}} {{.State.StartedAt}} {{.RestartCount}}' "$1"
}
original=$(snapshot "$container_name")
read -r old_id old_image running _ restarts <<<"$original"
[[ $running == true && $restarts =~ ^[0-9]+$ && $old_image == sha256:* ]] || fail 'Expected a running direct container'
backup="${container_name}-rollback-${old_id:0:12}"
echo "Previous: $original; rollback name: $backup"
docker container inspect --format \
  'Revision={{index .Config.Labels "org.opencontainers.image.revision"}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}unknown{{end}}' \
  "$old_id"

read_env_value() {
  local key="$1"
  if [ ! -f "${env_file}" ]; then
    return 0
  fi
  awk -F= -v key="${key}" '$1 == key { sub(/^[^=]*=/, ""); print; exit }' "${env_file}"
}

network_args=()
network_name="${CODEX_LB_DOCKER_NETWORK:-$(read_env_value CODEX_LB_DOCKER_NETWORK)}"
if [ -n "${network_name}" ]; then
  docker network inspect "${network_name}" >/dev/null 2>&1 || docker network create "${network_name}" >/dev/null
  network_args=(--network "${network_name}")
fi

metrics_args=()
metrics_enabled="${CODEX_LB_METRICS_ENABLED:-$(read_env_value CODEX_LB_METRICS_ENABLED)}"
metrics_port="${CODEX_LB_METRICS_PORT:-$(read_env_value CODEX_LB_METRICS_PORT)}"
case "${metrics_enabled}" in
  true|TRUE|1|yes|YES)
    metrics_args=(-p "127.0.0.1:${metrics_port:-9090}:${metrics_port:-9090}")
    ;;
esac

probe() {
  local result
  result=$(timeout "$(( $3 + 5 ))" docker exec -i "$1" python - "$2" "$3" < "$probe_file") || return 1
  [[ $result == "$2 OK" ]]
}

# A finite docker stop timeout escalates to SIGKILL. Never do that here.
graceful_stop() {
  docker stop --signal SIGTERM --timeout -1 "$1" >/dev/null
}

ingress() {
  timeout 60 "$hook" "$1" "$container_name" 9>&-
}

candidate=''
phase=build
rollback() {
  local restored checked
  if [[ -n $candidate ]]; then
    graceful_stop "$candidate" || return 1
    docker rm "$candidate" || return 1
  fi
  if [[ $phase == renamed ]]; then
    docker rename "$old_id" "$container_name" || return 1
  fi
  restored=$(snapshot "$container_name") || return 1
  # A failed stop may have left the original process running and draining.
  if [[ $restored == "$original" ]]; then
    probe "$old_id" undo 35 || return 1
  else
    docker start "$old_id" || return 1
    restored=$(snapshot "$container_name") || return 1
  fi
  [[ $restored == "$old_id $old_image true "* ]] || return 1
  probe "$old_id" ready "$ready_timeout" || return 1
  checked=$(snapshot "$container_name") || return 1
  [[ $checked == "$restored" ]] || return 1
  echo "Restored $old_image" >&2
}

cleanup() {
  local status=$?
  trap - EXIT
  trap '' INT TERM HUP
  rm -f "$iidfile" || :
  case $phase in
    build) exit "$status" ;;
    draining)
      probe "$old_id" undo 35 || echo 'CRITICAL: drain undo incomplete; check all eight workers' >&2 ;;
    stopping|renamed)
      echo "Cutover failed; recovering $old_id ($old_image)" >&2
      rollback || fail 'Rollback unverified; ingress still diverted. Recover manually.' ;;
  esac
  ingress resume || fail 'Ingress resume failed; retry manually'
  exit "$status"
}

iidfile=$(mktemp)
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
# Build without moving the serving tag. The old container pins its image.
docker build --pull --build-arg CODEX_LB_GIT_SHA="${git_sha}" --iidfile "$iidfile" .
new_image=$(cat "$iidfile")
[[ $new_image == sha256:* ]] || fail 'Missing candidate image ID'
changes=$(git status --porcelain)
head_after_build=$(git rev-parse HEAD)
[[ -z $changes && $head_after_build == "$git_sha" ]] || fail 'Checkout changed during build'
revision_format='{{index .Config.Labels "org.opencontainers.image.revision"}}'
revision=$(docker image inspect --format "$revision_format" "$new_image")
[[ $revision == "$git_sha" ]] || fail 'Wrong build revision'
docker run --rm "$new_image" python -m app.db.migrate check-policy
docker volume create "${volume_name}" >/dev/null
current=$(snapshot "$container_name")
[[ $current == "$original" ]] || fail 'Serving container changed during build'
export CODEX_LB_ROLLOUT_ID="$(cat /proc/sys/kernel/random/uuid)"
phase=diverting
ingress divert
phase=draining
probe "$old_id" drain "$drain_timeout" || fail 'Cannot confirm quiescence'
current=$(snapshot "$container_name")
[[ $current == "$original" ]] || fail 'Serving container changed during drain'
phase=stopping
graceful_stop "$old_id"
docker rename "$old_id" "$backup"
phase=renamed
# Host resource caps (m7i.2xlarge / shared agent host). Override via env.
memory_limit="${CODEX_LB_MEMORY_LIMIT:-6g}"
cpus_limit="${CODEX_LB_CPUS_LIMIT:-6.0}"
pids_limit="${CODEX_LB_PIDS_LIMIT:-8192}"

candidate=$(docker create --name "${container_name}" \
  --hostname "${container_name}" \
  --restart unless-stopped \
  --memory "${memory_limit}" --memory-swap "${memory_limit}" \
  --cpus "${cpus_limit}" --pids-limit "${pids_limit}" \
  "${network_args[@]}" \
  --env-file "${env_file}" \
  -e CODEX_LB_UVICORN_WORKERS=8 \
  -p 127.0.0.1:2455:2455 \
  -p 127.0.0.1:1455:1455 \
  "${metrics_args[@]}" \
  -v "${volume_name}":/var/lib/codex-lb \
  "$new_image")
[[ -n $candidate ]] || fail 'Missing candidate container ID'
docker start "$candidate"
before=$(snapshot "$container_name")
[[ $before == "$candidate $new_image true "*" 0" ]] || fail 'Unexpected replacement identity or restart'
revision=$(docker container inspect --format "$revision_format" "$candidate")
[[ $revision == "$git_sha" ]] || fail 'Unexpected running revision'
probe "$candidate" ready "$ready_timeout" || fail 'Replacement not ready'
after=$(snapshot "$container_name")
[[ $after == "$before" ]] || fail 'Replacement changed during verification'
docker tag "$new_image" "$image_name"
phase=verified
echo "Verified $git_sha: $after; retained $backup ($old_image)"
