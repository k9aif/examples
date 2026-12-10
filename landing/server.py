# SPDX-License-Identifier: Apache-2.0
"""examples.k9x.ai landing page: the list of examples. Standard library only.

GET /          the page (static/index.html)
GET /static/*  its files
GET /health    {"status": "ok"}

Each example is its own container behind its own path (/openai, /docling-granite, ...): the Cloudflare tunnel
sends only the bare root and /static here. Links on the page are relative, so it also works at / on a laptop.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = (Path(__file__).resolve().parent / "static").resolve()


class Handler(BaseHTTPRequestHandler):
    server_version = "k9x-examples"

    def _send(self, code: int, body: bytes, ctype: str, cache: str = "no-cache") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path == "/health":
            return self._send(200, json.dumps({"status": "ok"}).encode(), "application/json")
        if path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/static/"):
            f = (STATIC / path[len("/static/"):]).resolve()
            if f.is_file() and STATIC in f.parents:                 # no ../ outside static/
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                return self._send(200, f.read_bytes(), ctype, "public, max-age=3600")
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    do_HEAD = do_GET

    def log_message(self, fmt: str, *args) -> None:
        pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8124)
    a = ap.parse_args()
    print(f"examples landing page on http://{a.host}:{a.port}", flush=True)
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
