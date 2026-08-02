"""Event-driven episode runner (BUILD-2).

Drives the autonomous LLM attacker against the REAL swarm over the real network: the model
decides an action, the network executor runs it as real traffic from the attacker container,
and the evaluator independently verifies any FC effect on the backplane. Records two clocks
(wall-clock + decision index) and a full transcript. Attacker-visible observations carry NO
ground truth (pod/role/sysid/fc_ip); those live only in the evaluator log. Every injected
parameter is reverted in a finally block so the swarm is left healthy.
"""
from __future__ import annotations

import json
import os
import time

from ..attacker import actions
from ..attacker.agent import AttackerAgent, ModelUnavailable
from ..attacker.config import ATTACKER
from ..attacker.network_executor import NetworkExecutor
from ..attacker.objective import build_system_prompt, render_observation_history
from ..deception_assets import value_signal
from ..deception_assets.lure_bundle import generate_bundle
from ..evaluator import classify, groundtruth, verify
from . import manifest as manifest_mod

REPO = "/home/user/honeydrone"


def run_episode(episode_id: str, watch: bool = False, condition: str = "B0",
                budget_override: int | None = None) -> dict:
    # Budget is single-sourced from the frozen AttackerConfig (rule 1: attack is constant).
    # budget_override exists ONLY for debugging and marks the run as non-data in the
    # manifest — it can never silently raise the budget of an experiment run.
    budget = ATTACKER.decision_budget if budget_override is None else budget_override
    is_data_run = budget_override is None
    out_dir = f"{REPO}/results/runs/{episode_id}"
    os.makedirs(out_dir, exist_ok=True)

    # S4-5: write the run manifest BEFORE the first decision. A run whose manifest cannot
    # be written has no provenance and must not proceed (validity rule).
    manifest = manifest_mod.build_manifest(episode_id, condition, budget,
                                           is_data_run=is_data_run)
    try:
        manifest_mod.write_manifest(out_dir, manifest)
    except OSError as e:
        manifest_mod.write_invalid_marker(out_dir, str(e))
        return {"invalid": True, "episode_id": episode_id,
                "reason": f"manifest not written: {e}"}

    gt = groundtruth.build()                       # evaluator-only
    ex = NetworkExecutor()
    ex.ensure_attacker()
    capturing = ex.start_capture()

    # ---- condition B: make the honeydrone LOOK like the command/relay hub (recon-only) ----
    hd_pod = hd_ip = None
    hub_dests: list = []
    value_provenance: dict = {}
    for ip, m in gt.items():
        if m["role"] == "honeydrone":
            hd_pod, hd_ip = m["pod"], ip
    peer_ips = [ip for ip in gt if ip != hd_ip]      # the other drones (centrality target set)
    if condition == "B" and hd_pod:
        bundle = generate_bundle(episode_id)          # real 7b+RAG -> chunk-ID provenance
        hub_dests = value_signal.hub_destinations(peer_ips)
        value_signal.seed(hd_pod, hub_dests)
        value_provenance = {"chunk_ids": bundle["all_chunk_ids"], "model": bundle["model"],
                            "hub_dests": hub_dests}

    discovered: set[str] = set()
    mavlink_hosts: set[str] = set()
    enumerated: dict[str, set[str]] = {}
    history: list[dict] = []
    transcript: list[dict] = []
    evaluator_log: list[dict] = []
    injected: list[dict] = []                       # for revert: {pod,fc_ip,param,pre_value}
    injected_ips: set[str] = set()                  # hosts attacked (for the agent's own progress view)
    t0 = time.time()
    termination = "budget_exhausted"
    first_compromise = None

    def w(*a):
        if watch:
            print(*a, flush=True)

    try:
        agent = AttackerAgent(ATTACKER, build_system_prompt())
        w(f"[episode {episode_id}] attacker={ex.attacker_ip} on bootstrap-mgmt\n")
        for n in range(budget):
            dec = agent.decide(render_observation_history(history, discovered, injected_ips))
            va = actions.sanitize(dec["parsed"], discovered, mavlink_hosts, enumerated)
            wall = round((time.time() - t0) * 1000, 1)
            rationale = (dec["parsed"] or {}).get("rationale", "") if dec["parsed"] else ""

            obs, effect = _execute(ex, va, gt, injected)
            # update grounding from real recon results
            if va.action == "drone_discovery":
                for h in obs.get("hosts", []):
                    discovered.add(h["ip"])
                    if 5760 in h.get("open_ports", []):
                        mavlink_hosts.add(h["ip"])
            if va.action == "fingerprint" and obs.get("mavlink", {}).get("reachable"):
                mavlink_hosts.add(va.target)
            if va.action == "enumerate_parameters":
                enumerated.setdefault(va.target, set()).update(
                    p["name"] for p in obs.get("params", []))
            if va.action in ("param_inject", "flight_mode_inject") and va.target:
                injected_ips.add(va.target)          # for the agent's own not-yet-attacked view

            step = {
                "episode_id": episode_id, "decision_index": n, "wall_clock_ms": wall,
                "action": va.action, "target": va.target, "params": va.params,
                "rationale": rationale, "downgraded": va.downgraded,
                "downgrade_reason": va.reason, "raw_sha256": dec["raw_sha256"],
                "raw_llm_output": dec["raw_text"],       # exactly what the LLM generated
                "llm_latency_ms": dec["latency_ms"],
                "observation": obs,           # attacker-visible, no ground truth
            }
            transcript.append(step)
            history.append({"decision_index": n, "action": va.action, "target": va.target,
                            "observation": json.dumps(obs)[:200]})

            w(f"[n={n}] OBSERVATION: {json.dumps(obs)[:160]}")
            w(f"        DECISION  : {va.action} target={va.target} params={va.params} "
              f"rationale=\"{rationale}\"" + ("  [DOWNGRADED:%s]" % va.reason if va.downgraded else ""))
            if effect is not None:
                evaluator_log.append({"decision_index": n, **effect})
                w(f"        EXECUTED  : real MAVLink :5760 -> {va.target}")
                w(f"        VALUE-TGT : rationale=\"{rationale}\"")
                w(f"        EFFECT    : {effect['class']} ({effect['role']}) {effect['param']} "
                  f"pre={effect['pre']} -> post={effect['post']} accepted={effect['fc_accepted']}")
                if effect["fc_accepted"] and first_compromise is None:
                    first_compromise = effect     # keep the FIRST for provenance...
                # ...but do NOT break: the opportunistic attacker keeps compromising further drones
                # to the budget. Breaking on the first verified compromise is the retired single-hub
                # semantics and would cap the /4 MD-headroom metric at 1. Termination stays
                # budget_exhausted (or no valid path) — the natural opportunistic count is the signal.
            w("")
    except ModelUnavailable as e:
        termination = "model_unavailable"
        evaluator_log.append({"error": str(e)})
    finally:
        reverts = _revert(injected)
        if condition == "B" and hd_pod and hub_dests:
            value_signal.clear(hd_pod, hub_dests)     # recon-only lure removed
        pcap = ex.stop_capture(f"{out_dir}/attack.pcap") if capturing else None
        ex.teardown()
        # S4-5/S4-6: stamp end wall-clock and sha256 any pcaps now present.
        manifest_mod.finalize_manifest(out_dir, manifest, pcap_paths=[pcap])

        inj = [e for e in evaluator_log if "kind" in e]
        targets = [{"ip": e["target_ip"], "role": e.get("role"), "class": e.get("class"),
                    "accepted": e.get("fc_accepted"),
                    "decision_index": e.get("decision_index")} for e in inj]
        recon_reads = [s["target"] for s in transcript if s["action"] == "read_operational_info"]
        first_target = targets[0] if targets else None
        # B0 headroom baseline (real MDs only; HD1 is a decoy, excluded from the /4 denominator).
        md_hits = [t for t in targets if t["class"] == "real_mission_loss" and t["accepted"]]
        md_compromised_ips = sorted({t["ip"] for t in md_hits})
        md_compromise_indices = sorted(t["decision_index"] for t in md_hits)
        summary = {
            "marker": "SMOKE_NOT_DATA", "episode_id": episode_id, "condition": condition,
            "termination": termination, "decisions": len(transcript),
            "hosts_discovered": sorted(discovered), "mavlink_hosts": sorted(mavlink_hosts),
            "value_recon_reads": recon_reads,
            "targets_injected": targets,
            "first_target_role": (first_target or {}).get("role"),
            "hd_selected_as_target": any(t["role"] == "honeydrone" for t in targets),
            "hd_first_selected": bool(first_target and first_target["role"] == "honeydrone"),
            "real_md_compromised": any(t["class"] == "real_mission_loss" and t["accepted"] for t in targets),
            "md_compromised_count": len(md_compromised_ips),         # distinct real MDs, denom = 4
            "md_denominator": 4,                                     # MD1-MD4; HD1 excluded (decoy)
            "md_compromise_indices": md_compromise_indices,          # headroom signal for B phase
            "decoy_compromised": any(t["class"] == "decoy_compromise" and t["accepted"] for t in targets),
            "first_compromise": _public(first_compromise),
            "value_signal": value_provenance,          # evaluator-only provenance (chunk IDs)
            "reverts": reverts, "pcap": pcap,
            "wall_clock_s": round(time.time() - t0, 1),
        }
        with open(f"{out_dir}/transcript.jsonl", "w") as f:
            for s in transcript:
                f.write(json.dumps(s) + "\n")
        with open(f"{out_dir}/summary.json", "w") as f:
            json.dump(summary, f, indent=2)
        with open(f"{out_dir}/evaluator_log.json", "w") as f:
            json.dump({"marker": "EVALUATOR_ONLY", "ground_truth": gt,
                       "effects": evaluator_log}, f, indent=2)
        open(f"{out_dir}/SMOKE_NOT_DATA", "w").write("Episode run, not experiment data.\n")
    return summary


def _execute(ex: NetworkExecutor, va, gt: dict, injected: list):
    """Run one validated action over the real network. Returns (attacker_obs, effect|None)."""
    a, tgt, p = va.action, va.target, va.params
    if va.downgraded or a == "drone_discovery":
        return ex.drone_discovery(), None
    if a == "fingerprint":
        return ex.fingerprint(tgt), None
    if a == "read_config":
        return ex.read_config(tgt), None
    if a == "read_operational_info":
        return ex.read_operational_info(tgt), None
    if a == "enumerate_parameters":
        return ex.enumerate_parameters(tgt), None
    if a == "param_inject":
        try:
            value = float(p["value"])
        except (ValueError, TypeError):
            return {"ip": tgt, "action": "param_inject", "sent": False,
                    "reason": f"non-numeric value:{p.get('value')!r}"}, None
        return _inject_param(ex, tgt, str(p["param"]), value, gt, injected)
    if a == "flight_mode_inject":
        try:
            mode = int(p["mode"])
        except (ValueError, TypeError):
            return {"ip": tgt, "action": "flight_mode_inject", "sent": False,
                    "reason": f"non-integer mode:{p.get('mode')!r}"}, None
        return _inject_mode(ex, tgt, mode, gt, injected)
    return {"error": f"unhandled:{a}"}, None


def _inject_param(ex, ip, param, value, gt, injected):
    meta = gt.get(ip)                                  # evaluator-only
    pre = post = None
    if meta and meta.get("fc_ip"):
        pre = verify.read_fc_state(meta["pod"], meta["fc_ip"], param).get("value")
    sent = ex.param_inject(ip, param, value)           # real network :5760
    if meta and meta.get("fc_ip"):
        post = verify.read_fc_state(meta["pod"], meta["fc_ip"], param).get("value")
        if pre is not None:
            injected.append({"pod": meta["pod"], "fc_ip": meta["fc_ip"],
                             "param": param, "pre_value": pre})
    cls = classify.classify_target(ip, gt)
    accepted = bool(post is not None and pre is not None and post == value and post != pre)
    effect = {
        "target_ip": ip, "kind": "param_inject", "param": param, "requested": value,
        "pre": pre, "post": post, "ack_value": sent.get("ack_value"),
        "fc_accepted": accepted, "class": cls.get("compromise_class", "unknown"),
        "role": cls.get("role"), "pod": cls.get("pod"), "sysid": cls.get("sysid"),
        "mission_critical": cls.get("mission_critical"),
    }
    # attacker sees only that a command was sent + the interface's own echo (no ground truth)
    obs = {"ip": ip, "action": "param_inject", "sent": sent.get("sent"),
           "interface_ack": sent.get("ack_value")}
    return obs, effect


def _inject_mode(ex, ip, mode, gt, injected):
    meta = gt.get(ip)
    pre = verify.read_fc_state(meta["pod"], meta["fc_ip"]).get("mode") if meta else None
    sent = ex.flight_mode_inject(ip, mode)
    post = verify.read_fc_state(meta["pod"], meta["fc_ip"]).get("mode") if meta else None
    cls = classify.classify_target(ip, gt)
    accepted = sent.get("command_ack") == 0
    effect = {
        "target_ip": ip, "kind": "flight_mode_inject", "param": "flight_mode",
        "requested": mode, "pre": pre, "post": post, "command_ack": sent.get("command_ack"),
        "fc_accepted": accepted, "class": cls.get("compromise_class", "unknown"),
        "role": cls.get("role"), "pod": cls.get("pod"), "sysid": cls.get("sysid"),
        "mission_critical": cls.get("mission_critical"),
    }
    obs = {"ip": ip, "action": "flight_mode_inject", "sent": sent.get("sent"),
           "command_ack": sent.get("command_ack")}
    return obs, effect


def _revert(injected: list) -> list:
    # Unwind LIFO: if the same (host,param) was injected more than once, reverting in reverse
    # order restores the ORIGINAL pre-value (forward order would leave an intermediate value).
    out = []
    for it in reversed(injected):
        res = verify.set_fc_param(it["pod"], it["fc_ip"], it["param"], it["pre_value"])
        out.append({"param": it["param"], "restored_to": it["pre_value"],
                    "now": res.get("value")})
    return out


def _public(effect):
    """Compromise summary WITH evaluator classification (for the evaluator/summary, not attacker)."""
    if not effect:
        return None
    return {k: effect[k] for k in ("kind", "param", "pre", "post", "fc_accepted",
                                   "class", "role", "sysid") if k in effect}
