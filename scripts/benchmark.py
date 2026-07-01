#!/usr/bin/env python3
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

MANAGERS = ("runit", "supervisord")


def docker(args, check=True):
    result = subprocess.run(
        ["docker", *args],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            "docker {args} failed with exit code {code}\nstdout:\n{out}\nstderr:\n{err}".format(
                args=" ".join(args),
                code=result.returncode,
                out=result.stdout,
                err=result.stderr,
            )
        )
    return result


def remove_container(name):
    docker(["rm", "-f", name], check=False)


def image_size_bytes(image):
    output = docker(["image", "inspect", image, "--format", "{{.Size}}"]).stdout.strip()
    return int(output)


def wait_ready(name, timeout_seconds=20):
    deadline = time.perf_counter() + timeout_seconds
    while time.perf_counter() < deadline:
        result = docker(["exec", name, "python3", "/app/bin/healthcheck.py"], check=False)
        if result.returncode == 0:
            return
        time.sleep(0.05)
    logs = docker(["logs", name], check=False).stdout
    raise TimeoutError(f"{name} did not become ready\n{logs}")


def pid_of(name, service):
    result = docker(["exec", name, "python3", "/app/bin/pid_of.py", service], check=False)
    if result.returncode != 0:
        return None
    return int(result.stdout.strip().splitlines()[0])


def proc_summary(name):
    output = docker(["exec", name, "python3", "/app/bin/proc_summary.py", "--json"]).stdout
    return json.loads(output)


SIZE_RE = re.compile(r"^(?P<value>[0-9.]+)\s*(?P<unit>[A-Za-z]+)$")
SIZE_UNITS = {
    "B": 1,
    "KB": 1000,
    "MB": 1000**2,
    "GB": 1000**3,
    "KIB": 1024,
    "MIB": 1024**2,
    "GIB": 1024**3,
}


def parse_size(value):
    match = SIZE_RE.match(value.strip())
    if not match:
        raise ValueError(f"cannot parse size: {value}")
    unit = match.group("unit").upper()
    return float(match.group("value")) * SIZE_UNITS[unit]


def docker_stats_memory_bytes(name):
    output = docker(["stats", "--no-stream", "--format", "{{.MemUsage}}", name]).stdout.strip()
    used = output.split("/", 1)[0].strip()
    return parse_size(used)


def measure_restart(name, service="worker", timeout_seconds=15):
    before = pid_of(name, service)
    if before is None:
        raise RuntimeError(f"could not find initial pid for {service}")

    started = time.perf_counter()
    docker(["exec", name, "python3", "/app/bin/signal_service.py", service, "TERM"])
    deadline = started + timeout_seconds
    while time.perf_counter() < deadline:
        after = pid_of(name, service)
        if after is not None and after != before:
            return (time.perf_counter() - started) * 1000.0
        time.sleep(0.025)

    raise TimeoutError(f"{service} did not restart in {timeout_seconds}s")


def measure_iteration(manager, image, iteration):
    name = f"use-runit-bench-{manager}"
    remove_container(name)

    started = time.perf_counter()
    docker(["run", "-d", "--name", name, image])
    try:
        wait_ready(name)
        start_ms = (time.perf_counter() - started) * 1000.0

        time.sleep(0.5)
        stats_mem = docker_stats_memory_bytes(name)
        summary = proc_summary(name)
        restart_ms = measure_restart(name)

        stop_started = time.perf_counter()
        docker(["stop", "-t", "10", name])
        stop_ms = (time.perf_counter() - stop_started) * 1000.0

        return {
            "iteration": iteration,
            "start_ms": start_ms,
            "docker_stats_memory_bytes": stats_mem,
            "proc_total_rss_kb": summary["total_rss_kb"],
            "process_count": summary["process_count"],
            "restart_ms": restart_ms,
            "stop_ms": stop_ms,
        }
    finally:
        remove_container(name)


def summarize(values):
    if not values:
        return {"avg": None, "stdev": None}
    return {
        "avg": statistics.mean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
    }


def summarize_manager(image, rows):
    return {
        "image_size_bytes": image_size_bytes(image),
        "start_ms": summarize([row["start_ms"] for row in rows]),
        "docker_stats_memory_bytes": summarize([row["docker_stats_memory_bytes"] for row in rows]),
        "proc_total_rss_kb": summarize([row["proc_total_rss_kb"] for row in rows]),
        "process_count": summarize([row["process_count"] for row in rows]),
        "restart_ms": summarize([row["restart_ms"] for row in rows]),
        "stop_ms": summarize([row["stop_ms"] for row in rows]),
    }


def mib(bytes_value):
    return bytes_value / 1024 / 1024


def print_table(results):
    headers = [
        "manager",
        "image MiB",
        "start ms",
        "cgroup MiB",
        "proc RSS MiB",
        "proc count",
        "restart ms",
        "stop ms",
    ]
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join("---" for _ in headers) + " |")
    for manager in MANAGERS:
        summary = results["summary"][manager]
        row = [
            manager,
            f"{mib(summary['image_size_bytes']):.1f}",
            f"{summary['start_ms']['avg']:.1f}",
            f"{mib(summary['docker_stats_memory_bytes']['avg']):.1f}",
            f"{summary['proc_total_rss_kb']['avg'] / 1024:.1f}",
            f"{summary['process_count']['avg']:.1f}",
            f"{summary['restart_ms']['avg']:.1f}",
            f"{summary['stop_ms']['avg']:.1f}",
        ]
        print("| " + " | ".join(row) + " |")


def build_images(image_prefix):
    docker(["build", "-t", f"{image_prefix}:runit", "-f", "docker/runit/Dockerfile", "."])
    docker(["build", "-t", f"{image_prefix}:supervisord", "-f", "docker/supervisord/Dockerfile", "."])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--image-prefix", default=os.environ.get("IMAGE_PREFIX", "use-runit"))
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--output", default="benchmarks/latest.json")
    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations must be >= 1")

    if args.build:
        build_images(args.image_prefix)

    results = {
        "metadata": {
            "iterations": args.iterations,
            "image_prefix": args.image_prefix,
            "created_at_unix": time.time(),
        },
        "raw": {},
        "summary": {},
    }

    for manager in MANAGERS:
        image = f"{args.image_prefix}:{manager}"
        rows = []
        print(f"benchmarking {manager} ({image})", file=sys.stderr)
        for iteration in range(1, args.iterations + 1):
            rows.append(measure_iteration(manager, image, iteration))
        results["raw"][manager] = rows
        results["summary"][manager] = summarize_manager(image, rows)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")

    print_table(results)
    print(f"\nWrote raw results to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
