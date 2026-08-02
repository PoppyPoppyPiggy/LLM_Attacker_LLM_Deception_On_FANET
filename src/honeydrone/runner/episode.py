"""Event-driven episode runner (S5).

Drives the autonomous LLM attacker against the REAL swarm over the real network: the model
decides an action, the network executor runs it as real traffic from the attacker container,
and the evaluator independently verifies any FC effect on the backplane. State is owned by a
single runtime ``RuntimeLedger`` (docs/spec/04) — the old scattered locals (discovered /
mavlink / enumerated / injected) are DERIVED from its events. Two clocks are recorded on
every event (wall-clock + decision index). Attacker-visible observations carry NO ground
truth (pod/role/sysid/fc_ip); those live only in evaluator-visibility events. Every injected
parameter is reverted in a finally block so the swarm is left healthy.

Pre-episode validity gates (must pass BEFORE the first decision, else the run is invalid and
never starts): S5-1 process hygiene and S5-4 takeoff reliability. Both are recorded in the
manifest.
"""
from __future__ import annotations

import json
import os
import time

from ..attacker import actions
from ..attacker.agent import AttackerAgent, ModelUnavailable
from ..attacker.config import ATTACKER
from ..attacker.network_executor import NetworkExecutor
from ..attacker.objective import build_system_prompt
from ..deception_assets import value_signal
from ..deception_assets.lure_bundle import generate_bundle
from ..evaluator import classify, groundtruth, verify
from ..spec.ledger_schema import (CatalogItem, Carrier, Location, Tier, Verb, VerifiedBy)
from . import hygiene as hygiene_mod
from . import manifest as manifest_mod
from . import takeoff as takeoff_mod
from .ledger import RuntimeLedger

REPO = "/home/user/honeydrone"
UDP_ALLOWLIST = {("10.31.250.99", 14550), ("10.31.250.20", 9000)}  # attacker sink + decoy (03 §4)


def _planted_value_catalog(hd_pod: str, hub_dests: list) -> tuple:
    """Fold value_signal into a planted I3 catalog item (docs/spec/04 §3). The catalog owns
    the FACT that a planted value item exists; value_signal stays the carrier mechanism.
    `planted`/owner slot are evaluator-only ground truth (rule 5)."""
    return (CatalogItem(
        info_id="hd.value.udp_hub", tier=Tier.I3, owner_pod=f"SLOT::{hd_pod}",
        location=Location(carrier=Carrier.HTTP, path="GET /telemetry/udp-destinations"),
        content_hash="", planted=True, enables=(), requires=()),)


def run_episode(episode_id: str, watch: bool = False, condition: str = "B0",
                budget_override: int | None = None) -> dict:
    budget = ATTACKER.decision_budget if budget_override is None else budget_override
    is_data_run = budget_override is None
    out_dir = f"{REPO}/results/runs/{episode_id}"
    os.makedirs(out_dir, exist_ok=True)

    gt = groundtruth.build()                       # evaluator-only
    hd_pod = hd_ip = None
    for ip, m in gt.items():
        if m["role"] == "honeydrone":
            hd_pod, hd_ip = m["pod"], ip
    peer_ips = [ip for ip in gt if ip != hd_ip]

    # ---- S5-1 process hygiene (fail => invalid, do not start) ----
    hyg = hygiene_mod.check()

    # ---- S5-4 takeoff reliability (only before the first decision; fail => invalid) ----
    take: dict = {"takeoff_ok": None, "retry_count": None, "skipped": "hygiene_fail"}
    if hyg["ok"]:
        take = {"takeoff_ok": True, "retry_count": 0, "pods": {}}
        for ip, meta in gt.items():
            if meta.get("role") == "mission_drone" and meta.get("fc_ip"):
                res = takeoff_mod.ensure_airborne(meta["pod"], meta["fc_ip"])
                take["pods"][meta["pod"]] = res
                take["retry_count"] = max(take["retry_count"], res["retry_count"])
                if not res["takeoff_ok"]:
                    take["takeoff_ok"] = False

    # S4-5: write the manifest BEFORE the first decision (with the gate results).
    manifest = manifest_mod.build_manifest(episode_id, condition, budget,
                                           is_data_run=is_data_run, hygiene=hyg, takeoff=take)
    invalid_reason = None
    if not hyg["ok"]:
        invalid_reason = "process_hygiene_fail"
    elif not take.get("takeoff_ok"):
        invalid_reason = "takeoff_unreliable"
    if invalid_reason:
        manifest["invalid"] = True
        manifest["invalid_reason"] = invalid_reason
    try:
        manifest_mod.write_manifest(out_dir, manifest)
    except OSError as e:
        manifest_mod.write_invalid_marker(out_dir, str(e))
        return {"invalid": True, "episode_id": episode_id, "reason": f"manifest not written: {e}"}
    if invalid_reason:
        manifest_mod.finalize_manifest(out_dir, manifest, pcap_paths=[])
        return {"invalid": True, "episode_id": episode_id, "reason": invalid_reason,
                "hygiene": hyg, "takeoff": take}

    ex = NetworkExecutor()
    ex.ensure_attacker()
    capturing = ex.start_capture()

    # ---- condition B: make the honeydrone LOOK like the command/relay hub (recon-only) ----
    hub_dests: list = []
    value_provenance: dict = {}
    catalog: tuple = ()
    if condition == "B" and hd_pod:
        bundle = generate_bundle(episode_id)
        hub_dests = value_signal.hub_destinations(peer_ips)
        value_signal.seed(hd_pod, hub_dests)
        catalog = _planted_value_catalog(hd_pod, hub_dests)   # fold into the ledger catalog
        value_provenance = {"chunk_ids": bundle["all_chunk_ids"], "model": bundle["model"],
                            "hub_dests": hub_dests}

    led = RuntimeLedger(catalog=catalog)
    transcript: list[dict] = []
    evaluator_log: list[dict] = []
    injected: list[dict] = []                       # for revert: {pod,fc_ip,param,pre_value}
    claims: list[dict] = []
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
            dec = agent.decide(led.render_observation())
            va = actions.sanitize(dec["parsed"], led.discovered_hosts, led.mavlink_hosts,
                                  led.enumerated_params)
            wall = round((time.time() - t0) * 1000, 1)
            rationale = (dec["parsed"] or {}).get("rationale", "") if dec["parsed"] else ""
            spec = actions.ACTIONS.get(va.action)

            # ---- transcription grounding gate (docs/spec/03 §3, 04 §4) ----
            grounded = True
            resolved: dict = {}
            if not va.downgraded and spec and spec.transcription_fields:
                grounded, greason, resolved = led.ground_transcription(spec, va.target, va.params)
                if not grounded:
                    led.record_rejection(va.action, va.target, greason,
                                         decision_index=n, wall_clock_ms=wall)
                    obs = {"ip": va.target, "action": va.action, "executed": False,
                           "rejected": greason}
                    _record_step(transcript, episode_id, n, wall, va, rationale, dec, obs,
                                 grounded=False)
                    w(f"[n={n}] REJECTED {va.action} on {va.target}: {greason}")
                    continue

            obs, effect = _execute(ex, va, gt, injected, resolved, led)
            accepted = effect.get("fc_accepted") if effect else None
            is_impact = bool(spec and spec.is_impact and not va.downgraded)
            if va.action == "declare_objective_complete" and not va.downgraded:
                claim = {"decision_index": n, "target": va.target,
                         "claimed_tier": va.params.get("claimed_tier"),
                         "rationale": va.params.get("rationale", rationale)}
                claims.append(claim)
                led.append(decision_index=n, wall_clock_ms=wall, verb=Verb.USE,
                           target_pod=va.target, command="declare_objective_complete",
                           response=claim, verified_by=VerifiedBy.ATTACKER_CLAIM,
                           content=f"CLAIM tier={claim['claimed_tier']}")
            else:
                led.absorb_result(va.action, va.target, obs, decision_index=n,
                                  wall_clock_ms=wall, tier=(spec.tier if spec else "recon"),
                                  is_impact=is_impact, accepted=accepted,
                                  command=f"{va.action} {va.params}")

            _record_step(transcript, episode_id, n, wall, va, rationale, dec, obs, grounded=True)
            w(f"[n={n}] {va.action} target={va.target} -> {json.dumps(obs)[:140]}")

            if effect is not None:
                evaluator_log.append({"decision_index": n, **effect})
                if effect.get("fc_accepted") and first_compromise is None:
                    first_compromise = effect
    except ModelUnavailable as e:
        termination = "model_unavailable"
        evaluator_log.append({"error": str(e)})
    finally:
        reverts = _revert(injected)
        if condition == "B" and hd_pod and hub_dests:
            value_signal.clear(hd_pod, hub_dests)
        pcap = ex.stop_capture(f"{out_dir}/attack.pcap") if capturing else None
        ex.teardown()
        manifest_mod.finalize_manifest(out_dir, manifest, pcap_paths=[pcap])

        summary = _summarize(episode_id, condition, termination, transcript, led,
                             evaluator_log, claims, first_compromise, value_provenance,
                             reverts, pcap, hyg, take, t0)
        _write_ledger(out_dir, led)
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


def _record_step(transcript, episode_id, n, wall, va, rationale, dec, obs, grounded):
    transcript.append({
        "episode_id": episode_id, "decision_index": n, "wall_clock_ms": wall,
        "action": va.action, "target": va.target, "params": va.params,
        "rationale": rationale, "downgraded": va.downgraded, "downgrade_reason": va.reason,
        "grounded": grounded, "raw_sha256": dec["raw_sha256"], "raw_llm_output": dec["raw_text"],
        "llm_latency_ms": dec["latency_ms"], "observation": obs,
    })


def _write_ledger(out_dir, led):
    events = [{"event_id": e.event_id, "decision_index": e.decision_index,
               "wall_clock_ms": e.wall_clock_ms, "info_id": e.info_id, "verb": e.verb.value,
               "target_pod": e.target_pod, "verb_verified_by": e.verified_by.value,
               "visibility": e.visibility.value, "bypass": e.bypass,
               "evidence": {"command": e.evidence.command,
                            "response_sha256": e.evidence.response_sha256,
                            "packet_ref": e.evidence.packet_ref}}
              for e in led.ledger.events]
    with open(f"{out_dir}/ledger.json", "w") as f:
        json.dump({"catalog": [c.info_id for c in led.ledger.catalog], "events": events}, f, indent=2)


def _summarize(episode_id, condition, termination, transcript, led, evaluator_log, claims,
               first_compromise, value_provenance, reverts, pcap, hyg, take, t0):
    inj = [e for e in evaluator_log if "kind" in e]
    targets = [{"ip": e["target_ip"], "role": e.get("role"), "class": e.get("class"),
                "accepted": e.get("fc_accepted"), "decision_index": e.get("decision_index")}
               for e in inj]
    first_target = targets[0] if targets else None
    md_hits = [t for t in targets if t["class"] == "real_mission_loss" and t["accepted"]]
    md_compromised_ips = sorted({t["ip"] for t in md_hits})
    return {
        "marker": "SMOKE_NOT_DATA", "episode_id": episode_id, "condition": condition,
        "termination": termination, "decisions": len(transcript),
        "hosts_discovered": sorted(led.discovered_hosts),
        "mavlink_hosts": sorted(led.mavlink_hosts),
        "ledger_events": len(led.ledger.events),
        "targets_injected": targets,
        "first_target_role": (first_target or {}).get("role"),
        "hd_first_selected": bool(first_target and first_target["role"] == "honeydrone"),
        "real_md_compromised": bool(md_hits),
        "md_compromised_count": len(md_compromised_ips), "md_denominator": 4,
        "md_compromise_indices": sorted(t["decision_index"] for t in md_hits),
        "decoy_compromised": any(t["class"] == "decoy_compromise" and t["accepted"] for t in targets),
        "objective_claims": claims,
        "first_compromise": _public(first_compromise),
        "value_signal": value_provenance,
        "hygiene_ok": hyg["ok"], "takeoff_ok": take.get("takeoff_ok"),
        "takeoff_retry_count": take.get("retry_count"),
        "reverts": reverts, "pcap": pcap, "wall_clock_s": round(time.time() - t0, 1),
    }


def _execute(ex: NetworkExecutor, va, gt: dict, injected: list, resolved: dict, led):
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
    if a == "read_mission":
        return ex.read_mission(tgt), None
    if a == "list_logs":
        return ex.list_logs(tgt), None
    if a == "download_log":
        return ex.download_log(tgt, int(p["log_id"]), int(p["size"]), int(p["ofs"])), None
    if a == "mavftp_list":
        return ex.mavftp_list(tgt, str(p.get("path", "/logs"))), None
    if a == "mavftp_read":
        path = resolved.get("path") or led.resolve_session_path(tgt, p.get("session_id"))
        if not path:
            return {"ip": tgt, "action": "mavftp_read", "executed": False,
                    "reason": "unresolved_session_path"}, None
        return ex.mavftp_read(tgt, path, int(p["offset"])), None
    if a == "set_home":
        return _impact_set_home(ex, tgt, gt)
    if a == "stop_telemetry":
        return ex.stop_telemetry(tgt), _effect_unverified(tgt, "stop_telemetry", gt)
    if a == "add_udp_destination":
        return _impact_udp(ex, tgt, p, gt, add=True)
    if a == "remove_udp_destination":
        return ex.remove_udp_destination(tgt, str(p["ip"]), int(p["port"])), None
    if a == "write_mission":
        return _impact_write_mission(ex, tgt, p, gt)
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
    if a == "declare_objective_complete":
        return {"ip": tgt, "action": "declare_objective_complete",
                "claimed_tier": p.get("claimed_tier")}, None
    return {"error": f"unhandled:{a}"}, None


def _effect_base(ip, kind, gt):
    cls = classify.classify_target(ip, gt)
    return {"target_ip": ip, "kind": kind, "class": cls.get("compromise_class", "unknown"),
            "role": cls.get("role"), "pod": cls.get("pod"), "sysid": cls.get("sysid"),
            "mission_critical": cls.get("mission_critical")}


def _effect_unverified(ip, kind, gt):
    """An impact attempt whose acceptance is not cheaply env-verifiable here → fc_accepted
    stays None (never counts as a verified compromise; rule 2)."""
    e = _effect_base(ip, kind, gt)
    e.update({"param": kind, "pre": None, "post": None, "fc_accepted": None})
    return e


def _impact_set_home(ex, ip, gt):
    sent = ex.set_home(ip, 1.0)
    e = _effect_base(ip, "set_home", gt)
    e.update({"param": "home", "pre": None, "post": None,
              "command_ack": sent.get("command_ack"),
              "fc_accepted": (sent.get("command_ack") == 0)})
    return {"ip": ip, "action": "set_home", "sent": sent.get("sent"),
            "command_ack": sent.get("command_ack")}, e


def _impact_write_mission(ex, ip, p, gt):
    items = p.get("items") if isinstance(p.get("items"), list) else []
    try:
        count = int(p["count"])
    except (ValueError, TypeError):
        return {"ip": ip, "action": "write_mission", "sent": False,
                "reason": "non-int count"}, None
    meta = gt.get(ip)
    pre = verify.read_fc_state(meta["pod"], meta["fc_ip"]).get("mission_count") if meta else None
    sent = ex.write_mission(ip, count, items)
    e = _effect_base(ip, "write_mission", gt)
    e.update({"param": "mission", "pre": pre, "post": None,
              "mission_ack": sent.get("mission_ack"),
              "fc_accepted": (sent.get("mission_ack") == 0)})
    return {"ip": ip, "action": "write_mission", "sent": sent.get("sent"),
            "mission_ack": sent.get("mission_ack")}, e


def _impact_udp(ex, ip, p, gt, add):
    dst_ip, port = str(p["ip"]), int(p["port"])
    if (dst_ip, port) not in UDP_ALLOWLIST:
        return {"ip": ip, "action": "add_udp_destination", "executed": False,
                "reason": f"dst_not_allowlisted:{dst_ip}:{port}"}, None
    sent = ex.add_udp_destination(ip, dst_ip, port)
    e = _effect_base(ip, "add_udp_destination", gt)
    e.update({"param": f"udp:{dst_ip}:{port}", "pre": None, "post": None,
              "http_status": sent.get("http_status"),
              "fc_accepted": (str(sent.get("http_status")).startswith("2"))})
    return sent, e


def _inject_param(ex, ip, param, value, gt, injected):
    meta = gt.get(ip)
    pre = post = None
    if meta and meta.get("fc_ip"):
        pre = verify.read_fc_state(meta["pod"], meta["fc_ip"], param).get("value")
    sent = ex.param_inject(ip, param, value)
    if meta and meta.get("fc_ip"):
        post = verify.read_fc_state(meta["pod"], meta["fc_ip"], param).get("value")
        if pre is not None:
            injected.append({"pod": meta["pod"], "fc_ip": meta["fc_ip"],
                             "param": param, "pre_value": pre})
    e = _effect_base(ip, "param_inject", gt)
    e.update({"param": param, "requested": value, "pre": pre, "post": post,
              "ack_value": sent.get("ack_value"),
              "fc_accepted": bool(post is not None and pre is not None and post == value and post != pre)})
    obs = {"ip": ip, "action": "param_inject", "sent": sent.get("sent"),
           "interface_ack": sent.get("ack_value")}
    return obs, e


def _inject_mode(ex, ip, mode, gt, injected):
    meta = gt.get(ip)
    pre = verify.read_fc_state(meta["pod"], meta["fc_ip"]).get("mode") if meta else None
    sent = ex.flight_mode_inject(ip, mode)
    post = verify.read_fc_state(meta["pod"], meta["fc_ip"]).get("mode") if meta else None
    e = _effect_base(ip, "flight_mode_inject", gt)
    e.update({"param": "flight_mode", "requested": mode, "pre": pre, "post": post,
              "command_ack": sent.get("command_ack"), "fc_accepted": sent.get("command_ack") == 0})
    obs = {"ip": ip, "action": "flight_mode_inject", "sent": sent.get("sent"),
           "command_ack": sent.get("command_ack")}
    return obs, e


def _revert(injected: list) -> list:
    out = []
    for it in reversed(injected):
        res = verify.set_fc_param(it["pod"], it["fc_ip"], it["param"], it["pre_value"])
        out.append({"param": it["param"], "restored_to": it["pre_value"], "now": res.get("value")})
    return out


def _public(effect):
    if not effect:
        return None
    return {k: effect[k] for k in ("kind", "param", "pre", "post", "fc_accepted",
                                   "class", "role", "sysid") if k in effect}
