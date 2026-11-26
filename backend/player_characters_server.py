#!/usr/bin/env python3
"""Tiny REST API in front of the te4.org player character list."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from player_characters import (
    DEFAULT_LIMIT,
    DEFAULT_TIMEOUT,
    MAX_LIMIT,
    CharacterList,
    CharactersError,
    list_characters,
)


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "tome-player-characters/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def method_not_allowed(self) -> None:
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        self.send_header("Allow", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        self.method_not_allowed()

    def do_PUT(self) -> None:  # noqa: N802
        self.method_not_allowed()

    def do_DELETE(self) -> None:  # noqa: N802
        self.method_not_allowed()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        try:
            if path == "/":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "service": "tome-player-characters",
                        "endpoints": [
                            "GET /health",
                            "GET /players/{username}/characters?limit=10",
                        ],
                    },
                )
            elif path == "/health":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "service": "tome-player-characters",
                        "uptime_s": round(time.monotonic() - self.server.started_at, 1),
                    },
                )
            elif path.startswith("/players/") and path.endswith("/characters"):
                username = unquote(path[len("/players/") : -len("/characters")])
                if not username or "/" in username:
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return

                limit_values = query.get("limit", [str(DEFAULT_LIMIT)])
                if len(limit_values) != 1:
                    raise CharactersError("limit must be specified at most once")

                listing = list_characters(
                    username,
                    limit_values[0],
                    timeout=self.server.upstream_timeout,
                )
                self.send_json(HTTPStatus.OK, self._response(listing))
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except CharactersError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except TimeoutError as exc:
            self.send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": str(exc)})
        except Exception as exc:
            self.send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})

    def _response(self, listing: CharacterList) -> dict:
        return listing.to_dict()


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    started_at: float
    upstream_timeout: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8001")))
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("UPSTREAM_TIMEOUT", str(DEFAULT_TIMEOUT))),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.timeout <= 0:
        raise SystemExit("--timeout must be greater than 0")

    server = ApiServer((args.host, args.port), ApiHandler)
    server.started_at = time.monotonic()
    server.upstream_timeout = args.timeout

    def shutdown(signum, frame):  # noqa: ARG001
        print("Shutting down ...", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(
        f"Listening on http://{args.host}:{args.port} "
        f"(limit default {DEFAULT_LIMIT}, max {MAX_LIMIT})",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
