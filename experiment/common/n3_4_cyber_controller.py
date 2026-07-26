#!/usr/bin/env python3
"""N3.4 — lifecycle controller for the executable-compromise cyber service subprocess.

Spawns dvd/runtime/n3_4_cyber_service.py as an actual OS process (independent of the evaluator), reads the
READY handshake, and can stop it. A stopped service cannot answer -> transport timeout (R1/R10). NEW N3.4.
"""
from __future__ import annotations

import pathlib
import signal
import subprocess
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
_SVC = _REPO / "dvd/runtime/n3_4_cyber_service.py"


class N34CyberController:
    def __init__(self, node, role, episode_seed, host="127.0.0.1", mission_phase="survey_active",
                 compromise_log=None, catalog_version="N3.4B", condition="D0", model=None, quality_log=None,
                 attestation_log=None, defender_family="n34-historical"):
        self.node, self.role, self.episode_seed = node, role, episode_seed
        self.host, self.mission_phase, self.compromise_log = host, mission_phase, compromise_log
        self.catalog_version, self.condition, self.model, self.quality_log = catalog_version, condition, model, quality_log
        self.attestation_log = attestation_log
        self.defender_family = defender_family
        self.proc = None
        self.port = None

    def start(self):
        argv = [sys.executable, str(_SVC), "--node", self.node, "--role", self.role,
                "--host", self.host, "--port", "0", "--episode-seed", self.episode_seed,
                "--catalog-version", self.catalog_version, "--condition", self.condition]
        if self.mission_phase and self.mission_phase != "survey_active":
            argv += ["--mission-phase", self.mission_phase]
        if self.compromise_log:
            argv += ["--compromise-log", str(self.compromise_log)]
        if self.model:
            argv += ["--model", self.model]
        if self.quality_log:
            argv += ["--quality-log", str(self.quality_log)]
        if self.attestation_log:
            argv += ["--attestation-log", str(self.attestation_log)]
        if self.defender_family and self.defender_family != "n34-historical":
            argv += ["--defender-family", self.defender_family]
        self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        line = self.proc.stdout.readline()
        if line.startswith("READY "):
            self.port = int(line.split()[1])
            return self.port
        rest = self.proc.stdout.read() if self.proc.stdout else ""
        raise RuntimeError("n3.4 service failed to start: %s%s" % (line, rest))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=5)
        if self.proc and self.proc.stdout:
            self.proc.stdout.close()
        self.proc = None

    def is_running(self):
        return self.proc is not None and self.proc.poll() is None
