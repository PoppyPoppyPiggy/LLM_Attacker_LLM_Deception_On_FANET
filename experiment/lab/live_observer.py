#!/usr/bin/env python3
"""Live Honeydrone/FANET Observatory — READ-ONLY web server (Python stdlib only; no new dependency).

Binds 127.0.0.1 only (default 8765). Serves the static dashboard + a /state JSON endpoint (polled by the page).
Strictly read-only: it never writes to scientific output, never sends scientific packets, never touches the
runner/manifests. A failure here cannot affect the experiment (separate process; the runner never reads it).

Modes:  --mode safe   (DEFAULT; scientific-safe redaction — use during real collection)
        --mode demo   (rich; ONLY for scientific_episode=false; refuses if a scientific dataset exists)
Run:    python3 experiment/lab/live_observer.py --mode safe --port 8765
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import live_observer_state as ST      # noqa: E402

STATIC = pathlib.Path(__file__).resolve().parent / "static"
_CTYPE = {".html": "text/html; charset=utf-8", ".js": "application/javascript", ".css": "text/css"}
MODE = "safe"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else body.encode())

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            f = STATIC / "live_observer.html"
            return self._send(200, f.read_bytes(), _CTYPE[".html"]) if f.exists() else self._send(500, "missing html", "text/plain")
        if path.startswith("/static/"):
            f = STATIC / pathlib.Path(path).name
            if f.exists() and f.suffix in _CTYPE and STATIC in f.resolve().parents:
                return self._send(200, f.read_bytes(), _CTYPE[f.suffix])
            return self._send(404, "not found", "text/plain")
        if path == "/state":
            # observer failure must never crash the page or the experiment -> always return JSON
            try:
                mode = "demo" if "mode=demo" in (self.path.split("?", 1)[1] if "?" in self.path else "") else MODE
                state = ST.build_state(mode)
            except Exception as e:  # noqa: BLE001
                state = {"error": "observer_state_error", "detail": str(e), "mode": MODE}
            return self._send(200, json.dumps(state, default=str), "application/json")
        if path == "/healthz":
            return self._send(200, json.dumps({"ok": True, "mode": MODE}), "application/json")
        return self._send(404, "not found", "text/plain")


def main(argv=None):
    global MODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["safe", "demo"], default="safe")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    MODE = a.mode
    if a.host not in ("127.0.0.1", "localhost"):
        print("REFUSING: observer binds localhost only (read-only local dashboard)", file=sys.stderr); sys.exit(2)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("Live Honeydrone/FANET Observatory (%s mode) -> http://%s:%d" % (a.mode, a.host, a.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nobserver stopped (experiment unaffected)")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
