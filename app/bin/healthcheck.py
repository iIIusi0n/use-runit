#!/usr/bin/env python3
import json
import sys
import urllib.error
import urllib.request


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/health"
    try:
        with urllib.request.urlopen(url, timeout=1.0) as response:
            payload = json.loads(response.read().decode())
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"not ready: {exc}", file=sys.stderr)
        return 1

    if payload.get("status") != "ok":
        print(f"unexpected health payload: {payload}", file=sys.stderr)
        return 1

    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

