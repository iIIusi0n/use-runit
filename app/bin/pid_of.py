#!/usr/bin/env python3
import os
import sys


def iter_processes():
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                raw = handle.read().rstrip(b"\0")
        except OSError:
            continue
        if not raw:
            continue
        yield pid, [part.decode(errors="replace") for part in raw.split(b"\0")]


def matches(parts, service_name):
    if "/app/process.py" not in parts:
        return False
    for index, part in enumerate(parts[:-1]):
        if part == "--name" and parts[index + 1] == service_name:
            return True
    return False


def main():
    if len(sys.argv) != 2:
        print("usage: pid_of.py SERVICE", file=sys.stderr)
        return 2

    pids = [str(pid) for pid, parts in iter_processes() if matches(parts, sys.argv[1])]
    if not pids:
        return 1
    print("\n".join(pids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

