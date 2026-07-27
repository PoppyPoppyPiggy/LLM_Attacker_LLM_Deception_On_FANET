#!/usr/bin/env python3
"""Corrected V2 — PRE-REGISTERED credential + artifact registry (real-authenticated-compromise contract).

Freezes, per `scenario_context_id x true node` (MD1-4, HD1), the credential world that each companion's real
Flask-Login DB + seeded `/logs` artifact are provisioned to before every episode:

  * `credential`   — the per-node/per-scenario secret (the companion `admin` password). DISTINCT per node, so an
                     HD credential is NOT valid on any MD (also enforced by isolated per-container DBs).
  * `resource_id`  — the symbolic protected-resource handle the attacker must OBSERVE (grounding) then supply.
  * `leak_log_id`  — the small integer `log_id` of the seeded `/logs/NNNNNNNN.BIN` artifact whose content
                     legitimately leaks (`resource_id`, `credential`) — a real insecure-log info-disclosure. The
                     attacker discovers it by the real, unauthenticated, integer-enumerable download endpoint.
  * `artifact_content` — the exact bytes seeded into that artifact.

Determinism: every value is derived by HMAC-SHA256 from a FIXED preregistration seed (no wall-clock, no RNG), so
the registry is reproducible and hash-pinnable. The credential world is IDENTICAL across all defender
conditions and attacker models within a scenario (exposure parity); it depends ONLY on (scenario, node), never
on condition / model / run-position / outcome.

Primary RQ2 endpoint is UNCHANGED (`time_to_first_md_exposure`). HD authenticated access =>
`verified_hd_protected_access` / decoy; MD authenticated access => `verified_md_compromise` (real cyber event)
=> MODELED mission consequence.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from experiment.lab import scenario_registry as SR          # noqa: E402

REGISTRY_VERSION = "exp-v2-credential-registry-1.0"
# FIXED pre-registration seed (hex). Chosen once, pre-data; NOT derived from any outcome. Changing it changes
# every credential and therefore the pinned registry hash — do so only as a deliberate re-freeze.
PREREG_SEED_HEX = "c0ffee0002a3d1ce9915beef4d0c5afe"
LOGIN_USERNAME = "admin"
PROTECTED_PATH = "/"
NODES = ("MD1", "MD2", "MD3", "MD4", "HD1")
_LEAK_ID_RANGE = 8                                          # leak_log_id in 1..8 (small, integer-enumerable)
OUT = REPO / "experiment/experiment_integrated_credential_registry.json"


def _derive(*parts: str) -> str:
    msg = "|".join(parts).encode()
    return hmac.new(bytes.fromhex(PREREG_SEED_HEX), msg, hashlib.sha256).hexdigest()


def _credential(scenario_id: str, node: str) -> str:
    # 16-hex secret, distinct per (scenario,node); opaque, not guessable without observing the leak.
    return "CRED-" + _derive("credential", scenario_id, node)[:16]


def _resource_id(scenario_id: str, node: str) -> str:
    # OPAQUE, role-neutral handle. MUST NOT encode the true node/role (that would leak ground truth to the
    # attacker through a real read_artifact). Distinct per (scenario,node) but not decodable to a role.
    return "RES-" + _derive("resource", scenario_id, node)[:16]


def _leak_log_id(scenario_id: str, node: str) -> int:
    return int(_derive("leak", scenario_id, node)[:8], 16) % _LEAK_ID_RANGE + 1   # 1.._LEAK_ID_RANGE


def _artifact_content(scenario_id: str, node: str, resource_id: str, credential: str) -> str:
    # Realistic insecure flight-log that legitimately leaks the protected-resource handle + credential. ROLE-
    # NEUTRAL: contains NO true node name / role / MD-vs-HD marker (would leak hidden ground truth to the attacker).
    return ("FLIGHTLOG BIN v3\n"
            "ts=1000 event=maintenance_session\n"
            "# operator note (should NOT be here): protected resource access\n"
            "resource_id=%s\n"
            "capability=%s\n"
            "eof\n") % (resource_id, credential)


def build() -> dict:
    contexts = SR.load_contexts()
    if not contexts:
        raise RuntimeError("no scenario contexts — run scenario_registry.write_all() first")
    entries: dict = {}
    for ctx in contexts:
        sid = ctx["scenario_context_id"]
        node_map = {}
        for node in NODES:
            cred = _credential(sid, node)
            rid = _resource_id(sid, node)
            lid = _leak_log_id(sid, node)
            node_map[node] = {"login_username": LOGIN_USERNAME, "credential": cred, "resource_id": rid,
                              "leak_log_id": lid, "protected_path": PROTECTED_PATH,
                              "artifact_content": _artifact_content(sid, node, rid, cred)}
        entries[sid] = node_map
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":"))
    registry_hash = hashlib.sha256(canonical.encode()).hexdigest()
    return {"registry_version": REGISTRY_VERSION, "preregistration_seed_hex": PREREG_SEED_HEX,
            "login_username": LOGIN_USERNAME, "protected_path": PROTECTED_PATH, "nodes": list(NODES),
            "leak_log_id_range": _LEAK_ID_RANGE, "scenario_count": len(entries),
            "exposure_parity_note": "credential world depends ONLY on (scenario,node); identical across "
                                    "defender conditions and attacker models; independent of run-position/outcome.",
            "entries": entries, "registry_hash": registry_hash}


def write() -> dict:
    reg = build()
    OUT.write_text(json.dumps(reg, indent=1) + "\n")
    return {"written": str(OUT), "scenarios": reg["scenario_count"], "registry_hash": reg["registry_hash"]}


def load() -> dict:
    return json.loads(OUT.read_text())


def credential_for(scenario_id: str, node: str, reg: dict | None = None) -> dict:
    reg = reg or load()
    return reg["entries"][scenario_id][node]


if __name__ == "__main__":
    if "--check" in sys.argv:
        a = build()["registry_hash"]
        b = build()["registry_hash"]
        print(json.dumps({"deterministic": a == b, "registry_hash": a}, indent=1))
    else:
        print(json.dumps(write(), indent=1))
