#!/usr/bin/env python3
"""N3 — lifecycle controller for the real MD/HD UAV service subprocess (start/stop/up-check).

Spawns dvd/runtime/n3_uav_service.py as an actual OS process, reads its `READY <port>` line, and can
stop it (SIGTERM). Used by the PRE-N3 gate to demonstrate up/down semantics: a stopped service cannot
answer a request. NEW N3 module.
"""
from __future__ import annotations

import pathlib
import signal
import subprocess
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
_SVC = _REPO / "dvd/runtime/n3_uav_service.py"


class N3ServiceController:
    def __init__(self, node, role, host="127.0.0.1", condition="D0", model=None, lure=False, quality_log=None, mission_phase="survey_active"):
        self.node = node
        self.role = role
        self.host = host
        self.condition = condition
        self.model = model
        self.lure = lure
        self.quality_log = quality_log
        self.mission_phase = mission_phase
        self.proc = None
        self.port = None

    def start(self, timeout_s=10.0):
        argv = [sys.executable, str(_SVC), "--node", self.node, "--role", self.role,
                "--host", self.host, "--port", "0", "--condition", self.condition]
        if self.model:
            argv += ["--model", self.model]
        if self.lure:
            argv += ["--lure"]
        if self.quality_log:
            argv += ["--quality-log", str(self.quality_log)]
        if self.mission_phase and self.mission_phase != "survey_active":
            argv += ["--mission-phase", self.mission_phase]
        self.proc = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        # read the READY <port> handshake (the service prints it once bound)
        line = self.proc.stdout.readline()
        if line.startswith("READY "):
            self.port = int(line.split()[1])
            return self.port
        # surface early failure
        rest = self.proc.stdout.read() if self.proc.stdout else ""
        raise RuntimeError("service failed to start: %s%s" % (line, rest))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        if self.proc and self.proc.stdout:
            self.proc.stdout.close()
        self.proc = None

    def is_running(self):
        return self.proc is not None and self.proc.poll() is None

    def __enter__(self):
        self.start(); return self

    def __exit__(self, *exc):
        self.stop(); return False
