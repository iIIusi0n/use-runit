#!/bin/sh
set -eu

SERVICES_DIR="${SERVICES_DIR:-/etc/service}"
STOP_TIMEOUT="${STOP_TIMEOUT:-7}"

echo "runit-entrypoint: starting runsvdir for ${SERVICES_DIR}" >&2
runsvdir -P "${SERVICES_DIR}" &
runsvdir_pid="$!"

shutdown() {
    trap - TERM INT
    echo "runit-entrypoint: stopping services" >&2

    if command -v sv >/dev/null 2>&1; then
        sv -w "${STOP_TIMEOUT}" down "${SERVICES_DIR}"/* || sv -w 1 force-stop "${SERVICES_DIR}"/* || true
        sv exit "${SERVICES_DIR}"/* || true
    fi

    kill -TERM "${runsvdir_pid}" 2>/dev/null || true
    wait "${runsvdir_pid}" 2>/dev/null || true
    echo "runit-entrypoint: stopped" >&2
    exit 0
}

trap shutdown TERM INT

wait "${runsvdir_pid}"
exit "$?"

