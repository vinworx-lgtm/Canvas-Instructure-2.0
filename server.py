#!/usr/bin/env python3
"""CanvasInstructure2.0.com relay.

Serves the static pages and relays Canvas API calls, because Canvas sends no
CORS headers and the browser therefore cannot call it directly.

    python3 server.py        # then open http://localhost:8080

Routes
    GET /api/health          -> {"ok": true, "service": "canvas-new proxy"}
    *   /canvas-api/<path>   -> <X-Canvas-Base><path>, Authorization passed through
    *   anything else        -> static file from this folder (index-2.html at /)
"""

import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8080"))
DEFAULT_BASE = "https://fisd.instructure.com"
PROXY_PREFIX = "/canvas-api"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "canvas-new-proxy"

    # ---- helpers -------------------------------------------------------
    def send_body(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status, payload):
        self.send_body(status, json.dumps(payload).encode("utf-8"),
                       "application/json; charset=utf-8")

    # ---- routes --------------------------------------------------------
    def do_GET(self):
        self.route()

    def do_HEAD(self):
        self.route()

    def do_POST(self):
        self.route()

    def do_PUT(self):
        self.route()

    def do_DELETE(self):
        self.route()

    def route(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            self.send_json(200, {"ok": True, "service": "canvas-new proxy"})
        elif path == PROXY_PREFIX or path.startswith(PROXY_PREFIX + "/"):
            self.proxy(path[len(PROXY_PREFIX):] or "/")
        else:
            self.serve_static(path)

    def proxy(self, canvas_path):
        base = (self.headers.get("X-Canvas-Base") or DEFAULT_BASE).rstrip("/")
        if not base.lower().startswith(("http://", "https://")):
            self.send_json(400, {"ok": False, "errors": [{"message": "X-Canvas-Base must be an http(s) URL."}]})
            return

        url = base + canvas_path
        if self.command == "GET" and "?" in self.path:
            url += "?" + self.path.split("?", 1)[1]

        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None

        headers = {"Accept": "application/json"}
        token = self.headers.get("Authorization")
        if token:
            headers["Authorization"] = token
        if self.headers.get("Content-Type"):
            headers["Content-Type"] = self.headers["Content-Type"]

        req = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                self.send_body(res.status, res.read(),
                               res.headers.get("Content-Type", "application/json"))
        except urllib.error.HTTPError as err:
            # Canvas errors (401/403/404/429) are returned as-is so the page can explain them.
            self.send_body(err.code, err.read(),
                           err.headers.get("Content-Type", "application/json"))
        except Exception as err:  # network/DNS failure reaching Canvas
            self.send_json(502, {"ok": False, "errors": [{"message": "Proxy could not reach %s — %s" % (base, err)}]})

    def serve_static(self, path):
        rel = path.lstrip("/") or "index-2.html"
        if rel.endswith("/"):
            rel += "index-2.html"
        full = os.path.realpath(os.path.join(ROOT, rel))
        if not full.startswith(ROOT + os.sep) or not os.path.isfile(full):
            self.send_json(404, {"ok": False, "errors": [{"message": "Not found: " + path}]})
            return
        with open(full, "rb") as fh:
            data = fh.read()
        ext = os.path.splitext(full)[1].lower()
        self.send_body(200, data, CONTENT_TYPES.get(ext, "application/octet-stream"))


def main():
    port = PORT
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("Canvas proxy + static server on http://localhost:%d" % port, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
