#!/usr/bin/env python3
import os
import signal
import sys

from pid_of import iter_processes, matches


def parse_signal(value):
    name = value.upper()
    if name.isdigit():
        return int(name)
    if not name.startswith("SIG"):
        name = f"SIG{name}"
    return getattr(signal, name)


def main():
    if len(sys.argv) not in (2, 3):
        print("usage: signal_service.py SERVICE [SIGNAL]", file=sys.stderr)
        return 2

    service_name = sys.argv[1]
    signum = parse_signal(sys.argv[2] if len(sys.argv) == 3 else "TERM")
    pids = [pid for pid, parts in iter_processes() if matches(parts, service_name)]
    if not pids:
        print(f"no process found for service {service_name}", file=sys.stderr)
        return 1

    for pid in pids:
        os.kill(pid, signum)
        print(f"sent {signal.Signals(signum).name} to {service_name} pid {pid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

