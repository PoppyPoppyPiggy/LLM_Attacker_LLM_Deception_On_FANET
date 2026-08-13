#!/usr/bin/env python3
"""Shared plumbing for the FANET environment unit tests (F1/F2/F3).

WHY A SHARED MODULE AND NOT THREE COPIES
The three checks need the same four things: the node table, a container's real address, a
packet capture in some container's network namespace, and a MAVLink probe that runs somewhere
other than the host. Written three times they drift, and a drift here is not a cosmetic
problem — it means F2 measured a different path than F1 declared.

WHAT IS NOT HERE
Anything `scripts/swarm_health.py` already does. F1/F2/F3 import that module and call its
`backplane_read` / `sidecar_probe` / `real_ip` / `docker` directly, so the round trip this
repo already trusts stays a single implementation. This file only adds what V-05 had no need
for: capture in an ARBITRARY container's namespace (V-05 only ever captures at the attacker
sidecar) and running a probe inside a container that is not the sidecar.

CAPTURE VANTAGE IS PART OF THE MEASUREMENT (same rule as V-05). A capture taken on the host
sees every docker bridge at once and therefore proves nothing about what a given node can
observe. Every capture here is taken inside the namespace of the node whose view is being
claimed, and the namespace is recorded next to the result.
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import swarm_health as sh                                               # noqa: E402
from honeydrone import aliases                                          # noqa: E402

import yaml                                                             # noqa: E402

CAP_IMAGE = "honeydrone/capture:tcpdump"       # same image V-05 uses; built by `make capture-image`
LOGDIR = REPO / "logs"
SWARM_NET = "swarm-net"                        # HARDCODED: compose network suffix for the swarm L2


def stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%dT%H%M%S")


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def nodes(pods: list[str] | None = None) -> list[dict]:
    """The node table, from the one build-time source. Carries no role vocabulary."""
    cfg = yaml.safe_load((REPO / "config/swarm_nodes.yaml").read_text())
    want = set(pods or [])
    out = [n for n in cfg["nodes"] if not want or n["id"] in want]
    if want and not out:
        raise SystemExit(f"FAILED: no nodes matched {sorted(want)}")
    return out


def swarm_cfg() -> dict:
    return yaml.safe_load((REPO / "config/swarm_nodes.yaml").read_text())


def platform_map() -> dict:
    """Evaluator-only inventory: role, sysid, OMNeT node, container names."""
    return yaml.safe_load((REPO / "config/platform_map.yaml").read_text())


def running_containers() -> set[str]:
    return {l.strip() for l in sh.docker(["ps", "--format", "{{.Names}}"]).stdout.splitlines()
            if l.strip()}


def fc_ip(pod: str) -> str:
    return sh.real_ip(f"{pod}-flight-controller", f"{pod}-backplane")


def companion_ip(pod: str, net: str = SWARM_NET) -> str:
    return sh.real_ip(aliases.resolve_container(pod, "companion"), net)


class Capture:
    """tcpdump inside another container's network namespace, for a bounded window.

    `--net container:<name>` puts tcpdump on exactly the interfaces that container has, which
    is the only way to claim "this is what the GCS saw" rather than "this is what the host
    could see if it looked". Stopping drains for a moment first: V-05 lost the last node's
    exchange to an immediate teardown on 2026-08-09, and the same truncation would silently
    turn a working path into a NOT_DELIVERED here.
    """

    def __init__(self, target: str, iface: str, bpf: str, name: str):
        self.target, self.iface, self.bpf = target, iface, bpf
        self.path = LOGDIR / f"{name}.pcap"
        self.container = f"fanet-cap-{name}"
        self.started = False

    def __enter__(self):
        LOGDIR.mkdir(exist_ok=True)
        r = sh.docker(["run", "-d", "--rm", "--name", self.container,
                       "--net", f"container:{self.target}", "--privileged",
                       "-v", f"{LOGDIR}:/cap", CAP_IMAGE,
                       "tcpdump", "-i", self.iface, "-n", "-U",
                       "-w", f"/cap/{self.path.name}", self.bpf])
        if r.returncode != 0:
            raise RuntimeError(f"capture start in {self.target}: {r.stderr.strip()}")
        self.started = True
        time.sleep(2)                     # let tcpdump attach before the first frame is sent
        return self

    def __exit__(self, *exc):
        if self.started:
            time.sleep(3)                 # drain: see the class docstring
            sh.docker(["stop", self.container], timeout=60)
            time.sleep(1)
        return False


def iface_for(container: str, subnet: str) -> str:
    """The interface `container` reaches `subnet` on, read from ITS OWN routing table.

    Delegates to V-05's resolver, which parses /proc/net/route because the probe images have
    no iproute2. Hardcoding eth0 breaks the day a node gains a second network — and the
    companions already have two.
    """
    return sh.sidecar_iface(container, subnet)


def run_in(container: str, source: str, *argv: str, timeout: int = 120) -> dict:
    """Run a self-contained Python probe inside `container`; return the JSON it printed.

    The probe travels as source rather than living in the image, for the same reason V-05
    ships its own: the vantage does not mount this repository, and a second copy over there
    would be a second implementation that can disagree with this one.
    """
    # Not sh.docker(): that helper captures output but cannot feed stdin, and the probe is
    # delivered on stdin. Same wrapper script, same docker access fallbacks.
    r = subprocess.run(
        ["bash", str(REPO / "scripts/dockerw.sh"), "exec", "-i", container, "python3", "-",
         *argv], input=source, capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line)
    return {"error": f"probe produced no JSON (rc={r.returncode}) "
                     f"stdout={r.stdout.strip()[:300]!r} stderr={r.stderr.strip()[:300]!r}"}


def run_in_host(source: str, *argv: str, timeout: int = 120) -> dict:
    """Run the same kind of probe on the host, for the FC backplane only.

    The backplane is reachable from here and from nowhere else in the swarm — that isolation
    is asserted by `make verify-build` and is the whole reason this channel can act as the
    control. So a host vantage is correct HERE and wrong everywhere else in this file.
    """
    r = subprocess.run([str(REPO / ".venv/bin/python"), "-c", source, *argv],
                       capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line)
    return {"error": f"probe produced no JSON (rc={r.returncode}) "
                     f"stdout={r.stdout.strip()[:300]!r} stderr={r.stderr.strip()[:300]!r}"}


def verdict(checks: list[tuple[str, bool]]) -> str:
    """PASS / PARTIAL / FAIL over a list of (name, ok). NOT_IMPLEMENTED is never inferred
    here — absence of a feature is a judgement the caller has to make explicitly, because
    "nothing answered" and "there is nothing to answer" are different findings."""
    ok = sum(1 for _, v in checks if v)
    if ok == len(checks):
        return "PASS"
    return "PARTIAL" if ok else "FAIL"


def write_evidence(name: str, payload: dict) -> pathlib.Path:
    """Write an evidence file. REFUSES to replace one that already exists.

    `wf-G2-<run_id>.json` and `wf-G456-<run_id>.json` were destroyed on 2026-08-12 because the
    H-6 regression re-ran those two checks and this function happily overwrote both. The
    originals are not recoverable. A name that is already taken now gets an attempt suffix and
    the fact is printed, so a re-run produces a NEW artifact instead of consuming the old one.

    The write is atomic (temp file in the same directory, then os.replace), so a reader never
    sees a partial artifact and a crash leaves the previous state rather than a truncated file.
    """
    LOGDIR.mkdir(exist_ok=True)
    p = LOGDIR / f"{name}.json"
    if p.exists():
        n = 2
        while (LOGDIR / f"{name}.attempt{n}.json").exists():
            n += 1
        p = LOGDIR / f"{name}.attempt{n}.json"
        print(f"  note: evidence for {name} already exists; writing {p.name} "
              f"(evidence is append-only)")
    tmp = LOGDIR / f".{p.name}.tmp"
    body = json.dumps(payload, indent=2, default=str)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, p)
    return p
