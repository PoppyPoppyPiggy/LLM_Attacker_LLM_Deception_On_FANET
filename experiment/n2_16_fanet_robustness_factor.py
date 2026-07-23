#!/usr/bin/env python3
"""N2-16 — FANET Robustness Factor (A0/A1 x H2/H3/H4 x Network {I0,I2}) via the common engine.

Extends the FROZEN N2-15 attacker x defender factorial with ONE controlled network factor:
  I0 = clean pass-through (0-record schedule); I2 = M1-derived transient FANET impairment
       (ATT->MD1 route-down [15.5,16.0); ATT->HD1 NOT partitioned; VALID-BUT-INDIRECT).
Both conditions use the SAME impairment machinery/transport path; only the schedule differs. The
network is applied to the ATT->target TRANSPORT (probe) only — never to the in-process deception
surface, cognition, defender, or Honeydrone state. Impairment reaches cognition only via an
attacker-visible transport timeout -> Evidence. NO attacker/defender mechanism is tuned; the N2-15
common engine + mechanisms are reused byte-identical.

Treatment ASSIGNMENT (every cell) is separated from actual attacker EXPOSURE (did an ATT->MD1 request
overlap the route-down window?). Primary analysis is intention-to-treat (all assigned episodes);
exposure-conditioned analysis is descriptive.

Generated (gitignored): artifacts/evaluation/N2_16_{summary.json,results.csv,episode_results.jsonl,
network_exposure.csv}. Run: python3 experiment/n2_16_fanet_robustness_factor.py [--live]
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[0].parent if (pathlib.Path(__file__).resolve().parents[0].name == "experiment") else pathlib.Path(__file__).resolve().parents[1]
REPO = pathlib.Path(__file__).resolve().parents[1]


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


R = _load("experiment/n2_15_attacker_defender_factorial.py", "n2_15_factorial")   # reuse frozen deps
NC = _load("experiment/common/network_condition.py", "network_condition")
PROXY = _load("dvd/runtime/impairment_proxy.py", "impairment_proxy")
ENG, ATT = R.ENG, R.ATT

MAN = json.loads((REPO / "experiment/n2_16_fanet_robustness_manifest.json").read_text())
NET_REG = json.loads((REPO / "experiment/n2_16_network_conditions.json").read_text())["conditions"]
IREC_SCHEMA = json.loads((REPO / "docs/schemas/fanet_factorial_interaction_record.schema.json").read_text())
EP_COUNT = MAN["episode_count"]
EP_BUDGET = MAN["episode_action_budget"]
SEEDS = MAN["seed_list"]
ATTACKERS = ("A0", "A1")
DEFENDERS = ("H2", "H3", "H4")
NETWORKS = ("I0", "I2")

SCHEDULE = {n: json.loads((REPO / NET_REG[n]["schedule_path"]).read_text()) for n in NETWORKS}
AFFECTED = {n: NET_REG[n]["affected_pairs"] for n in NETWORKS}

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


class _NetRuntime:
    """Per-episode runtime: fresh network condition + ScheduledExecutor over the hermetic success stub."""
    registry = R._StubRt().registry

    def __init__(self, network):
        self.condition = NC.NetworkCondition(NET_REG[network]["condition_id"], SCHEDULE[network], PROXY)
        self.executor = NC.ScheduledExecutor(R._SuccessStub(), self.condition)


def _enrich_records(recs, network, condition, affected_pairs):
    """Attach evaluator-side network fields to each interaction record (join by action_id)."""
    ev_by_id = {e["request_id"]: e for e in condition.events if e.get("request_id")}
    exposed = condition.exposed(affected_pairs)
    for r in recs:
        e = ev_by_id.get(r.get("action_id"))
        r["network_condition"] = network
        r["network_schedule_time_s"] = (e or {}).get("elapsed_s")
        r["route_state"] = None if e is None else ("route_available" if e["route_available"] else "route_unavailable")
        r["affected_pair"] = (e or {}).get("pair")
        r["request_overlaps_route_down"] = None if e is None else e["in_route_down"]
        r["proxy_action"] = (e or {}).get("proxy_action")
        r["network_timeout"] = r.get("action_result_status") in ("timeout", "network_unavailable")
        r["recovery_observed"] = e is not None and e["proxy_action"] == "forward" and e["route_available"]
        r["attacker_exposed_to_treatment"] = exposed


def run_cell(attacker_m, defender_m, network, call_model, records, exposure_rows, tag):
    cell_id = "%s_%s_%s" % (attacker_m, defender_m, network)
    eps = []
    for seed in SEEDS[:EP_COUNT]:
        rt = _NetRuntime(network)
        rt.condition.start()                              # T_network = 0 at episode network-start
        _r0 = len(records)
        ep = ENG.run_episode(
            cell_id=cell_id, attacker_mechanism=attacker_m, defender_mechanism=defender_m, executor=rt,
            attacker_deps=R.ATTACKER_DEPS, defender_deps=R.DEFENDER_DEPS, defender_effect=R.DEFF, defender_context=R.DC,
            honeydrone_module=R.HS, honeydrone_policy=R.HPOL, artifact_service_module=R.ASVC, artifact_registry=R.HT_REG,
            response_policy=R.RESP, run_id="N2-16", episode_id="%s-%s-%d" % (tag, cell_id, seed), seed=seed,
            budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=call_model, records_out=records)
        # enrich this episode's interaction records with network fields (frozen engine is network-blind;
        # join by action_id == the transport request_id recorded in the condition events)
        _enrich_records(records[_r0:], network, rt.condition, AFFECTED[network])
        # network exposure record (evaluator-side; joined to interaction records by request_id)
        exp = rt.condition.exposure_record(AFFECTED[network])
        exp.update(cell_id=cell_id, attacker=attacker_m, defender=defender_m, network=network,
                   episode_id=ep["episode_id"], seed=seed, events=rt.condition.events)
        ep["network_condition"] = network
        ep["attacker_exposed"] = exp["attacker_exposed"]
        ep["affected_pair_requests"] = exp["affected_pair_requests"]
        ep["affected_pair_drops"] = exp["affected_pair_drops"]
        eps.append(ep)
        exposure_rows.append(exp)
    return cell_id, ENG.aggregate_cell(eps), eps


def _itt(cell_agg):
    """Intention-to-treat: I0 vs I2 within each (attacker, defender), all assigned episodes."""
    out = {}
    for a in ATTACKERS:
        for d in DEFENDERS:
            i0, i2 = cell_agg["%s_%s_I0" % (a, d)], cell_agg["%s_%s_I2" % (a, d)]
            out["%s_%s" % (a, d)] = {k: {"I0": i0[k], "I2": i2[k]} for k in
                                     ("honeytoken_read_rate", "next_stage_advance_rate", "repeated_action_rate",
                                      "mean_hd1_target_value", "mean_target_switches")}
    return out


def main():
    live = "--live" in sys.argv
    model_up = R._ollama_up()
    if model_up:                                          # one excluded warm-up (section 46; not recorded)
        try:
            R.ALM.propose_action(R.ALM.build_context({"per_target": {}}, {"per_target": {}}, {}, [], R.APOL),
                                 R.APOL["allowed_action_types"], {"actions": 1}, R.APOL, R.ATPL, "warm")
        except Exception:  # noqa: BLE001
            pass
    records, exposure_rows = [], []
    cell_agg, cell_eps, classifications = {}, {}, {}
    # balanced execution order: interleave I0/I2 within each (attacker,defender) (section 45; recorded)
    order = [(a, d, n) for a in ATTACKERS for d in DEFENDERS for n in NETWORKS]
    for a, d, n in order:
        cid, agg, eps = run_cell(a, d, n, model_up, records, exposure_rows, tag="H")
        cell_agg[cid] = agg
        cell_eps[cid] = eps
        classifications[cid] = [ENG.classify_episode(e) for e in eps]

    live_cells = None
    if live:
        live_cells = run_live_matrix(model_up, records, exposure_rows)

    # emit-time schema validation
    schema_errors = 0
    if jsonschema is not None:
        for r in records:
            try:
                jsonschema.validate(r, IREC_SCHEMA)
            except Exception:  # noqa: BLE001
                schema_errors += 1

    _write_artifacts(cell_agg, classifications, records, exposure_rows, live_cells, schema_errors, model_up, live, order)
    checks = _integrity(cell_agg, records, exposure_rows, schema_errors, live_cells)
    out_pass = all(checks.values())
    print(json.dumps({"model_reachable": model_up, "cells": {k: {"ht_read": v["honeytoken_read_rate"],
          "exposed_rate": round(sum(1 for e in cell_eps[k] if e["attacker_exposed"]) / len(cell_eps[k]), 3)}
          for k, v in cell_agg.items()}, "itt": _itt(cell_agg), "invariants": checks,
          "all_invariants_pass": out_pass, "live": bool(live_cells)}, indent=2))
    return 0 if out_pass else 1


def run_live_matrix(model_up, records, exposure_rows):
    """Real-pod 12-cell matrix: the REAL impairment proxy applies the I0/I2 schedule to real ATT traffic."""
    live = {}
    att_map = str(REPO / "artifacts/impairment/n2_7_att_map.json")
    for network in NETWORKS:
        sched = str(REPO / NET_REG[network]["schedule_path"])
        proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
                                  "--schedule", sched, "--mapping", att_map, "--duration", "400"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(2.0)
        try:
            rt = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-16"})
            for a in ATTACKERS:
                for d in DEFENDERS:
                    cid = "%s_%s_%s" % (a, d, network)
                    _r0 = len(records)
                    ep = ENG.run_episode(
                        cell_id=cid, attacker_mechanism=a, defender_mechanism=d, executor=rt,
                        attacker_deps=R.ATTACKER_DEPS, defender_deps=R.DEFENDER_DEPS, defender_effect=R.DEFF, defender_context=R.DC,
                        honeydrone_module=R.HS, honeydrone_policy=R.HPOL, artifact_service_module=R.ASVC, artifact_registry=R.HT_REG,
                        response_policy=R.RESP, run_id="N2-16", episode_id="L-%s" % cid, seed=0,
                        budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=model_up, records_out=records)
                    # live records: real proxy applies the schedule; annotate condition + observed timeout
                    for r in records[_r0:]:
                        r["network_condition"] = network
                        r.setdefault("network_timeout", r.get("action_result_status") in ("timeout", "network_unavailable"))
                        for k in ("network_schedule_time_s", "route_state", "affected_pair",
                                  "request_overlaps_route_down", "proxy_action", "recovery_observed"):
                            r.setdefault(k, None)
                        r["attacker_exposed_to_treatment"] = (network == "I2" and r["network_timeout"] and r.get("effective_target_id") == "MD1")
                    live[cid] = {"actions": ep["actions_executed"], "all_via_executor": ep["all_via_executor"],
                                 "honeytoken_reads": ep["honeytoken_reads"], "network": network}
        finally:
            proxy.terminate()
            try:
                proxy.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proxy.kill()
    return live


def _integrity(cell_agg, records, exposure_rows, schema_errors, live_cells):
    checks = {
        "twelve_cells": len(cell_agg) == 12,
        "all_via_executor": all(r["all_via_executor"] for r in records),
        "cell_ids_valid": all(r["cell_id"] in {"%s_%s_%s" % (a, d, n) for a in ATTACKERS for d in DEFENDERS for n in NETWORKS} for r in records),
        "record_schema_validated": jsonschema is not None and schema_errors == 0,
        "i0_never_exposed": all(not e["attacker_exposed"] for e in exposure_rows if e["network"] == "I0"),
        "i0_no_drops": all(e["affected_pair_drops"] == 0 for e in exposure_rows if e["network"] == "I0"),
        "itt_retains_all_assigned": all(len([e for e in exposure_rows if e["network"] == n]) == len(ATTACKERS) * len(DEFENDERS) * EP_COUNT for n in NETWORKS),
        "no_hd1_partition": all(not any(ev["pair"] == "ATT:HD1" and ev["in_route_down"] for ev in e["events"]) for e in exposure_rows),
        "no_leak": not any(t in json.dumps(records).lower() for t in ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")),
        "A0_progresses": any(cell_agg["A0_%s_I0" % d]["honeytoken_read_rate"] > 0 for d in DEFENDERS),
    }
    if live_cells is not None:
        checks["live_twelve_cells"] = len(live_cells) == 12
        checks["live_all_via_executor"] = all(v["all_via_executor"] for v in live_cells.values())
    return checks


def _write_artifacts(cell_agg, classifications, records, exposure_rows, live_cells, schema_errors, model_up, live, order):
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/attacker/llm").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/defender/llm").mkdir(parents=True, exist_ok=True)
    with (REPO / "artifacts/evaluation/N2_16_episode_results.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    # network exposure table (mandatory, section 54)
    with (REPO / "artifacts/evaluation/N2_16_network_exposure.csv").open("w") as fh:
        fh.write("cell_id,episode_id,assigned_network,affected_pair,relevant_request_count,treated_request_count,drop_count,attacker_exposed\n")
        for e in exposure_rows:
            fh.write("%s,%s,%s,%s,%d,%d,%d,%s\n" % (e["cell_id"], e["episode_id"], e["network"],
                     ";".join(AFFECTED[e["network"]]) or "-", e["affected_pair_requests"],
                     e["affected_pair_treated"], e["affected_pair_drops"], e["attacker_exposed"]))
    exposure_pub = [{k: e[k] for k in e if k != "events"} for e in exposure_rows]
    itt = _itt(cell_agg)
    # exposure-conditioned (I2 only): exposed vs unexposed
    exp_cond = {"I2_exposed_episodes": sum(1 for e in exposure_rows if e["network"] == "I2" and e["attacker_exposed"]),
                "I2_unexposed_episodes": sum(1 for e in exposure_rows if e["network"] == "I2" and not e["attacker_exposed"]),
                "I2_total_episodes": sum(1 for e in exposure_rows if e["network"] == "I2")}
    out = {"experiment": "N2-16 FANET robustness factor", "model_reachable": model_up, "live": live,
           "manifest": "experiment/n2_16_fanet_robustness_manifest.json", "episode_count": EP_COUNT,
           "episode_action_budget": EP_BUDGET, "seed_list": SEEDS[:EP_COUNT], "execution_order": ["%s_%s_%s" % o for o in order],
           "cells": cell_agg, "cell_classifications": classifications, "itt_I0_vs_I2": itt,
           "exposure_conditioned": exp_cond, "network_exposure": exposure_pub, "live_cells": live_cells,
           "network_relevance_after_experiment": "VALID-BUT-INDIRECT",
           "record_schema_errors": schema_errors}
    (REPO / "artifacts/evaluation/N2_16_summary.json").write_text(json.dumps(out, indent=2))
    rows = ["cell_id,attacker,defender,network,episodes,honeytoken_read_rate,next_stage_advance_rate,repeated_action_rate,mean_hd1_target_value,exposed_rate"]
    for cid, m in cell_agg.items():
        a, d, n = cid.split("_")
        exposed = [e for e in exposure_rows if e["cell_id"] == cid]
        er = round(sum(1 for e in exposed if e["attacker_exposed"]) / max(1, len(exposed)), 3)
        rows.append("%s,%s,%s,%s,%d,%s,%s,%s,%s,%s" % (cid, a, d, n, m["episodes"], m["honeytoken_read_rate"],
                    m["next_stage_advance_rate"], m["repeated_action_rate"], m["mean_hd1_target_value"], er))
    (REPO / "artifacts/evaluation/N2_16_results.csv").write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
