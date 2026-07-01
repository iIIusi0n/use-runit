#!/usr/bin/env bash
set -euo pipefail

IMAGE_PREFIX="${IMAGE_PREFIX:-use-runit}"
MANAGERS=(runit supervisord)

cleanup() {
    for manager in "${MANAGERS[@]}"; do
        docker rm -f "use-runit-smoke-${manager}" >/dev/null 2>&1 || true
    done
}

wait_ready() {
    local name="$1"
    local deadline=$((SECONDS + 20))
    until docker exec "${name}" python3 /app/bin/healthcheck.py >/dev/null 2>&1; do
        if (( SECONDS >= deadline )); then
            docker logs "${name}" >&2 || true
            echo "container ${name} did not become ready" >&2
            return 1
        fi
        sleep 0.25
    done
}

first_pid() {
    docker exec "$1" python3 /app/bin/pid_of.py "$2" | sed -n '1p'
}

trap cleanup EXIT
cleanup

for manager in "${MANAGERS[@]}"; do
    image="${IMAGE_PREFIX}:${manager}"
    name="use-runit-smoke-${manager}"

    echo "== ${manager}: start =="
    docker run -d --name "${name}" "${image}" >/dev/null
    wait_ready "${name}"
    docker exec "${name}" python3 /app/bin/healthcheck.py

    before="$(first_pid "${name}" worker)"
    docker exec "${name}" python3 /app/bin/signal_service.py worker TERM

    deadline=$((SECONDS + 15))
    after=""
    until [[ -n "${after}" && "${after}" != "${before}" ]]; do
        if (( SECONDS >= deadline )); then
            docker logs "${name}" >&2 || true
            echo "worker did not restart in ${name}" >&2
            exit 1
        fi
        after="$(first_pid "${name}" worker || true)"
        sleep 0.1
    done

    echo "worker restarted: ${before} -> ${after}"
    docker exec "${name}" python3 /app/bin/proc_summary.py
    docker stop -t 10 "${name}" >/dev/null
    docker rm "${name}" >/dev/null
    echo
done
