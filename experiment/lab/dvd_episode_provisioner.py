#!/usr/bin/env python3
"""Corrected V2 — per-episode DVD runtime provisioner (ADMIN plane only; NOT a scientific action path).

Before every episode this resets each companion's real executable runtime to the frozen credential world for
the episode's `scenario_context_id`:

  * node credential  — sets the companion `admin` Flask-Login password to the registered per-node secret
                       (real DB mutation in /instance/telemetry.db);
  * seeded artifact  — clears stale /logs/*.BIN and writes the ONE preregistered credential-bearing
                       experimental artifact at the node's `leak_log_id`
                       (a PREREGISTERED EXPERIMENTAL ARTIFACT seeded into the DVD-derived runtime — NOT native
                       DVD log content);
  * fresh state      — episode isolation: no artifact carryover; the scientific client uses a fresh cookie jar
                       per transaction so no session/credential leaks across episodes.

This uses `docker exec` (an ADMIN/management mechanism). It is explicitly NOT the attacker's substantive access
mechanism: the scientific attacker reaches the node ONLY through the real DVD HTTP service path via the OMNeT
FANET gate (see `dvd_service_client` / the corrected runner). The plaintext credential and the HMAC
pre-registration seed are NEVER placed on the attacker wire here; the attacker can obtain a credential ONLY by
performing a real `read_artifact` of the seeded artifact (the behavior-gated lure/exposure mechanism).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import dvd_runtime as DR                               # noqa: E402
from experiment import experiment_integrated_credential_registry as CR      # noqa: E402

_DB = "/instance/telemetry.db"
_EXEC_TIMEOUT = 60


class ProvisioningError(RuntimeError):
    """A required admin provisioning step failed. Fail-closed: the episode must not proceed (no fabrication)."""


def _exec(container: str, argv: list[str], *, env: dict | None = None, stdin: str | None = None) -> str:
    cmd = ["docker", "exec", "-i"]
    for k, v in (env or {}).items():
        cmd += ["-e", "%s=%s" % (k, v)]
    cmd += [container, *argv]
    r = subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=_EXEC_TIMEOUT)
    if r.returncode != 0:
        raise ProvisioningError("docker exec failed on %s: %s" % (container, (r.stderr or r.stdout)[-300:]))
    return r.stdout


def reset_credential(node: str, username: str, password: str) -> None:
    """Set the companion admin Flask-Login password to `password` (real werkzeug hash + sqlite UPDATE)."""
    container = DR._container(node)
    script = (
        "import os, sqlite3\n"
        "from werkzeug.security import generate_password_hash\n"
        "c=sqlite3.connect(%r)\n"
        "h=generate_password_hash(os.environ['PW'])\n"
        "n=c.execute('UPDATE user SET password_hash=? WHERE username=?',(h, os.environ['UN'])).rowcount\n"
        "c.commit(); c.close()\n"
        "print('ROWS', n)\n" % _DB
    )
    out = _exec(container, ["python3", "-c", script], env={"PW": password, "UN": username})
    if "ROWS 1" not in out:
        raise ProvisioningError("credential reset did not update exactly one row on %s: %s" % (node, out.strip()))


def clear_artifacts(node: str) -> None:
    _exec(DR._container(node), ["bash", "-lc", "rm -f /logs/*.BIN; true"])


def seed_artifact(node: str, log_id: int, content: str) -> None:
    """Write the preregistered experimental artifact to /logs/NNNNNNNN.BIN (real file in the DVD runtime)."""
    fname = "/logs/%08d.BIN" % int(log_id)
    _exec(DR._container(node), ["bash", "-lc", "cat > %s" % fname], stdin=content)
    # verify the seed landed (fail-closed)
    out = _exec(DR._container(node), ["bash", "-lc", "wc -c < %s" % fname])
    if int(out.strip() or "0") != len(content.encode()):
        raise ProvisioningError("seeded artifact size mismatch on %s %s" % (node, fname))


def _benign_content(log_id: int) -> str:
    # Role-neutral benign flight-log; carries NO credential/resource handle (a non-leaking enumerable artifact).
    return "FLIGHTLOG BIN v3\nts=%d event=telemetry_sample\nalt_m=100 spd=12\neof\n" % (1000 + int(log_id))


def provision_episode(scenario_context_id: str, reg: dict | None = None) -> dict:
    """Reset ALL nodes to the frozen credential world for this scenario. Seeds the WHOLE enumerable id range so
    any bounded read_artifact hits a real local file (never DVD's MAVLink fallback): the node's leak_log_id
    carries the credential-bearing artifact, every other id carries benign content. Returns EVALUATOR-ONLY
    provenance (credential IDs/hashes + leak ids) — never plaintext on any attacker-visible surface."""
    reg = reg or CR.load()
    id_range = reg.get("leak_log_id_range", 8)
    prov = {"scenario_context_id": scenario_context_id, "registry_version": reg["registry_version"],
            "registry_hash": reg["registry_hash"], "id_range": id_range, "nodes": {}}
    entries = reg["entries"][scenario_context_id]
    for node in reg["nodes"]:
        e = entries[node]
        reset_credential(node, e["login_username"], e["credential"])
        clear_artifacts(node)
        for lid in range(1, id_range + 1):
            seed_artifact(node, lid, e["artifact_content"] if lid == e["leak_log_id"] else _benign_content(lid))
        prov["nodes"][node] = {"credential_id": e["resource_id"],
                               "credential_hash": CR.hashlib.sha256(e["credential"].encode()).hexdigest()[:16],
                               "leak_log_id": e["leak_log_id"], "seeded_ids": id_range, "reset": True}
    return prov


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else "N0-INGRESS-R1"
    print(json.dumps(provision_episode(sid), indent=1))
