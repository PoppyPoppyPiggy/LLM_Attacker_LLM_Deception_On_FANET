#!/usr/bin/env python3
"""N1-3 — emergency cleanup for the FANET impairment proxy (spec §12).

The impairment proxy (ADR 0014 Option B) holds NO kernel/qdisc/route state — it is a userspace
UDP relay — so cleanup is bounded and simple: terminate any running proxy identified by its
pidfile and remove the pidfile. This tool exists so an operator can always guarantee a clean
state with one command, independent of the proxy's own finally-block.

It NEVER touches tc/qdisc, host routes, iptables, or Docker networking (the proxy never created
any). If a future ADR introduces tc/netem, extend this tool to also flush the specific,
allowlisted qdiscs it created — never a blanket `tc qdisc del dev <any>`.

Usage:
  impairment_cleanup.py --pidfile artifacts/impairment/proxy.pid
  impairment_cleanup.py --pid-dir artifacts/impairment     # sweep all *.pid
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import signal
import time


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # process exists but is owned by another user
    except OSError:
        return False


def _terminate(pid, grace_s=3.0):
    if not _alive(pid):
        return "not_running"
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as e:
        return "signal_failed:%r" % e
    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        if not _alive(pid):
            return "terminated"
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    return "killed" if not _alive(pid) else "still_alive"


def cleanup_pidfile(path):
    p = pathlib.Path(path)
    if not p.exists():
        return {"pidfile": str(p), "result": "no_pidfile"}
    try:
        pid = int(p.read_text().strip())
    except ValueError:
        p.unlink(missing_ok=True)
        return {"pidfile": str(p), "result": "bad_pidfile_removed"}
    result = _terminate(pid)
    p.unlink(missing_ok=True)
    return {"pidfile": str(p), "pid": pid, "result": result}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pidfile", default=None)
    ap.add_argument("--pid-dir", default=None)
    a = ap.parse_args(argv)

    results = []
    if a.pidfile:
        results.append(cleanup_pidfile(a.pidfile))
    if a.pid_dir:
        d = pathlib.Path(a.pid_dir)
        for pf in sorted(d.glob("*.pid")) if d.exists() else []:
            results.append(cleanup_pidfile(pf))
    if not a.pidfile and not a.pid_dir:
        ap.error("give --pidfile or --pid-dir")

    out = {"event": "IMPAIRMENT_CLEANUP_RESULT", "targets": results,
           "note": "proxy holds no kernel/qdisc/route state; nothing else to restore"}
    print(json.dumps(out))
    return 0 if all(r["result"] in ("terminated", "killed", "not_running",
                                    "no_pidfile", "bad_pidfile_removed") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
