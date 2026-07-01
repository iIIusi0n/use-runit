#!/usr/bin/env python3
import argparse
import json
import os
import signal
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

stop_requested = False


def emit(service, event, **fields):
    message = {
        "event": event,
        "service": service,
        "pid": os.getpid(),
        "time": round(time.time(), 3),
    }
    message.update(fields)
    print(json.dumps(message, sort_keys=True), flush=True)


def install_signal_handlers(service):
    def handle(signum, _frame):
        global stop_requested
        stop_requested = True
        try:
            signal_name = signal.Signals(signum).name
        except ValueError:
            signal_name = str(signum)
        emit(service, "signal", signal=signal_name)

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)


def make_handler(service, started_at):
    class Handler(BaseHTTPRequestHandler):
        server_version = "use-runit-demo/1.0"

        def do_GET(self):
            if self.path in ("/", "/health"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                payload = {
                    "status": "ok",
                    "service": service,
                    "pid": os.getpid(),
                    "uptime_seconds": round(time.time() - started_at, 3),
                }
                self.wfile.write(json.dumps(payload, sort_keys=True).encode())
                self.wfile.write(b"\n")
                return

            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"not_found"}\n')

        def log_message(self, fmt, *args):
            emit(service, "http_access", client=self.client_address[0], message=fmt % args)

    return Handler


def run_http(service, port):
    started_at = time.time()
    httpd = HTTPServer(("0.0.0.0", port), make_handler(service, started_at))
    httpd.timeout = 0.5
    emit(service, "ready", kind="http", port=port)
    while not stop_requested:
        httpd.handle_request()
    httpd.server_close()
    emit(service, "exit", uptime_seconds=round(time.time() - started_at, 3))


def run_loop(service, interval, busy_ms):
    started_at = time.time()
    emit(service, "ready", kind="loop", interval_seconds=interval, busy_ms=busy_ms)
    counter = 0
    next_heartbeat = time.time()
    while not stop_requested:
        now = time.time()
        if busy_ms > 0:
            until = now + (busy_ms / 1000.0)
            while time.time() < until:
                pass

        if now >= next_heartbeat:
            counter += 1
            emit(service, "heartbeat", counter=counter, uptime_seconds=round(now - started_at, 3))
            next_heartbeat = now + interval

        time.sleep(0.05)
    emit(service, "exit", uptime_seconds=round(time.time() - started_at, 3))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--kind", choices=("http", "loop"), required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--busy-ms", type=float, default=0.0)
    args = parser.parse_args()

    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    install_signal_handlers(args.name)

    if args.kind == "http":
        run_http(args.name, args.port)
    else:
        run_loop(args.name, args.interval, args.busy_ms)


if __name__ == "__main__":
    main()

