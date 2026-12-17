#!/usr/bin/env python3
"""Static server for The Receipts Chain Space, with a process-liveness /healthz.

Serves the single page (index.html), its explicitly allowed local assets,
and GET /healthz. /healthz reports process
liveness and the SHA-256 of the page bytes this process serves. It does not
probe the dataset or any upstream: data reachability is shown on the page
itself (UNAVAILABLE when unreachable). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = (HERE / "index.html").read_bytes()
PAGE_SHA256 = hashlib.sha256(PAGE).hexdigest()
# Only the two packaged assets referenced by index.html are exposed.
# Read at startup so an incomplete container cannot report liveness.
ASSETS = {
    "/szl-holo-v2.css": (
        (HERE / "szl-holo-v2.css").read_bytes(), "text/css; charset=utf-8"
    ),
    "/szl-holo-v2.js": (
        (HERE / "szl-holo-v2.js").read_bytes(), "text/javascript; charset=utf-8"
    ),
}
STARTED = time.time()


def health_document() -> dict:
    return {
        "status": "ok",
        "service": "szl-receipts-chain",
        "scope": "PROCESS_LIVENESS",
        "page_sha256": PAGE_SHA256,
        "page_bytes": len(PAGE),
        "uptime_s": round(time.time() - STARTED, 1),
        "dataset": "SZLHOLDINGS/frontier-54-runs",
        "dataset_reachability": "NOT_CHECKED_BY_HEALTHZ",
        "honesty": ("Liveness of this static server only. Not a readiness, "
                    "data-freshness or verification claim."),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "szl-receipts-chain"
    sys_version = ""

    def _send(self, code: int, body: bytes, ctype: str, head: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if ctype.startswith("application/json"):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _route(self, head: bool) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8", head)
        elif path in ASSETS:
            body, ctype = ASSETS[path]
            self._send(200, body, ctype, head)
        elif path == "/healthz":
            body = json.dumps(health_document()).encode()
            self._send(200, body, "application/json", head)
        else:
            self._send(404, b"File not found", "text/plain; charset=utf-8", head)

    def do_GET(self) -> None:  # noqa: N802
        self._route(head=False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._route(head=True)

    def log_message(self, fmt, *args):  # quiet access log
        return


def main() -> None:
    port = int(os.environ.get("PORT", "7860"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
