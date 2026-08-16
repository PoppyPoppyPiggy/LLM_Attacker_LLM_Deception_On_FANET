#!/usr/bin/env python3
"""The axes that are decided by the repository rather than by a live plane, plus the roll-ups.

`make fanet-verdicts RUN_ID=<id>`

THREE THINGS ARE MEASURED HERE
  MAKE_ENTRYPOINT_VERDICT     one project Makefile, the required targets present, no `all`,
                              no evidence-destroying `clean`
  CONFIG_CONSISTENCY_VERDICT  the node set agrees across the canonical files, and no FANET
                              address, MAC or coordinate is hardcoded outside them
  PHY_RATE_FIDELITY           what the installed wmediumd's PER model does with the 2.4 GHz
                              CCK rates, read from its source

AND THE ROLL-UPS ARE COMPUTED, NOT ASSERTED
`STATIC_FANET_BASELINE_READY` is a conjunction over other axes in the SAME run's verdict.json.
Writing it by hand is how a summary comes to disagree with its own evidence, so it is derived:
every required axis must be PASS, and a missing axis counts as not satisfied rather than as
absent from the conjunction.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

import fanet_evidence as fev
import yaml

REPO = fev.REPO
REQUIRED_TARGETS = ("help", "fanet-preflight", "fanet-bootstrap", "fanet-up", "fanet-status",
                    "fanet-f1", "fanet-f2", "fanet-f3", "fanet-test", "fanet-down",
                    "fanet-recover", "fanet-baseline", "fanet-evidence-verify")

# §16 A and B, as conjunctions over this run's own axes.
STATIC_REQUIRED = ("RADIO_BOOTSTRAP_VERDICT", "NODE_MAPPING_VERDICT", "WMEDIUMD_VERDICT",
                   "IBSS_VERDICT", "OLSR_VERDICT", "FANET_F1_VERDICT", "FANET_F2_VERDICT",
                   "FANET_F3_VERDICT", "MANAGEMENT_BYPASS_VERDICT", "CLEANUP_VERDICT",
                   "EVIDENCE_INTEGRITY_VERDICT")
DYNAMIC_REQUIRED = ("STATIC_FANET_BASELINE_READY", "MEDIUM_RUNTIME_API",
                    "MOBILITY_LINK_CHANGE", "MOBILITY_ROUTE_CHANGE",
                    "H1_RELAY_TRANSITION", "H2_OUTAGE_RECOVERY", "COLD_LIFECYCLE_X2")


def make_entrypoint() -> dict:
    mk = REPO / "Makefile"
    body = mk.read_text()
    # The -print must apply to the whole -name group, not just the last alternative: without
    # the parentheses this found nothing and reported "0 project makefiles", which would have
    # passed a repository that had ten of them.
    found = subprocess.run(
        ["find", str(REPO), "-path", f"{REPO}/.git", "-prune", "-o",
         "(", "-name", "Makefile", "-o", "-name", "GNUmakefile", "-o", "-name", "makefile",
         "-o", "-name", "*.mk", ")", "-print"],
        capture_output=True, text=True).stdout.split()
    project_makefiles = [f for f in found if "/archive/" not in f]
    targets = set(re.findall(r"^([A-Za-z0-9_.-]+):", body, re.M))
    missing = [t for t in REQUIRED_TARGETS if t not in targets]
    has_all = "all" in targets
    # A `clean` that removes evidence is forbidden; a narrow one is not. Judged by what the
    # recipe touches, not by the name.
    dangerous_clean = []
    for m in re.finditer(r"^(clean[A-Za-z0-9_.-]*):(.*?)(?=^\S|\Z)", body, re.M | re.S):
        recipe = m.group(2)
        if re.search(r"rm\s+-rf?\s+.*(logs|results|data|evidence)", recipe):
            dangerous_clean.append(m.group(1))
    ok = not missing and not has_all and not dangerous_clean and len(project_makefiles) == 1
    return {"state": "PASS" if ok else "FAIL",
            "value": f"targets_missing={len(missing)} project_makefiles="
                     f"{len(project_makefiles)} all_target={has_all}",
            "project_makefiles": project_makefiles, "missing_targets": missing,
            "has_all_target": has_all, "evidence_destroying_clean": dangerous_clean}


def config_consistency() -> dict:
    sc = yaml.safe_load((REPO / "config/wireless_scenario.yaml").read_text())
    pm = yaml.safe_load((REPO / "config/platform_map.yaml").read_text())
    sn = yaml.safe_load((REPO / "config/swarm_nodes.yaml").read_text())
    scenario_nodes = set(sc["nodes"])
    platform_nodes = set(pm["nodes"])
    swarm_nodes = {n["id"] for n in sn["nodes"]}
    agree = scenario_nodes == platform_nodes == swarm_nodes
    sysids = {n: pm["nodes"][n]["sysid"] for n in platform_nodes}
    dup_sysids = len(set(sysids.values())) != len(sysids)
    ips = {sc["nodes"][n]["fanet_ip"] for n in scenario_nodes}
    ips |= {sc["gcs"]["fanet_ip"], sc["attacker_ingress"]["fanet_ip"]}
    dup_ips = len(ips) != len(scenario_nodes) + 2

    # Hardcoded FANET facts outside config/. Comments are excluded: a docstring quoting an
    # address is documentation, while a code path containing one is a second source of truth.
    subnet = sc["network"]["subnet"].rsplit(".", 2)[0]
    hard = []
    for path in list((REPO / "scripts").rglob("*.py")) + list((REPO / "src").rglob("*.py")):
        rel = str(path.relative_to(REPO))
        # Attacker-owned files are out of this unit's scope and are read-only here; their
        # contents are neither judged nor listed as a FANET config defect.
        if "/archive/" in str(path) or rel.startswith(("scripts/a1_",
                                                       "src/honeydrone/attacker/")):
            continue
        src = path.read_text(errors="ignore")
        # DOCSTRINGS ARE PROSE, NOT A SECOND SOURCE OF TRUTH. The first version scanned every
        # line with only `#` stripped, so a module docstring explaining why an address matters
        # was reported as that address being hardcoded — two false findings out of two.
        skip: set[int] = set()
        try:
            import ast
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                     ast.AsyncFunctionDef)):
                    doc = node.body[0] if node.body else None
                    if isinstance(doc, ast.Expr) and isinstance(doc.value, ast.Constant) \
                            and isinstance(doc.value.value, str):
                        skip.update(range(doc.lineno, (doc.end_lineno or doc.lineno) + 1))
        except SyntaxError:
            pass
        for i, line in enumerate(src.splitlines(), 1):
            if i in skip:
                continue
            code = line.split("#", 1)[0]
            if re.search(rf"{re.escape(subnet)}\.\d+", code) or sc["radio"]["bssid"] in code:
                hard.append(f"{rel}:{i}")
    ok = agree and not dup_sysids and not dup_ips and not hard
    return {"state": "PASS" if ok else "FAIL",
            "value": f"nodes_agree={agree} hardcoded_outside_config={len(hard)}",
            "scenario_nodes": sorted(scenario_nodes),
            "platform_nodes": sorted(platform_nodes),
            "swarm_nodes": sorted(swarm_nodes),
            "duplicate_sysids": dup_sysids, "duplicate_fanet_ips": dup_ips,
            "hardcoded_fanet_facts_outside_config": hard}


def phy_rate_fidelity() -> dict:
    """What the medium model does with the 2.4 GHz CCK rates, from the pinned source (§10)."""
    tc = yaml.safe_load((REPO / "config/toolchain.yaml").read_text())["wmediumd"]
    per = pathlib.Path(tc["source"]) / "wmediumd/per.c"
    if not per.is_file():
        return {"state": "NOT_MEASURED", "value": "wmediumd source not present"}
    body = per.read_text()
    approximates_cck = bool(re.search(r"not OFDM rate", body))
    m = re.search(r"if \(freq > (\d+)\)\s*\n?\s*index \+= (\d+);", body)
    offset = {"freq_threshold": int(m.group(1)), "index_offset": int(m.group(2))} if m else None
    low = re.findall(r"\{\s*\.mbps = (\d+),", body)[:4]
    return {"state": "LIMITED",
            "value": "CCK/DSSS rates use the closest OFDM modulation and FEC; at 2412 MHz no "
                     "index offset is applied, so rate indices 0-3 map to those entries",
            "source": str(per), "cck_rates_in_table": low,
            "approximation_documented_in_source": approximates_cck,
            "index_offset_rule": offset,
            "not_usable_for": ["real UAV RF performance", "real 2.4 GHz PER",
                               "throughput generalisation", "range generalisation"],
            "does_not_block": ["L2 isolation", "neighbour formation", "2-hop route",
                               "MAVLink delivery", "relay provenance"]}


def omnet_classification(run_id: str) -> dict:
    """Read the OMNeT stage's own evidence if this run produced one; never guess."""
    stage = fev.ROOT / run_id
    hits = sorted(stage.glob("*omnet*/*/fanet-omnet-*.json"))
    if not hits:
        return {"state": "NOT_STARTED", "value": None}
    doc = json.loads(hits[-1].read_text())
    coupled = bool(doc.get("coupling", {}).get("wired"))
    return {"state": "NOT_IMPLEMENTED" if not coupled else "PASS",
            "value": "COUPLED_EMULATION" if coupled else "OFFLINE_SIMULATION",
            "evidence": str(hits[-1])}


def rollups(v: dict) -> dict:
    def all_pass(keys):
        return {k: (v.get(k) or {}).get("state", "NOT_STARTED") for k in keys}
    st = all_pass(STATIC_REQUIRED)
    dy = all_pass(DYNAMIC_REQUIRED)
    static_ok = all(s == "PASS" for s in st.values())
    dynamic_ok = all(s == "PASS" for s in dy.values())
    return {
        "STATIC_FANET_BASELINE_READY": {
            "state": "PASS" if static_ok else "BLOCKED",
            "value": str(static_ok).lower(),
            "unmet": sorted(k for k, s in st.items() if s != "PASS")},
        "DYNAMIC_FANET_ENVIRONMENT_READY": {
            "state": "PASS" if dynamic_ok else "BLOCKED",
            "value": str(dynamic_ok).lower(),
            "unmet": sorted(k for k, s in dy.items() if s != "PASS")},
        "FANET_ENVIRONMENT_COMPLETE": {
            "state": "PASS" if (static_ok and dynamic_ok) else "BLOCKED",
            "value": str(static_ok and dynamic_ok).lower()},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    a = ap.parse_args()
    run_id = fev.os.environ["WF_RUN_ID"]
    started = fev.datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    verdicts = {
        "MAKE_ENTRYPOINT_VERDICT": make_entrypoint(),
        "CONFIG_CONSISTENCY_VERDICT": config_consistency(),
        "PHY_RATE_FIDELITY": phy_rate_fidelity(),
        "OMNET_CLASSIFICATION": omnet_classification(run_id),
    }
    d = fev.stage_from_env()
    fev.ev.write_json(d, "static_axes.json", verdicts)
    for k, v in verdicts.items():
        v.setdefault("evidence", str(d / "static_axes.json"))

    # The roll-ups read the run's verdicts INCLUDING the ones just computed, so write once,
    # re-read the merged file, then write the conjunction.
    fev.write_verdict(d, run_id=run_id,
                      profile=fev.os.environ.get("WF_PROFILE", "static-2hop"),
                      verdicts=verdicts, started_at=started)
    merged = json.loads((fev.ROOT / run_id / "verdict.json").read_text())["verdicts"]
    roll = rollups(merged)
    for k, v in roll.items():
        v["evidence"] = str(fev.ROOT / run_id / "verdict.json")
    fev.merge_run_verdict(run_id, {
        "verdicts": roll, "stage": d.parent.name, "attempt_id": d.name,
        "started_at": started, "profile": fev.os.environ.get("WF_PROFILE", "static-2hop"),
        "git": fev.git_state(), "boot_id": fev.runtime_state()["boot_id"],
        "ended_at": fev.datetime.datetime.now().astimezone().isoformat(timespec="seconds")})
    fev.ev.write_json(d, "rollups.json", roll)
    fev.seal(d)

    for k, v in {**verdicts, **roll}.items():
        print(f"  {v['state']:<16} {k} = {v.get('value')}")
        if v.get("unmet"):
            print(f"                   unmet: {', '.join(v['unmet'])}")
    print(f"\nVERIFY target=fanet-verdicts run_id={run_id}")
    print(f"EVIDENCE={d}")
    print(f"RESULT=FANET-VERDICTS:{roll['STATIC_FANET_BASELINE_READY']['state']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
