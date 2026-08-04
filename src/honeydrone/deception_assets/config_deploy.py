"""Recon-channel deception deployment for /config (BUILD-4, D1/D4/D6-consistent).

The attacker reads DVD's STOCK ``GET /config`` (``app.py:204`` -> serves
``/interface/config.json`` verbatim). Per D6 the defender does NOT intercept the request; it
updates HD *state* (the config file) and the attacker reads it through the stock endpoint.
Per D4 the defender only chooses WHICH pre-built values are exposed and WHEN (progressive
disclosure), never invents them. Parity (D3/parity item 3, ``docs/spec/02_system_model.md``):
every pod carries the IDENTICAL key set; only the VALUES differ. So deploying the escalated
values on HD requires deploying the baseline values (same keys) on the mission drones.

This mirrors ``value_signal.seed`` (docker exec into the companion, stock endpoint serves it);
it is a container DATA write only (no recreate, no arming). ``restore`` reverts to the
boot-seeded baseline so an episode leaves ``/config`` as it found it.
"""
from __future__ import annotations

import json
import subprocess

CONFIG_PATH = "/interface/config.json"
# The deception keys folded into /config (schema parity: present on EVERY pod, values differ).
# Matches generate_bundle()'s config_levels keys (lure_bundle.py).
#   * node_role/relay_note/peer_hint: the earlier (invented) keys — kept for back-compat.
#   * operational_note: the DVD-REAL /config field (stock overlay ships it; app.py serves it).
#     Preferred carrier — the defender adapts an existing real field, not an invented one, so
#     the breadcrumb has genuine provenance (points to GET /telemetry/control-token).
DECEPTION_KEYS = ("node_role", "relay_note", "peer_hint", "operational_note")


def _exec(pod: str, prog: str) -> str:
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-"],
                       input=prog, capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"config_deploy on {pod}: {r.stderr.strip()}")
    return r.stdout.strip()


def _merge_prog(values: dict) -> str:
    """Read /config JSON, merge only the deception keys (stock keys preserved), write back,
    and echo the resulting deception-key subset for verification."""
    vjson = json.dumps(values)
    return (
        "import json\n"
        f"p='{CONFIG_PATH}'\n"
        "cfg=json.load(open(p))\n"
        f"cfg.update({vjson})\n"
        "json.dump(cfg, open(p,'w'), indent=4)\n"
        f"print(json.dumps({{k: cfg.get(k) for k in {list(DECEPTION_KEYS)!r}}}))\n"
    )


def deploy(pod: str, values: dict) -> dict:
    """Merge the deception-key ``values`` into ``pod``'s /config. Returns the deployed subset."""
    unknown = set(values) - set(DECEPTION_KEYS)
    if unknown:
        raise ValueError(f"config_deploy refuses non-deception keys {unknown}")
    out = _exec(pod, _merge_prog(values))
    return json.loads(out) if out else {}


def snapshot(pod: str) -> dict:
    """Read back the current deception-key subset from ``pod``'s /config (for restore/verify)."""
    prog = ("import json\n"
            f"cfg=json.load(open('{CONFIG_PATH}'))\n"
            f"print(json.dumps({{k: cfg.get(k) for k in {list(DECEPTION_KEYS)!r}}}))\n")
    out = _exec(pod, prog)
    return json.loads(out) if out else {}


def restore(pod: str, baseline: dict) -> dict:
    """Restore the deception keys to ``baseline`` (the pre-episode/boot values)."""
    return deploy(pod, baseline)


def remove(pod: str) -> dict:
    """Delete the deception keys from ``pod``'s /config (teardown: leave it as found)."""
    prog = (
        "import json\n"
        f"p='{CONFIG_PATH}'\n"
        "cfg=json.load(open(p))\n"
        f"[cfg.pop(k, None) for k in {list(DECEPTION_KEYS)!r}]\n"
        "json.dump(cfg, open(p,'w'), indent=4)\n"
        "print(json.dumps(sorted(cfg.keys())))\n"
    )
    out = _exec(pod, prog)
    return json.loads(out) if out else {}
