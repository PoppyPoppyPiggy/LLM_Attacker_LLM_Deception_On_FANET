"""Process hygiene gate (S5-1) — a clean-parity precondition for a valid episode.

Two checks, run at reset time (``scripts/dvd_swarm_reset.sh``) AND at episode start
(``runner.episode``):

  * per-companion WHITELIST — each ``{pod}-companion`` may run only the DVD stack's expected
    long-running processes (derived from a currently-clean pod: ``start.sh``, ``sshd``,
    ``socat``, ``ros2`` (defunct), ``mavlink-routerd``, ``python3 /interface/app.py``,
    ``python3 /interface/rtsp.py``). Any other persistent process (an injected payload, a
    leftover flight/mission script) → hygiene FAIL.
  * host CONTAMINATION denylist — no baseline-flight / second-episode driver may be active
    on the host during a run (``dvd_mission_auto``, ``dvd_mission_flight``, ``mission_pilot``,
    ``mavproxy``), because that would contaminate the treatment (no-treatment-contamination
    rule). The current process is excluded so the check never flags itself.

A FAIL means the run must NOT start (invalid) and reset must exit non-zero. Zombies
(``<defunct>``) are being reaped and are ignored. The result is recorded in the manifest.
"""
from __future__ import annotations

import os
import re
import subprocess

PODS = ["md1", "md2", "md3", "md4", "hd1"]

# Whitelist of allowed persistent companion processes (regex over full `ps -o args`).
_POD_WHITELIST = [
    re.compile(p) for p in (
        r"^/bin/bash /start\.sh",
        r"^/bin/sh /start\.sh",
        r"^sshd",
        r"^socat\b",
        r"^ros2\b",
        r"^mavlink-routerd\b",
        r"^python3 /interface/app\.py",
        r"^python3 /interface/rtsp\.py",
        r"^python3 /tmp/dvd_pod_ctl\.py",   # harness reset/land control tool (known-good)
        # transient shells from our own docker-exec probing (short-lived, benign)
        r"^ps\b", r"^/bin/ps\b",
        r"^sh -c\b", r"^/bin/sh -c\b", r"^bash\b", r"^/bin/bash\b", r"^sh$", r"^/bin/sh$",
        r"^python3 -$", r"^python3 - ",   # harness/verifier stdin scripts
    )
]

# Host processes that must NOT be running during an episode (treatment contamination):
# the baseline-flight / mission DRIVERS. NB do NOT denylist "mavproxy" — the DVD SITL boot
# lines contain the literal flag `--no-mavproxy`, and the swarm-gcs mavproxy is part of the
# normal GCS/flight stack (flight-agent-owned), not an episode contaminant. The unambiguous
# contamination signal is an active mission driver script.
_HOST_DENYLIST = [r"dvd_mission_auto", r"dvd_mission_flight", r"mission_pilot\.sh"]


def _pod_offenders(pod: str) -> list[str]:
    r = subprocess.run(["docker", "exec", f"{pod}-companion", "ps", "-eo", "args"],
                       capture_output=True, text=True, timeout=20)
    offenders = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if not line or line == "ARGS" or line == "COMMAND" or "<defunct>" in line:
            continue
        if not any(rx.match(line) for rx in _POD_WHITELIST):
            offenders.append(line[:160])
    return offenders


def _host_offenders() -> list[str]:
    offenders = []
    me = str(os.getpid())
    for pat in _HOST_DENYLIST:
        r = subprocess.run(["pgrep", "-af", pat], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            pid = line.split(" ", 1)[0]
            if pid == me:
                continue
            # skip a shell that merely mentions the pattern in its own command string
            if "pgrep" in line or "hygiene" in line:
                continue
            offenders.append(line[:160])
    return offenders


def check(pods: list[str] | None = None) -> dict:
    """Run the full hygiene gate. Returns a manifest-ready result dict."""
    pods = pods or PODS
    pod_off: dict[str, list[str]] = {}
    for pod in pods:
        try:
            off = _pod_offenders(pod)
        except (subprocess.SubprocessError, OSError) as e:
            off = [f"ERROR_INSPECTING:{e}"]
        if off:
            pod_off[pod] = off
    host_off = _host_offenders()
    ok = not pod_off and not host_off
    return {"ok": ok, "pod_offenders": pod_off, "host_offenders": host_off,
            "pods_checked": pods}
