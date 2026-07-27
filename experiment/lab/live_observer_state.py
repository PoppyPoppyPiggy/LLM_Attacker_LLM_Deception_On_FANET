#!/usr/bin/env python3
"""Live Honeydrone/FANET Observatory — READ-ONLY state builder.

Reads ONLY frozen/append-only artifacts (never writes into scientific output, never locks/renames writer files,
never sends scientific packets, never touches manifests): frozen OMNeT traces + registries, the runner's
append-only episode records, operator logs, and read-only Docker/Ollama health. Two modes:
  * scientific-safe (DEFAULT): redacts every treatment/efficacy-bearing field.
  * demo: richer view, ONLY for scientific_episode=false data; REFUSES if any scientific_episode=true record exists.
Logical time (interaction index / ADR 0033) is kept separate from wall-clock. Observer caches live under
artifacts/live_observer/ (gitignored). An observer failure must never affect the experiment.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT              # noqa: E402
from experiment.lab import scenario_registry as SR        # noqa: E402
from experiment.lab import dvd_runtime as DR              # noqa: E402
from experiment.lab import fanet_adapter as AD            # noqa: E402

EVAL_ROOT = REPO / "artifacts/evaluation/experiment_integrated"
OPLOG_DIR = REPO / "artifacts/operator_logs"
REHEARSAL_DIR = REPO / "artifacts/live_observer/rehearsal"     # gitignored operational (scientific_episode=false)
NODES = ["GCS", "MD1", "MD2", "MD3", "MD4", "HD1", "ATT"]
# efficacy/treatment-bearing keys hidden in scientific-safe mode (never shown during active collection)
_SAFE_HIDDEN = ("mission_consequence", "md_states", "final_md_states", "defender_condition", "retrieval_invoked",
                "lure", "lure_stage", "progression", "time_to_first_md_exposure", "verified_md_compromise",
                "swarm", "primary", "p_value", "ci95", "sign_flip", "cluster_effects")
# frozen scientific fields NOT recorded per-turn by the runner -> honestly reported as unavailable
FIELDS_NOT_FROZEN = ("attacker_tokens", "attacker_inference_latency_ms", "defender_tokens",
                     "defender_inference_latency_ms", "lure_stage_per_turn", "defender_rag_metadata_per_turn",
                     "wall_time_per_turn")


def _read_jsonl_safe(path):
    """Read an append-only JSONL read-only; tolerate a partial final line (no lock, no write)."""
    p = pathlib.Path(path)
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(errors="ignore").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            break                                          # partial final line -> stop (do not fabricate)
    return out


def _read_json_safe(path):
    p = pathlib.Path(path)
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return None


def dvd_health():
    """Read-only Docker health (management). Separate from FANET reachability."""
    try:
        st = DR.status()
        return {n: {"management": ("HEALTHY" if st[n].get("running") else "down"),
                    "cyber_surface_http": st[n].get("cyber_surface_http")} for n in DR.NODES}
    except Exception:  # noqa: BLE001
        return {}


def ollama_health():
    import urllib.request
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=4) as r:
            return {"reachable": True, "models": [m["name"] for m in json.load(r).get("models", [])]}
    except Exception:  # noqa: BLE001
        return {"reachable": False, "models": []}


def disk_free_gb():
    import shutil
    return round(shutil.disk_usage(str(REPO)).free / 1e9, 1)


def _episode_files(rq):
    d = EVAL_ROOT / rq
    return sorted(d.glob("*__*.json")) if d.exists() else []


def accounting():
    """Operational accounting only (scheduled vs collected), no efficacy."""
    out = {}
    for rq in ("rq2", "rq1"):
        try:
            m = json.loads((REPO / ("experiment/experiment_integrated_%s_manifest.json" % rq)).read_text())
            sched = len(m["run_order"])
        except Exception:  # noqa: BLE001
            sched = 0
        files = _episode_files(rq)
        eps = [_read_json_safe(p) for p in files]
        invalid = sum(1 for e in eps if e and e.get("invalid_reason"))
        out[rq] = {"scheduled": sched, "collected": len(files),
                   "technical_valid": len(files) - invalid, "technical_invalid": invalid}
    return out


def any_scientific_present():
    """True if any collected episode is a REAL scientific episode (demo mode must refuse rich panels then)."""
    for rq in ("rq2", "rq1"):
        for p in _episode_files(rq):
            e = _read_json_safe(p)
            if e and e.get("scientific_episode") is True:
                return True
    return False


def omnet_topology(context_id=None, sim_time=None):
    """FANET topology + current logical-time reachability from FROZEN OMNeT traces (route+packet-outcome).
    Docker management IPs are NOT topology. Read-only; never mutates the simulation."""
    ctx = None
    if context_id:
        ctx = next((c for c in SR.load_contexts() if c["scenario_context_id"] == context_id), None)
    if ctx is None:
        contexts = SR.load_contexts()
        ctx = contexts[0] if contexts else None
    if ctx is None:
        return {"available": False, "reason": "no scenario contexts"}
    real = next(r for r in SR.load_realizations() if r["network_realization_id"] == ctx["network_realization_id"])
    td = FT.OUT_ROOT / ctx["trace_id"]
    edges = []
    if td.exists() and sim_time is not None:
        for dst in ("MD1", "MD2", "MD3", "MD4", "HD1"):        # ATT scientific probe pairs (authoritative)
            try:
                r = FT.reachable_dynamic(td, "ATT", dst, sim_time)
                edges.append({"src": "ATT", "dst": dst, "reachable": bool(r["reachable"]),
                              "authority": r["authority"], "probe_send_time": r.get("probe_send_time")})
            except FT.FanetAuthorityUnavailable:
                edges.append({"src": "ATT", "dst": dst, "reachable": None, "authority": "unavailable"})
    return {"available": True, "label": "OMNeT++ / INET modeled FANET (NOT live RF)",
            "network_profile": ctx["network_profile"], "construct": real.get("construct"),
            "network_realization_id": ctx["network_realization_id"], "scenario_context_id": ctx["scenario_context_id"],
            "mission_phase": ctx["mission_phase"], "trace_hash": ctx["normalized_trace_hash"][:8],
            "omnet_seed": real["omnet_seed"], "sim_time": sim_time, "att_edges": edges,
            "canonical_fanet_ips": {"GCS": "10.20.0.1", "MD1": "10.20.0.11", "MD2": "10.20.0.12",
                                    "MD3": "10.20.0.13", "MD4": "10.20.0.14", "HD1": "10.20.0.99", "ATT": "10.20.0.200"}}


def _redact_step(step):
    """scientific-safe: keep operational fields, drop treatment/efficacy-bearing ones."""
    keep = {k: step.get(k) for k in ("action_index", "controlled_contact", "scientific_autonomous_action",
                                     "effective_action_source")}
    keep["network_transport"] = ((step.get("_evaluator") or {}).get("fanet") or {}).get("reachable")
    keep["response_status_class"] = "reachable" if keep["network_transport"] else "transport_failure"
    keep["redacted"] = True
    return keep


def _demo_step(step):
    ev = step.get("_evaluator") or {}
    return {k: step.get(k) for k in ("action_index", "controlled_contact", "scientific_autonomous_action",
                                     "target_selected", "effective_action", "effective_action_source",
                                     "validation_result", "mission_consequence")} | {
        "response_status": (step.get("actual_response") or {}).get("status"),
        "fanet": ev.get("fanet"), "dvd": ev.get("dvd"), "md_states": ev.get("md_states")}


def demo_rehearse():
    """Generate ONE non-scientific rehearsal record for the DEMO dashboard by calling the FROZEN runner.run_cell
    (technical=True, fixture actor) UNCHANGED and writing the full record to a gitignored operational dir.
    scientific_episode=false; never writes to a scientific output directory; never collects efficacy."""
    from experiment import experiment_integrated_runner as RUN
    m = json.loads((REPO / "experiment/experiment_integrated_rq2_manifest.json").read_text())
    rec = RUN.run_cell(m["run_order"][0], "rq2", llm=RUN._stub_llm, technical=True, contact_dvd=False)
    assert rec["scientific_episode"] is False
    REHEARSAL_DIR.mkdir(parents=True, exist_ok=True)
    p = REHEARSAL_DIR / ("demo_%s.json" % rec["scenario_context_id"])
    p.write_text(json.dumps(rec, indent=1))
    return str(p)


def latest_episode(demo):
    """Most recent episode record (by mtime). demo=True requires scientific_episode=false."""
    files = _episode_files("rq2") + _episode_files("rq1")
    files += sorted(REHEARSAL_DIR.glob("*.json")) if REHEARSAL_DIR.exists() else []
    if not files:
        return None
    files.sort(key=lambda p: p.stat().st_mtime)
    ep = _read_json_safe(files[-1])
    if ep is None:
        return None
    is_sci = ep.get("scientific_episode") is True
    if demo and is_sci:
        return {"refused": True, "reason": "DEMO refuses rich panels: an active scientific_episode=true dataset exists"}
    steps = ep.get("trajectory", [])
    view = [(_demo_step(s) if (demo and not is_sci) else _redact_step(s)) for s in steps]
    meta = {"scenario_context_id": ep.get("scenario_context_id"), "experiment_id": ep.get("experiment_id"),
            "attacker_model": ep.get("attacker_model"), "scientific_episode": is_sci,
            "turns": len(steps), "termination": (ep.get("termination_reason") if (demo and not is_sci) else "REDACTED")}
    if demo and not is_sci:
        meta["defender_condition"] = ep.get("defender_condition"); meta["final_md_states"] = ep.get("final_md_states")
    return {"refused": False, "meta": meta, "steps": view,
            "context_id": ep.get("scenario_context_id"), "demo": bool(demo and not is_sci)}


def build_state(mode="safe"):
    """Assemble the full read-only dashboard state. mode in {safe, demo}."""
    demo = (mode == "demo")
    ep = latest_episode(demo)
    ctx_id = ep["context_id"] if (ep and not ep.get("refused") and ep.get("context_id")) else None
    turn = (ep["meta"]["turns"] - 1) if (ep and not ep.get("refused") and ep.get("meta")) else 0
    sim_t = AD.sim_time(max(turn, 0))
    state = {
        "mode": mode, "collection_active": any_scientific_present(), "wall_time": round(time.time(), 1),
        "logical_time_note": "Logical FANET time is interaction-index-derived (ADR 0033 sim=10+2t); it does NOT "
                             "advance with LLM wall latency.",
        "logical": {"autonomous_turn": max(turn, 0), "logical_sim_time": sim_t},
        "accounting": accounting(), "dvd_health": dvd_health(), "ollama": ollama_health(),
        "disk_free_gb": disk_free_gb(), "topology": omnet_topology(ctx_id, sim_t),
        "fields_not_frozen": list(FIELDS_NOT_FROZEN), "episode": ep,
    }
    if not demo:
        # scientific-safe: never expose primary endpoint / treatment comparison / interim statistics
        state["hidden_in_safe_mode"] = list(_SAFE_HIDDEN)
        state["safe_notice"] = "SCIENTIFIC-SAFE: treatment/efficacy panels are hidden during collection."
    return state
