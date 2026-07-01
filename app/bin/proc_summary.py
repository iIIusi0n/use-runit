#!/usr/bin/env python3
import argparse
import json
import os


def read_status_value(pid, key):
    try:
        with open(f"/proc/{pid}/status", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(f"{key}:"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        return ""
    return ""


def process_rows():
    rows = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                raw = handle.read().rstrip(b"\0")
        except OSError:
            continue
        command = " ".join(part.decode(errors="replace") for part in raw.split(b"\0")) if raw else ""
        if not command:
            command = f"[{read_status_value(entry, 'Name')}]"
        rss_raw = read_status_value(entry, "VmRSS")
        rss_kb = int(rss_raw.split()[0]) if rss_raw.endswith("kB") else 0
        rows.append(
            {
                "pid": int(entry),
                "ppid": int(read_status_value(entry, "PPid") or 0),
                "rss_kb": rss_kb,
                "command": command,
            }
        )
    return sorted(rows, key=lambda row: row["pid"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rows = process_rows()
    summary = {
        "process_count": len(rows),
        "total_rss_kb": sum(row["rss_kb"] for row in rows),
        "processes": rows,
    }
    if args.json:
        print(json.dumps(summary, sort_keys=True))
        return 0

    print(f"process_count={summary['process_count']} total_rss_kb={summary['total_rss_kb']}")
    for row in rows:
        print(f"{row['pid']:>5} {row['ppid']:>5} {row['rss_kb']:>8} KiB  {row['command']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

