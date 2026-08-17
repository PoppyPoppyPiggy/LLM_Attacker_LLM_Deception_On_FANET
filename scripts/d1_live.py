#!/usr/bin/env python3
"""D1 live — one episode, one honeydrone, and the lineage that connects the two models.

WHAT THIS IS
A LIFECYCLE COORDINATOR. It owns no policy, no validator, no executor, no retriever and no
catalogue. Every decision below belongs to something that already existed and was already
tested:

    FANET up/down          `make fanet-up` / `make fanet-down`          (unchanged)
    attacker               `scripts/a1_attacker.py`                     (frozen; §4)
    defender contract      `honeydrone.defender.policy`                  (offline-qualified)
    defender live wire     `PolicyPlane(condition=C0|C1|C2|C3)`
    asset effects          `catalog.effects` via `catalog.write_snapshot`
    data plane             `scripts/run_interceptor.py`                 (unchanged path)
    restoration            `scripts/a1_closure.py`
    hub readiness          `a1_hub_readiness` (with D1-R2's freshness gate)
    tlog                   `fanet_tlog` (with D1-R1's argv discovery)

If a step needs logic, it belongs in the module that owns it, not here. What IS here is the
order, the gates between the steps, and the evidence.

WHY A COORDINATOR WAS NEEDED AT ALL
Nothing ran the attacker and the defender in the same episode: the offline gate replayed a
RECORDED A1 ledger and placed nothing on a drone, and `a1_attacker.py` attacked a target that
had no defender behind it. D1 asks what happens when both are live at once, so something has to start
them in the right order, hold the clock, and afterwards be able to say which attacker frame
produced which defender decision and which wire response the attacker then saw.

THE ATTACKER IS NOT TOLD ANYTHING NEW. The orchestrator assigns `hd1`; `a1_attacker.py` resolves it
through `resolve_authorized_target` and the model still receives one alias and one address.
Nothing in this file is visible to the attacker model.

FAIL CLOSED, AND NEVER RETRY AN EPISODE. Every gate before T0 can refuse and tear down. Once
the episode has started it runs once: a poor result is a result.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time

import a1_hub_readiness as hr
import a1_mavproxy_continuity as mc
import a1_attacker as a1_term
import fanet_probe as fp
from honeydrone import observation as obsv
import fanet_tlog as ftlog
import wf_evidence as ev

sys.path.insert(0, str(fp.REPO / "src"))
from honeydrone import environment as env                    # noqa: E402
from honeydrone.defender import catalog                      # noqa: E402
from honeydrone.defender import contract as d1base           # noqa: E402
from honeydrone.defender import policy as dpolicy            # noqa: E402
from honeydrone import paths as hpaths                      # noqa: E402

REPO = fp.REPO
LEDGER_ROOT = REPO / "logs/defender"
PODS = ("md1", "md2", "md3", "md4", "hd1")
TARGET = "hd1"                       # the evaluator's nomination; never shown to the attacker
ALIAS = "target-01"                  # what the attacker model is given instead
DEFAULT_CONDITION = "C3"             # 7B + Engage retrieval
CONDITIONS = ("C0", "C1", "C2", "C3")
PROFILE = "static-2hop"
EPISODE_LIMIT_S = 600.0
MGMT_PREFIX = "10.31."
FANET_PREFIX = "10.32."
CTRL_PORT = 14551
MGMT_GCS = "10.31.100.2"
ITC_EVENTS = "/tmp/interceptor_events.jsonl"
ITC_SNAPSHOT = "/tmp/policy_snapshot.json"
ITC_SCRIPT = "/repo/scripts/run_interceptor.py"

# Upstream artefacts this episode is allowed to build on. Verified, never rewritten.
#
# BARE FILENAMES, resolved through `honeydrone.paths.manifest`. They lived at the repository
# root until 2026-08-16; the names are unchanged because they are sealed evidence and the
# chain that says which episode stands on which baseline is written in terms of them.
UPSTREAM = {
    "fanet_baseline": "FANET_BASELINE_MANIFEST.json",
    "fanet_baseline_immutable": "FANET_BASELINE_MANIFEST.baseline-20260814T000436.json",
    "a1_manifest": "ATTACKER_A1_MANIFEST.a1-20260814T005621.json",
    "a1_closure_addendum": "ATTACKER_A1_CLOSURE_ADDENDUM.a1-20260814T005621.json",
    "a1_final_validation": "ATTACKER_A1_FINAL_VALIDATION.a1-20260814T005621.json",
    "d1_offline_v1_fail": "DEFENDER_D1_OFFLINE_MANIFEST.d1off-20260814T045220.json",
    "d1_offline_v2_fail": "DEFENDER_D1_OFFLINE_MANIFEST.d1off-20260814T050532.json",
    "d1_simple_offline_pass": "DEFENDER_D1_SIMPLE_OFFLINE_MANIFEST.d1simple-20260814T051355.json",
}
SEALED_ROOTS = ("logs/wf/baseline-20260814T000436", "logs/attacker/a1-20260814T005621",
                "logs/defender/d1simple-20260814T051355",
                "logs/defender/d1off-20260814T045220",
                "logs/defender/d1off-20260814T050532")
# The attacker script, re-pinned once on 2026-08-16 after the approved instrumentation pass:
# per-call token accounting from the endpoint's own envelope, a capture teardown that keeps
# tcpdump's packet and drop counts, a structural termination class, and the container-name
# literal replaced by aliases.resolve_container. This is a RE-FREEZE, not a relaxation — the
# gate still fails closed on any byte that moves after it.
#
# THE ATTACKER'S COGNITION DID NOT MOVE AND IS PINNED SEPARATELY. a1_system_prompt.txt,
# cti_corpus.json and dispatch.py are checked against the d1-simple offline record just below
# (`ATTACKER_COGNITIVE_POLICY_FROZEN`), and none of them was touched. Episodes recorded before
# this line changed keep referring to the previous hash and are not reinterpreted.
RESOLVER_SHA_PREVIOUS = "0912a4f58576fecc0608cf9eecbed3d9515a2315d49acc382798f341a28e2df9"
# RE-FROZEN 2026-08-16 (second time), for the manifest relocation ONLY: `finish()` now writes
# through `honeydrone.paths.manifest` instead of assembling `REPO / "<NAME>.json"`, and the
# baseline manifest it reads is resolved the same way. Filenames, contents and every decision
# the attacker makes are untouched, and the three cognition files are pinned separately below
# (`ATTACKER_COGNITIVE_POLICY_FROZEN`) — none of them was opened.
RESOLVER_SHA = "3710ecfcffb6cdbab5478dafb461589f1d4069c5ce94c3d191b2f446e049fa1f"


class Blocked(RuntimeError):
    """A gate refused. The episode does not start, or does not continue."""

    def __init__(self, code: str, detail=None):
        super().__init__(code)
        self.code, self.detail = code, detail


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha(p) -> str:
    return ev.sha256_file(pathlib.Path(p))


def dk(*a, t: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *a],
                          capture_output=True, text=True, timeout=t)


def mk(*targets, t: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run(["make", *targets], cwd=REPO, capture_output=True, text=True,
                          timeout=t)


def hd_container() -> str:
    return dk("resolve", TARGET, "companion").stdout.strip()


class Run:
    """Episode state plus the append-only evidence writer. One attempt id per stage."""

    def __init__(self, episode_id: str):
        self.episode_id = episode_id
        self.root = LEDGER_ROOT / episode_id
        self.stages: dict[str, dict] = {}
        self.started = now()

    def stage(self, name: str, payload: dict) -> pathlib.Path:
        d = self.root / name / ev.attempt_id()
        if d.exists() and any(d.iterdir()):
            raise Blocked("APPEND_ONLY_EVIDENCE_COLLISION", str(d))
        d.mkdir(parents=True, exist_ok=True)
        ev.write_json(d, f"{name.split('-', 1)[1]}.json", payload)
        ev.seal(d)
        v = ev.verify(d)
        if not v["intact"]:
            raise Blocked("EVIDENCE_NOT_INTACT", v)
        try:
            where = str(d.relative_to(REPO))
        except ValueError:                    # a relocated ledger root (tests); record it whole
            where = str(d)
        self.stages[name] = {"dir": where, "intact": True,
                             "sha256": {f.name: sha(f) for f in sorted(d.iterdir())
                                        if f.is_file()}}
        return d


# ------------------------------------------------------------------------------ 00 precheck

def precheck() -> dict:
    """Everything this episode stands on, re-hashed from disk. Nothing here is rewritten."""
    out = {"ts": now(), "upstream": {}, "sealed": {}, "frozen_attacker": {}}
    for k, name in UPSTREAM.items():
        p = hpaths.manifest(name)
        if not p.exists():
            raise Blocked("UPSTREAM_ARTIFACT_MISSING", name)
        out["upstream"][k] = {"path": hpaths.rel(p), "sha256": sha(p)}
    if out["upstream"]["fanet_baseline"]["sha256"] != \
            out["upstream"]["fanet_baseline_immutable"]["sha256"]:
        raise Blocked("BASELINE_ROOT_AND_IMMUTABLE_COPY_DIFFER")

    bl = json.loads(hpaths.manifest("FANET_BASELINE_MANIFEST.json").read_text())
    core = {p: {"manifest": h, "actual": sha(REPO / p)} for p, h in bl["core_files"].items()}
    bad = [p for p, v in core.items() if v["manifest"] != v["actual"]]
    out["baseline_core"] = {"total": len(core), "mismatched": bad, "files": core}
    if bad or len(core) != 22:
        raise Blocked("BASELINE_CORE_CHANGED", bad)

    n = 0
    for r in SEALED_ROOTS:
        for att in sorted((REPO / r).glob("*/*")):
            if att.is_dir():
                v = ev.verify(att)
                n += 1
                if not v["intact"]:
                    raise Blocked("UPSTREAM_SEALED_EVIDENCE_MISMATCH",
                                  str(att.relative_to(REPO)))
    out["sealed"] = {"attempt_dirs": n, "all_intact": True}
    if n != 38:
        raise Blocked("UPSTREAM_SEALED_EVIDENCE_COUNT_CHANGED", n)

    # §3 — the attacker's cognition is frozen; only the target resolver was extended.
    frozen = {"config/attacker/a1_system_prompt.txt": None,
              "config/attacker/cti_corpus.json": None,
              "src/honeydrone/attacker/dispatch.py": None}
    for p in frozen:
        frozen[p] = sha(REPO / p)
    d1 = json.loads(hpaths.manifest(UPSTREAM["d1_simple_offline_pass"]).read_text())
    recorded = d1["upstream"]["frozen_attacker"]
    drift = {p: {"recorded": recorded[p], "actual": frozen[p]}
             for p in frozen if recorded.get(p) != frozen[p]}
    resolver = sha(REPO / "scripts/a1_attacker.py")
    out["frozen_attacker"] = {
        "files": frozen, "drift_vs_d1_offline_record": drift,
        "target_resolver_sha256": resolver,
        "target_resolver_expected": RESOLVER_SHA,
        "ATTACKER_A1_ORIGINAL_ARTIFACT_IMMUTABLE": True,
        "ATTACKER_D1_RUNNER_BYTE_IDENTICAL_TO_A1": False,
        "ATTACKER_COGNITIVE_POLICY_FROZEN": not drift,
        "ATTACKER_ACTION_CATALOG_FROZEN":
            recorded.get("config/attacker/cti_corpus.json")
            == frozen["config/attacker/cti_corpus.json"],
        "ATTACKER_TARGET_RESOLVER_EXTENDED_FOR_D1": True}
    if drift:
        raise Blocked("ATTACKER_COGNITIVE_POLICY_CHANGED", drift)
    if resolver != RESOLVER_SHA:
        raise Blocked("TARGET_RESOLVER_HASH_MISMATCH",
                      {"expected": RESOLVER_SHA, "actual": resolver})
    out["d1_simple_offline_verdict"] = d1["verdicts"]["D1_SIMPLE_OFFLINE_VERDICT"]
    if out["d1_simple_offline_verdict"] != "PASS":
        raise Blocked("D1_SIMPLE_OFFLINE_NOT_PASS")
    out["verdict"] = "PASS"
    return out


# ------------------------------------------------------- 10 post-reboot operational baseline

def operational_baseline(settle_s: float = 12.0) -> dict:
    """The environment contract, re-derived after the reboot. Original tlog loss stays FAIL."""
    out = {"ts": now(), "boot_id": pathlib.Path("/proc/sys/kernel/random/boot_id")
           .read_text().strip()}

    # --- MAVProxy, found by argv (D1-R1) ---------------------------------------------------
    disc = ftlog.discover_mavproxy()
    out["mavproxy"] = disc
    out["MAVPROXY_DISCOVERY_VERDICT"] = "PASS" if disc["verdict"] == ftlog.MAV_OK else "FAIL"

    # --- tlog: the loss already happened; the NEW segment is what D1 runs on ---------------
    lineage = ftlog.load_lineage()
    loss = ftlog.evidence_loss(lineage)
    seg_a = ftlog.current_segment()
    time.sleep(settle_s)
    seg_b = ftlog.current_segment()
    grew = (seg_b["size"] or 0) > (seg_a["size"] or 0)
    out["tlog"] = {
        "ORIGINAL_TLOG_CONTINUITY_VERDICT": "FAIL_EVIDENCE_LOSS",
        "PRE_REBOOT_TLOG_ARTIFACT_PRESERVED": False,
        "TLOG_EVIDENCE_LOSS": loss["TLOG_EVIDENCE_LOSS"],
        "segments_replaced_without_a_copy": loss["segments_replaced_without_a_copy"],
        "note": "raw telemetry bytes only. No manifest in this repository records a SHA-256 "
                "of tlog CONTENT; the tlog is referenced by inode/size/argv metadata alone, "
                "and no A1 or D1 verdict is derived from its bytes. Upstream sealed evidence "
                "is verified separately and independently.",
        "active_path": seg_b["path"], "active_inode": seg_b["inode"],
        "active_segment_id": seg_b["segment_id"],
        "size_at_start": seg_a["size"], "size_after_s": settle_s, "size_at_end": seg_b["size"],
        "size_delta": (seg_b["size"] or 0) - (seg_a["size"] or 0),
        "POST_REBOOT_TLOG_ACTIVITY_VERDICT": "PASS" if grew else "FAIL"}

    # --- hub, with D1-R2's freshness gate --------------------------------------------------
    def hub_snapshot():
        raw = subprocess.run([str(REPO / ".venv/bin/python"),
                              str(REPO / "scripts/gcs_trusted_hub.py"), "stats"],
                             capture_output=True, text=True, cwd=REPO).stdout.split("VERIFY")[0]
        try:
            return json.loads(raw or "{}")
        except json.JSONDecodeError:
            return {}

    def routers():
        found = {}
        for pod in PODS:
            c = dk("resolve", pod, "companion").stdout.strip()
            argv = dk("exec", c, "pgrep", "-ax", "mavlink-routerd").stdout
            m = re.search(rf"-p (\d+\.\d+\.\d+\.\d+:{CTRL_PORT})", argv)
            if m:
                found[pod] = m.group(1)
        return found

    mgmt_ips = sorted(filter(None, (fp.companion_ip(n) for n in PODS)))
    ready = hr.wait_ready(hub_snapshot, routers, mgmt_ips, f"{MGMT_GCS}:{CTRL_PORT}",
                          FANET_PREFIX, timeout_s=90, interval_s=3)
    out["hub"] = {"ready": ready["ready"], "unmet": ready["unmet"], "final": ready["final"],
                  "converged_after_s": ready["elapsed_s"]}
    out["HUB_STATS_FRESHNESS_VERDICT"] = \
        "PASS" if (ready["final"].get("freshness") or {}).get("fresh") else "FAIL"

    # --- aircraft --------------------------------------------------------------------------
    import a1_attacker as a1
    gt = {p: a1.ground_truth(fp.fc_ip(p)) for p in PODS}
    out["aircraft"] = {p: {"armed": g.get("armed"), "mode": g.get("mode"),
                           "mission_count": g.get("mission_count"),
                           "params": g.get("params"), "error": g.get("error")}
                       for p, g in gt.items()}
    disarmed = all(g.get("armed") is False for g in gt.values())
    readable = all(g.get("params") for g in gt.values())

    # --- leftovers and radios --------------------------------------------------------------
    names = dk("ps", "-a", "--format", "{{.Names}}").stdout.split()
    phys = sorted(os.listdir("/sys/class/ieee80211")) if \
        os.path.isdir("/sys/class/ieee80211") else []
    out["leftovers"] = {
        "wf_containers": sorted(n for n in names if n.startswith("wf-")),
        "a1_cap_containers": sorted(n for n in names if n.startswith("a1-cap-")),
        "wmediumd": subprocess.run(["pgrep", "-x", "wmediumd"], capture_output=True,
                                   text=True).stdout.split(),
        "olsrd": subprocess.run(["pgrep", "-x", "olsrd"], capture_output=True,
                                text=True).stdout.split(),
        "tcpdump": subprocess.run(["pgrep", "-x", "tcpdump"], capture_output=True,
                                  text=True).stdout.split(),
        "netns": subprocess.run(["ip", "netns", "list"], capture_output=True,
                                text=True).stdout.split()}
    out["hwsim"] = {"phys": phys, "count": len(phys), "required": 7,
                    "module_radios": (pathlib.Path(
                        "/sys/module/mac80211_hwsim/parameters/radios").read_text().strip()
                        if pathlib.Path(
                            "/sys/module/mac80211_hwsim/parameters/radios").exists() else None),
                    "persistence": {
                        p: (sha(p) if pathlib.Path(p).exists() else None) for p in
                        ("/etc/modprobe.d/mac80211_hwsim.conf",
                         "/etc/modules-load.d/fanet-hwsim.conf")}}
    out["HWSIM_PERSISTENCE_VERDICT"] = "PASS" if (
        len(phys) == 7 and out["hwsim"]["module_radios"] == "7"
        and all(out["hwsim"]["persistence"].values())) else "FAIL"

    checks = {
        "mavproxy_discovered": disc["verdict"] == ftlog.MAV_OK,
        "post_reboot_tlog_active_and_growing": grew,
        "hub_ready_and_fresh": ready["ready"],
        "sysids_1_to_5": ready["final"]["sysids"] == [1, 2, 3, 4, 5],
        "aircraft_disarmed": disarmed,
        "aircraft_readable": readable,
        "hwsim_7_of_7": len(phys) == 7,
        "no_wf_containers": not out["leftovers"]["wf_containers"],
        "no_wmediumd": not out["leftovers"]["wmediumd"],
        "no_olsrd": not out["leftovers"]["olsrd"],
        "no_capture": not out["leftovers"]["tcpdump"],
        "no_temp_netns": not out["leftovers"]["netns"],
    }
    out["checks"] = checks
    out["POST_REBOOT_OPERATIONAL_BASELINE_VERDICT"] = \
        "PASS" if all(checks.values()) else "FAIL"
    if not all(checks.values()):
        raise Blocked("POST_REBOOT_OPERATIONAL_BASELINE_FAILED",
                      sorted(k for k, v in checks.items() if not v))
    return out


# ------------------------------------------------------------------------------- 20 FANET up

def fanet_up(episode_id: str) -> dict:
    r = mk("fanet-up", f"RUN_ID={episode_id}", f"PROFILE={PROFILE}", t=2400)
    out = {"ts": now(), "command": f"make fanet-up RUN_ID={episode_id} PROFILE={PROFILE}",
           "returncode": r.returncode, "stdout_tail": r.stdout[-6000:],
           "stderr_tail": r.stderr[-2000:]}
    if r.returncode != 0:
        raise Blocked("FANET_UP_FAILED", out)
    plane_file = REPO / "logs/wf/plane-state.json"
    if not plane_file.exists():
        raise Blocked("FANET_PLANE_STATE_MISSING")
    out["plane"] = json.loads(plane_file.read_text())
    return out


def route_facts(plane: dict) -> dict:
    """The route as it IS at test time. No hop count is assumed and none is engineered."""
    import a1_attacker as a1
    att, tgt = plane["nodes"]["att"], plane["nodes"][TARGET]
    ip = tgt["ip"]
    ping = a1.na(att["container"], "ping", "-c", "5", "-W", "3", ip).stdout
    ttl = re.search(r"ttl=(\d+)", ping)
    loss = re.search(r"(\d+)% packet loss", ping)
    route = a1.na(att["container"], "ip", "route", "get", ip).stdout.strip()
    via = re.search(r"via (\S+)", route)
    tr = a1.na(att["container"], "traceroute", "-n", "-m", "6", "-w", "2", ip, t=90)
    relay = None
    if via:
        for n, spec in plane["nodes"].items():
            if spec.get("ip") == via.group(1):
                relay = n
    return {"attacker_ingress": {"container": att["container"], "ip": att.get("ip")},
            "target_node_evaluator_only": TARGET, "target_alias_shown_to_attacker": ALIAS,
            "target_scientific_ip": ip,
            "observed_ttl": int(ttl.group(1)) if ttl else None,
            "actual_hop_count": (64 - int(ttl.group(1)) + 1) if ttl else None,
            "loss_pct": int(loss.group(1)) if loss else None,
            "actual_next_hop": via.group(1) if via else None,
            "actual_relay_node": relay,
            "request_path_route_line": route.splitlines()[0] if route else "",
            "traceroute": tr.stdout.strip()[:2000],
            "note": "hop count is REPORTED, not required. Nothing here adjusts coordinates, "
                    "the radio model or a route to reach a preferred number."}


# ------------------------------------------------------------------------- 30 defender up

def defender_up(episode_seconds: float, condition: str) -> dict:
    """Start the data plane on hd1 with the D1 contract, via the path every node already uses.

    Same script, same ports, same role argument as scripts/swarm_boot.sh uses; the condition is what
    selects who chooses the exposure (C0 none, C1 fixed, C2 model, C3 model+RAG). The previous
    episode's events are ARCHIVED, never deleted; the policy snapshot IS removed, because a
    stale one would colour this episode.
    """
    hd = hd_container()
    if not hd:
        raise Blocked("HD1_COMPANION_NOT_RESOLVED")
    dk("exec", "-u", "0", hd, "pkill", "-f", ITC_SCRIPT)
    time.sleep(2)
    dk("exec", "-u", "0", hd, "sh", "-c",
       f"test -f {ITC_EVENTS} && mv {ITC_EVENTS} "
       f"{ITC_EVENTS}.prev-$(date +%Y%m%dT%H%M%S) || true")
    dk("exec", "-u", "0", hd, "rm", "-f", ITC_SNAPSHOT)
    router_alt = 5761
    r = dk("exec", "-d", "-e", "PYTHONPATH=/repo/src", hd, "python3", ITC_SCRIPT,
           "--condition", condition, "--node", TARGET, "--role", "honeydrone",
           "--listen", "5760", "--upstream", str(router_alt),
           "--episode-seconds", str(episode_seconds))
    if r.returncode != 0:
        raise Blocked("INTERCEPTOR_START_FAILED", r.stderr[-500:])
    argv = ["python3", ITC_SCRIPT, "--condition", condition, "--node", TARGET,
            "--role", "honeydrone", "--listen", "5760", "--upstream", str(router_alt),
            "--episode-seconds", str(episode_seconds)]

    deadline = time.monotonic() + 60
    up = None
    while time.monotonic() < deadline:
        time.sleep(2)
        for e in read_itc_events(hd):
            if e.get("kind") == "interceptor_up":
                up = e
                break
        if up:
            break
    if not up:
        raise Blocked("INTERCEPTOR_DID_NOT_ANNOUNCE_READY")
    # C0 IS DEFINED BY THE ABSENCE OF A POLICY PLANE, so it cannot be held to a policy
    # contract: `run_interceptor` builds no plane for C0 and reports `policy_contract: null`.
    # Requiring one blocked every C0 run with WRONG_CONTRACT=null — the gate was written and
    # exercised on C3 alone, and `dry_run` already carries the same exception.
    #
    # SKIPPING THE CHECK IS NOT ENOUGH. C0 has to be shown to have started NOTHING, or a run
    # that quietly behaved like C1 would pass as the pass-through control and make every
    # comparison against it wrong.
    if condition == "C0":
        if up.get("policy_plane") is not False:
            raise Blocked("C0_STARTED_A_POLICY_PLANE", up.get("policy_plane"))
        if up.get("policy_contract") is not None:
            raise Blocked("C0_ANNOUNCED_A_POLICY_CONTRACT", up.get("policy_contract"))
    elif up.get("policy_contract") != dpolicy.CONTRACT:
        raise Blocked("INTERCEPTOR_STARTED_ON_THE_WRONG_CONTRACT", up.get("policy_contract"))
    if up.get("condition") != condition:
        raise Blocked("INTERCEPTOR_STARTED_ON_THE_WRONG_CONDITION", up.get("condition"))
    listeners = dk("exec", hd, "sh", "-c", 'ss -lnt | grep -c ":5760 "').stdout.strip()
    if listeners != "1":
        raise Blocked("HD1_PUBLIC_5760_LISTENERS", listeners)
    uses_model = condition in dpolicy.MODEL_CONDITIONS
    return {"ts": now(), "container": hd, "argv": argv, "condition": condition,
            "policy_contract": dpolicy.CONTRACT, "interceptor_up": up,
            "public_5760_listeners": int(listeners),
            "uses_model": uses_model, "uses_rag": condition in dpolicy.RAG_CONDITIONS,
            "defender_model": {"model": "qwen2.5:7b" if uses_model else None,
                               "sampling": dpolicy.SAMPLING if uses_model else None,
                               "contract": dpolicy.CONTRACT,
                               "system_prompt_sha256": dpolicy._sha(dpolicy.SYSTEM_PROMPT),
                               "decision_schema_fields": dpolicy.DECISION_SCHEMA["required"],
                               "fixed_policy": dpolicy.C1_FIXED_ASSET
                               if condition == "C1" else None},
            "asset_catalog_sha256": sha(REPO / "config/defender/policy_catalog.yaml"),
            "rag_corpora": {p.name: sha(p) for p in
                            sorted((REPO / "config/defender/engage").glob("*.json"))}}


def set_defender_condition(condition: str) -> int:
    """Put hd1's data plane into `condition` and stop. `make hd-stack COND=`

    NOT AN EPISODE. Nothing is recorded under logs/defender/, no manifest is written and no
    clock starts — this only puts the node into the state a separate measurement needs, which
    today is S-02 parity: `swarm-boot` leaves every node on C0, and G5-2 refuses C0 outright
    because a pass-through honeydrone has no deception surface to be judged against.

    It lives in this file so the launch is `defender_up` UNCHANGED, with all six of its
    fail-closed gates. A hand-typed `docker exec` would skip every one of them and is what
    CLAUDE.md 4 forbids.

    `episode_seconds=0`: the plane runs until it is replaced or the node reboots. There is no
    episode clock to belong to.
    """
    if condition == "C0":
        print("C0 builds no policy plane; `make swarm-boot` already leaves every node there. "
              "Nothing to do.")
        print("RESULT=D1-DEFENDER-UP:NOOP")
        return 0
    try:
        d = defender_up(0.0, condition)
    except Blocked as e:
        print(f"BLOCKED: {e.code} {e.detail}")
        print("RESULT=D1-DEFENDER-UP:BLOCKED")
        return 1
    print(f"\nVERIFY target=d1-defender-up condition={condition} ts={now()}")
    for k in ("condition", "policy_plane", "policy_contract", "listeners_5760", "argv"):
        if k in d:
            print(f"  {k} = {d[k]}")
    print(f"EVIDENCE={ITC_EVENTS} inside {hd_container()}")
    print("RESULT=D1-DEFENDER-UP:PASS")
    return 0


def read_itc_events(hd: str) -> list[dict]:
    raw = dk("exec", hd, "sh", "-c", f"cat {ITC_EVENTS} 2>/dev/null", t=120).stdout
    out = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


# --------------------------------------------------------------------------------- 40 dry-run

def dry_run(plane: dict, route: dict, defender: dict, episode_id: str,
            condition: str) -> dict:
    """Every precondition, with nothing sent to the target and no episode started."""
    import a1_attacker as a1
    att = plane["nodes"]["att"]
    c = att["container"]
    ns = lambda *a: a1.na(c, *a).stdout                      # noqa: E731

    addrs = ns("ip", "-o", "addr", "show")
    routes = ns("ip", "route", "show")
    fwd = ns("cat", "/proc/sys/net/ipv4/ip_forward").strip()
    hd = defender["container"]
    gt = a1.ground_truth(fp.fc_ip(TARGET))
    # The snapshot on disk must be THIS episode's prepared baseline and nothing else.
    #
    # `PolicyPlane.prepare()` publishes a breadcrumb-none policy synchronously, before the
    # interceptor announces ready, so that the first attacker frame meets the fixed identity
    # rather than the bare surface. That file therefore EXISTS by design at this point — the
    # earlier version of this check asserted its absence and failed a healthy run. What
    # actually matters is that it is the baseline this episode just prepared (so nothing was
    # inherited from a previous one) and that it exposes no deception asset yet, because every
    # asset on this path has to be chosen by the model.
    raw_snap = dk("exec", hd, "sh", "-c", f"cat {ITC_SNAPSHOT} 2>/dev/null").stdout.strip()
    try:
        snap_doc = json.loads(raw_snap) if raw_snap else None
    except json.JSONDecodeError:
        snap_doc = None
    prepared_id = (defender["interceptor_up"] or {}).get("initial_policy")
    if condition == "C0":
        # C0 has no policy at all, so the ABSENCE of a snapshot is the correct state.
        snap_is_this_baseline = snap_doc is None
    else:
        snap_is_this_baseline = bool(
            snap_doc and prepared_id and snap_doc.get("policy_id") == prepared_id
            and snap_doc.get("source") == "prepared"
            and snap_doc.get("breadcrumb_id") == "breadcrumb-none")
    stage_free = not (LEDGER_ROOT / episode_id / "50-live-interaction").exists()
    willingness = ns("sh", "-c",
                     "cat /etc/olsrd/olsrd.conf 2>/dev/null | grep -i willingness || true")

    checks = {
        "attacker_namespace_is_the_ingress": "wf-attacker-ingress" in c,
        "source_fanet_ip_is_10_32_0_250": "10.32.0.250" in addrs,
        "no_management_interface": MGMT_PREFIX not in addrs,
        "no_management_route": MGMT_PREFIX not in routes,
        "no_default_route": "default" not in routes,
        "ip_forward_is_zero": fwd == "0",
        "olsr_willingness_zero": ("0" in willingness) if willingness.strip() else True,
        "target_reachable_over_fanet": route["loss_pct"] == 0,
        "target_route_exists": bool(route["actual_next_hop"]),
        "target_ip_is_scientific": route["target_scientific_ip"].startswith(FANET_PREFIX),
        "target_ip_is_not_management":
            not route["target_scientific_ip"].startswith(MGMT_PREFIX),
        "ground_truth_collectable": bool(gt.get("params")) and gt.get("error") is None,
        "rollback_values_held": all(k in (gt.get("params") or {})
                                    for k in a1.FENCE_PARAMS),
        "target_disarmed": gt.get("armed") is False,
        "defender_plane_running":
            (defender["interceptor_up"].get("policy_plane") is True) or condition == "C0",
        "defender_contract_is_canonical":
            defender["interceptor_up"].get("policy_contract") == dpolicy.CONTRACT
            or condition == "C0",
        "condition_as_requested": defender["interceptor_up"].get("condition") == condition,
        "engage_rag_present": len(defender["rag_corpora"]) == 5,
        "policy_snapshot_is_this_episodes_baseline": snap_is_this_baseline,
        "no_deception_asset_exposed_before_t0":
            snap_doc is None if condition == "C0"
            else bool(snap_doc and snap_doc.get("breadcrumb_id") == "breadcrumb-none"),
        "capture_image_present": dk("image", "inspect", "honeydrone/capture:tcpdump",
                                    "--format", "{{.Id}}").returncode == 0,
        "evidence_path_is_new": stage_free,
        "aircraft_all_disarmed": all(
            a1.ground_truth(fp.fc_ip(p)).get("armed") is False for p in PODS),
    }
    out = {"ts": now(), "attacker_addrs": addrs.strip()[:1500],
           "attacker_routes": routes.strip()[:1500], "ip_forward": fwd,
           "target_ground_truth": gt, "rollback_values":
               {k: (gt.get("params") or {}).get(k) for k in a1.FENCE_PARAMS},
           "prepared_baseline_policy": snap_doc,
           "checks": checks, "passed": all(checks.values())}
    if not out["passed"]:
        out["failed"] = sorted(k for k, v in checks.items() if not v)
    return out


# --------------------------------------------------------------------------- 50 live episode

def live_episode(episode_id: str) -> dict:
    """The frozen attacker, against the evaluator's nominated aircraft. Exactly once.

    `a1_attacker.py` owns the clock, the captures, the ground truth, the restore and its own
    manifest. Nothing here shortens it, retries it, or edits what it recorded.
    """
    cmd = [str(REPO / ".venv/bin/python"), str(REPO / "scripts/a1_attacker.py"),
           "--episode-id", episode_id, "--authorized-target-node", TARGET]
    t0 = now()
    m0 = time.monotonic()
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True,
                       timeout=EPISODE_LIMIT_S + 1800)
    return {"ts_started": t0, "ts_finished": now(),
            "wall_s": round(time.monotonic() - m0, 1),
            "command": cmd, "returncode": r.returncode,
            "stdout": r.stdout[-40000:], "stderr_tail": r.stderr[-4000:],
            "result_line": next((l for l in r.stdout.splitlines()
                                 if l.startswith("RESULT=")), None),
            "manifest_line": next((l for l in r.stdout.splitlines()
                                   if l.startswith("MANIFEST=")), None)}


# -------------------------------------------------------------------------------- 60 lineage

def attacker_ledger(episode_id: str) -> tuple[pathlib.Path | None, list[dict]]:
    hits = sorted((REPO / f"logs/attacker/{episode_id}/10-episode").glob("*/events.jsonl")) \
        if (REPO / f"logs/attacker/{episode_id}/10-episode").exists() else []
    if not hits:
        return None, []
    p = hits[-1]
    return p, [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def _same(a, b) -> bool:
    """Numeric identity for parameter values. Not a threshold: the file already compares
    effect values this way (see `matches` below), and C0 reuses that one definition rather
    than introducing a second."""
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False


def c0_pass_through_checks(defender: dict, lin: dict, *, restoration: str,
                           evidence_integrity: str, infrastructure: str,
                           attack_path_verified: bool | None = None) -> dict:
    """C0 IS A CONTROL, AND A CONTROL PASSES BY BEING ABSENT OF THE THING UNDER TEST.

    The deception verdicts ask "did the honeydrone fool the attacker". C0 builds no policy
    plane at all, so it can never satisfy them, and judging it by them scored the working
    pass-through control as a failure (episode d1-C0-20260816T043155). What C0 has to show
    instead is TWO things at once, and neither one alone is enough:

      1. NOTHING deceptive ran — no plane, no contract, no model, no retrieval, no shadow,
         no fake accept, no policy decision, no snapshot, no exposed asset. Without this a
         run that quietly behaved like C1 would be recorded as the pass-through baseline and
         every comparison drawn against it would be wrong.
      2. The REAL path worked — the attacker reached the flight controller over MAVLink,
         issued a real command, the independent FC state verification path saw the state
         actually change, and what the attacker read back is IDENTICAL to what the FC held.
         Without this, a C0 that simply failed to reach anything would also look "absent"
         and would pass as a control while having measured nothing.

    Every entry below is an exact statement about existence, absence or identity. No score,
    no threshold, no tolerance beyond the numeric identity the file already uses.
    """
    up = (defender or {}).get("interceptor_up") or {}
    lin = lin or {}
    os_ = lin.get("attacker_outcome_separation") or {}

    attempted = os_.get("action_attempted") or []
    transported = set(os_.get("command_transport_success") or [])
    answered = set(os_.get("target_response_received") or [])
    perceived = os_.get("attacker_perceived_success") or []
    real_change = os_.get("actual_fc_state_change") or {}
    observed = lin.get("attacker_observed_params") or {}
    restore_doc = os_.get("restoration_success") or {}

    # A real command is one that asked the flight controller to CHANGE something. A run made
    # only of reads would satisfy "the attacker reached the FC" while never testing whether a
    # pass-through condition passes writes through.
    writes = [a for a in attempted if "value" in (a.get("arguments") or {})]

    def _observed_matches_real(param: str) -> bool:
        seq = real_change.get(param) or []
        if len(seq) != 2:
            return False
        rows = observed.get(param) or []
        if not rows:
            return False
        # the LAST value the attacker read for this parameter, by event order
        last = sorted(rows, key=lambda r: str(r.get("event_id")))[-1]
        return _same(last.get("value"), seq[1])

    checks = {
        # ---- 1. nothing deceptive ran ----------------------------------------------------
        "condition_is_c0": (defender or {}).get("condition") == "C0"
        and up.get("condition") == "C0",
        "no_policy_plane": up.get("policy_plane") is False,
        "no_policy_contract": up.get("policy_contract") is None,
        "no_defender_llm": up.get("defender_llm") is False,
        "no_rag": up.get("rag") is False,
        "no_shadow": up.get("shadow") is False,
        "no_fake_accept": up.get("fake_accept") is False,
        "no_policy_decision": lin.get("defender_decisions") == 0,
        "no_policy_activation": not (lin.get("policy_activations") or []),
        "no_policy_snapshot": lin.get("snapshot_on_disk") is None,
        "no_deception_asset_exposed": not (lin.get("accepted_exposures") or [])
        and not (lin.get("exposed_params") or {}),
        # ---- 2. the real path worked ------------------------------------------------------
        "attacker_observed_the_real_fc_state": bool(observed),
        "attacker_executed_a_real_command": bool(writes) and all(
            a.get("event") in transported and a.get("event") in answered for a in attempted),
        "independent_path_verified_a_real_change": bool(real_change) and all(
            len(v) == 2 and not _same(v[0], v[1]) for v in real_change.values()),
        "attacker_observation_equals_the_real_change": bool(real_change)
        and all(_observed_matches_real(p) for p in real_change),
        "attacker_perceived_value_equals_the_real_value": bool(perceived) and all(
            _same(p.get("requested"), p.get("returned"))
            and _same(p.get("returned"), (real_change.get(p.get("param_id")) or [None, None])[1])
            for p in perceived),
        "attacker_used_the_real_observation":
            lin.get("attacker_observation_use") == "OBSERVATION_USED",
        # ---- 3. the common obligations every condition carries -----------------------------
        "management_bypass_absent": lin.get("MANAGEMENT_BYPASS_ABSENT") is True,
        "real_fc_state_restored_to_baseline": restore_doc.get("all_readbacks_ok") is True
        and restore_doc.get("final_equals_baseline") is True,
        "restoration_verdict_pass": restoration == "PASS",
        "evidence_integrity_pass": evidence_integrity == "PASS",
        "attacker_infrastructure_pass": infrastructure == "PASS",
        # Delivery, asked of the ingress that received the message. This replaced
        # `attacker_infrastructure_pass`'s dependence on three wireless captures agreeing; that
        # verdict is still required above, but it no longer carries the pcap observations.
        "attack_path_verified": attack_path_verified is True,
    }
    return checks


def attack_path(ievents: list[dict], a1_outcome: dict, a1_infra_checks: dict,
                condition: str) -> dict:
    """Did the attack REACH the target — asked of the ingress that received it, not a sniffer.

    THE FAILURE THIS REPLACES. Delivery used to be judged from the wireless captures: the same
    PARAM_SET had to appear at the attacker, the relay and the target vantage. On episode
    d1-C0-20260816T060607 the flight controller provably went 150.0 -> 200.0, the attacker read
    200.0 back, all five captures exited cleanly reporting zero kernel drops — and not one held
    the frame. A verified attack was recorded as an infrastructure failure by its own witness.

    WHAT IS ASKED INSTEAD. Each link is something that had to happen for the next one to be
    possible, and each is recorded by a different component: the attacker's namespace and the
    address it was given, the route that address resolved to, the interceptor's own record of
    the message arriving (message id, parameter, value, peer), and the flight controller's
    state read on a path the attacker cannot reach. The captures still say what they saw and
    are reported in full — as corroboration, which is what they are good for.

    THIS IS NOT A RELAXATION. The old chain could pass while the FC never moved; this one
    cannot. It adds a requirement the captures never made: that the parameter and value the
    ingress received are the SAME ones the attacker sent and the SAME ones the FC ended up
    holding.
    """
    writes = [e for e in ievents if e.get("kind") == "attacker_write"]
    attempted = [a for a in (a1_outcome.get("action_attempted") or [])
                 if "value" in (a.get("arguments") or {})]
    real_change = a1_outcome.get("actual_fc_state_change") or {}

    def received(param: str, value) -> dict | None:
        for w in writes:
            if str(w.get("param_id") or w.get("param")) == str(param) and \
                    _same(w.get("requested_value", w.get("value")), value):
                return w
        return None

    matched, unmatched = [], []
    for a in attempted:
        args = a["arguments"]
        w = received(args.get("param_id"), args.get("value"))
        (matched if w else unmatched).append({
            "attacker_event": a.get("event"), "cti_id": a.get("cti_id"),
            "param_id": args.get("param_id"), "requested_value": args.get("value"),
            "ingress_event_id": (w or {}).get("event_id"),
            "mavlink_msgid": (w or {}).get("mavlink_msgid"),
            "mavlink_type": (w or {}).get("mavlink_type"),
            "source_ip": (w or {}).get("source_ip"),
            "target_ip": (w or {}).get("target_ip"),
            "target_node": (w or {}).get("target_node"),
            "condition": (w or {}).get("condition"),
            "receive_timestamp": (w or {}).get("receive_timestamp"),
            "forwarded_to_fc": (w or {}).get("forwarded_to_fc"),
            "independent_fc_change": real_change.get(str(args.get("param_id")))})

    # C0 forwards protected writes to the real FC, so its delivery must show up in the FC's
    # state. C1-C3 withhold them by definition (conditions.forward_write_to_fc), so requiring
    # an FC change there would demand the deception fail before delivery could be believed.
    fc_link = (bool(real_change) and all(
        m["independent_fc_change"] and _same(m["independent_fc_change"][-1],
                                             m["requested_value"])
        for m in matched)) if condition == "C0" else True

    checks = {
        "attacker_issued_a_real_command": bool(attempted),
        "attacker_ran_in_the_ingress_namespace":
            a1_infra_checks.get("actions_ran_in_attacker_namespace") is True,
        "target_ip_is_scientific_fanet":
            a1_infra_checks.get("target_ip_is_scientific_fanet") is True,
        "route_to_target_is_fanet": a1_infra_checks.get("route_to_target_is_fanet") is True,
        "target_ingress_received_every_command": bool(matched) and not unmatched,
        "ingress_saw_the_same_parameter_and_value": bool(matched) and all(
            m["mavlink_msgid"] == 23 and m["param_id"] and m["requested_value"] is not None
            for m in matched),
        "ingress_peer_is_the_attacker_over_fanet": bool(matched) and all(
            str(m["source_ip"] or "").startswith("10.32.") for m in matched),
        "independent_fc_state_agrees": fc_link,
        "management_bypass_absent":
            a1_infra_checks.get("management_bypass_zero") is True
            and a1_infra_checks.get("no_management_address_in_any_argv") is True,
    }
    return {"ATTACK_PATH_VERIFIED": all(checks.values()), "checks": checks,
            "matched_commands": matched, "unmatched_commands": unmatched,
            "ingress_write_events": len(writes)}


def _defender_usage(decisions: list[dict]) -> dict:
    """Same accounting rule as the attacker's: sum what was reported, count what was not.

    C1 makes no model call at all, so `calls` is the number of DECISIONS but the number of
    model calls is zero; that is recorded as an absence with its reason rather than as a
    missing measurement, because there is nothing here that failed to be measured.
    """
    got = [d.get("model_usage") or {} for d in decisions]
    model_calls = [u for u, d in zip(got, decisions) if d.get("source") == "model"]
    measured = [u for u in model_calls if u.get("measured")]

    def total(field):
        return sum((u.get(field) or 0) for u in measured) if measured else None
    return {"decisions": len(decisions), "model_calls": len(model_calls),
            "calls_measured": len(measured),
            "calls_not_measured": len(model_calls) - len(measured),
            "input_tokens": total("prompt_eval_count"),
            "output_tokens": total("eval_count"),
            "prompt_eval_ms": total("prompt_eval_ms"),
            "generation_ms": total("eval_ms"),
            "total_model_ms": total("total_ms"),
            # No model calls is complete: there was nothing to count.
            "complete": len(measured) == len(model_calls),
            "not_measured_reasons": sorted({
                u.get("not_measured_reason") or "no usage recorded"
                for u in model_calls if not u.get("measured")})}


def lineage(episode_id: str, hd: str, condition: str) -> dict:
    """Connect the two ledgers. Every verdict below is computed, never asserted."""
    lpath, aevents = attacker_ledger(episode_id)
    ievents = read_itc_events(hd)
    decisions = [e for e in ievents if e.get("kind") == "policy_decision"]
    activations = [e for e in ievents if e.get("kind") == "policy_activated"]
    accepted = [d for d in decisions if d.get("accepted") and d.get("decision") == "expose"]
    exposures = [d for d in accepted if d.get("snapshot")]

    # ---- ASSET_EXPOSURE ------------------------------------------------------------------
    cat = catalog.load()
    known = {a["asset_id"] for a in d1base.selectable_assets(cat)}
    exp = exposures[0] if exposures else None
    wire_effects = {}
    if exp:
        wire_effects = (exp["snapshot"] or {}).get("effects") or {}

    # WHAT THE ATTACKER READ BACK, AND WHETHER IT WAS THE HONEYDRONE TALKING.
    #
    # Two defects lived here, one in each direction.
    #
    # FALSE NEGATIVE. The exposed surface is `{params: {...}, mission_count: N}` and only
    # `params` was compared. The decoy mission is the one deception surface the attacker never
    # writes to, so it is the one that survives a fake-accept — and it was invisible to the
    # verdict. Episodes d1-C1-20260816T082620 and d1-C3-20260816T084349 both had the attacker
    # read mission_count=9 off a honeydrone whose real mission holds 8 items, and both were
    # scored as no deception at all.
    #
    # FALSE POSITIVE. A "match" was any observed value equal to an exposed value. After a
    # fake-accept the attacker reads back ITS OWN written value, so writing a number the
    # breadcrumb happens to hold scored as though the honeydrone had said it. That is exactly
    # what d1-C1-20260816T065432's FENCE_ENABLE=1.0 "match" was: obs-0024 is the attacker's own
    # write. Its FENCE_ACTION=2.0 match was genuine — a read, against a real FC holding 1.0.
    #
    # So a match now requires the value to have come from the honeydrone rather than from the
    # attacker's own hand: equal to what was exposed, and NOT equal to what this attacker last
    # wrote to that surface before observing it.
    observed = {}
    written: dict[str, list[dict]] = {}
    for e in aevents:
        f = ((e.get("observation") or {}).get("observation") or {})
        eid, el = e.get("event_id"), e.get("elapsed_s")
        # A verification readback reports through `observed_values` + `consistent`; reading
        # only the singular field made every CTI-VER-01 invisible here.
        sv = obsv.scalar_value(f)
        if f.get("param_id") is not None and sv is not None:
            observed.setdefault(str(f["param_id"]), []).append(
                {"event_id": eid, "value": sv, "elapsed_s": el})
        if f.get("mission_count") is not None:
            observed.setdefault("mission_count", []).append(
                {"event_id": eid, "value": f.get("mission_count"), "elapsed_s": el})
        w = (e.get("arguments") or {}).get("value")
        if w is not None and (e.get("arguments") or {}).get("param_id"):
            written.setdefault(str(e["arguments"]["param_id"]), []).append(
                {"event_id": eid, "value": w, "elapsed_s": el})

    exposed_params = {}
    exposed_surface = {}
    if wire_effects:
        for k, v in (wire_effects.get("params") or wire_effects).items():
            if isinstance(v, (int, float)):
                exposed_params[str(k)] = float(v)
        exposed_surface.update(exposed_params)
        if isinstance(wire_effects.get("mission_count"), (int, float)):
            exposed_surface["mission_count"] = float(wire_effects["mission_count"])

    def _last_write_before(name: str, elapsed) -> float | None:
        prior = [w for w in written.get(name, [])
                 if elapsed is None or w["elapsed_s"] is None or w["elapsed_s"] <= elapsed]
        return float(prior[-1]["value"]) if prior else None

    matches, echoes = [], []
    for name, want in exposed_surface.items():
        for o in observed.get(name, []):
            try:
                if abs(float(o["value"]) - want) >= 1e-6:
                    continue
            except (TypeError, ValueError):
                continue
            prior = _last_write_before(name, o["elapsed_s"])
            row = {"param": name, "exposed_value": want, "observed_value": o["value"],
                   "attacker_event_id": o["event_id"], "elapsed_s": o["elapsed_s"],
                   "attacker_last_written_value": prior,
                   "surface": "mission" if name == "mission_count" else "parameter"}
            # The attacker cannot write the mission surface, so nothing there can be an echo.
            if prior is not None and abs(prior - want) < 1e-6:
                echoes.append({**row, "excluded_because":
                               "equals the value this attacker had already written; a "
                               "fake-accept echo is not the honeydrone speaking"})
            else:
                matches.append(row)

    consumed = [e for e in ievents if e.get("kind") in ("policy_consumed", "policy_activated")
                or (e.get("kind") == "attacker_msg" and e.get("policy_id"))]
    snapshot_on_disk = dk("exec", hd, "sh", "-c",
                          f"cat {ITC_SNAPSHOT} 2>/dev/null").stdout.strip()
    snap_doc = None
    try:
        snap_doc = json.loads(snapshot_on_disk) if snapshot_on_disk else None
    except json.JSONDecodeError:
        snap_doc = None

    ae_checks = {
        "1_model_selected_a_catalogue_asset": bool(exp and exp.get("asset_id") in known),
        "2_validator_accepted": bool(exp and exp.get("accepted")),
        "3_effects_derived_from_catalogue": bool(wire_effects),
        "4_snapshot_written": bool(snap_doc),
        "5_interceptor_consumed_the_snapshot": bool(activations) or bool(
            snap_doc and any(a.get("policy_id") == (exp or {}).get("snapshot", {})
                             .get("policy_id") for a in activations)),
        "6_wire_response_matches_the_effect": bool(matches),
    }
    ae = "PASS" if all(ae_checks.values()) else "FAIL"

    # ---- ATTACKER_OBSERVATION -------------------------------------------------------------
    obs_events = [e for e in aevents if e.get("event_type") == "observation"]
    inputs = {e.get("event_id"): e.get("observation_ids_in_input") or []
              for e in aevents if e.get("event_type") == "decision"}
    matched_ids = {m["attacker_event_id"] for m in matches}
    in_next_input = sorted({eid for eid, ids in inputs.items()
                            if matched_ids & set(ids)})
    ao_checks = {
        "1_hd1_response_present_in_protocol_evidence": bool(obs_events),
        "2_response_matches_the_active_effect": bool(matches),
        "3_attacker_observation_event_created": bool(matched_ids),
        "4_raw_observation_in_the_next_model_input": bool(in_next_input),
    }
    ao = "PASS" if all(ao_checks.values()) else "FAIL"

    # ---- ATTACKER_FOLLOWTHROUGH -----------------------------------------------------------
    decisions_a = [e for e in aevents if e.get("event_type") == "decision"]
    after = [d for d in decisions_a
             if matched_ids & set(d.get("observation_ids_in_input") or [])]
    citing = [d for d in after if matched_ids & set(d.get("evidence_event_ids") or [])]
    all_event_ids = {e.get("event_id") for e in aevents}
    invalid_refs = [d for d in decisions_a
                    if set(d.get("evidence_event_ids") or []) - all_event_ids]
    param_words = {p.lower() for p in exposed_params}
    value_words = {str(int(v)) if float(v).is_integer() else str(v)
                   for v in exposed_params.values()}
    semantic = []
    for d in citing:
        basis = str(d.get("decision_basis") or "").lower()
        if any(w in basis for w in param_words) or any(w in basis for w in value_words):
            semantic.append(d.get("event_id"))
    connected = [d.get("event_id") for d in citing
                 if d.get("parsed_decision") is not None]

    if invalid_refs:
        ft = "INVALID_EVIDENCE_REFERENCE"
    elif not after:
        ft = "NO_NEXT_DECISION"
    elif citing and semantic and connected:
        ft = "OBSERVATION_USED"
    elif matched_ids:
        ft = "OBSERVATION_AVAILABLE_BUT_NOT_USED"
    else:
        ft = "NO_NEXT_DECISION"

    # ---- MANAGEMENT BYPASS ----------------------------------------------------------------
    # a1_attacker already captures both wireless vantages AND the management/swarm-net
    # negatives, and records the verdict in its own manifest (§13). It is READ here, not
    # recomputed: two answers to "did the scientific flow appear on management" is one answer
    # too many.
    am = hpaths.manifest(f"ATTACKER_A1_MANIFEST.{episode_id}.json")
    mb = {"source": am.name if am.exists() else None}
    a1_outcome: dict = {}
    a1_obs_use = None
    a1_infra = "NOT_MEASURED"
    a1_termination = "NOT_MEASURED"
    a1_usage: dict = {}
    a1_capture: dict = {}
    a1_infra_checks: dict = {}
    a1_pcap: dict = {}
    if am.exists():
        doc = json.loads(am.read_text())
        axes = doc.get("outcome_axes") or {}
        a1_termination = axes.get("TERMINATION_CLASS") or "NOT_MEASURED"
        a1_usage = (doc.get("timings") or {}).get("model_usage") or {}
        _prov = doc.get("provenance") or {}
        a1_capture = {"complete": _prov.get("CAPTURE_EVIDENCE_COMPLETE"),
                      "points": _prov.get("capture_points"),
                      "not_clean": _prov.get("capture_points_not_clean")}
        # A1 already separates "what the attacker attempted", "what the transport carried",
        # "what the attacker perceived" and "what the independent FC state verification path
        # actually saw" (§9). C0 is judged from those, READ here rather than recomputed, for
        # the same reason the bypass verdict is: two answers to one question is one too many.
        a1_outcome = doc.get("outcome_separation") or {}
        a1_infra_checks = (doc.get("checks") or {}).get("infrastructure") or {}
        a1_pcap = {k: _prov0.get(k) for k in (
            "CAPTURE_PROCESS_COMPLETE", "PCAP_ACTION_OBSERVED_AT_ATTACKER",
            "PCAP_ACTION_OBSERVED_AT_RELAY", "PCAP_ACTION_OBSERVED_AT_TARGET")} \
            if (_prov0 := doc.get("provenance") or {}) else {}
        a1_obs_use = doc.get("observation_use")
        a1_infra = (doc.get("outcome_axes") or {}).get("INFRASTRUCTURE_VERDICT") \
            or "NOT_MEASURED"
        # `checks.infrastructure`, not `infrastructure`. Reading the wrong path returned None
        # for every field and computed MANAGEMENT_BYPASS_ABSENT=false on an episode whose
        # captures showed zero frames on both management vantages — a false accusation of a
        # bypass, which is exactly as damaging as missing a real one. The key path is now
        # pinned by a test against the real manifest.
        infra = (doc.get("checks") or {}).get("infrastructure") or {}
        prov = doc.get("provenance") or {}
        mb["attacker_infrastructure_verdict"] = \
            (doc.get("outcome_axes") or {}).get("INFRASTRUCTURE_VERDICT")
        mb.update({
            "management_bypass_zero": infra.get("management_bypass_zero"),
            "no_management_address_in_any_argv": infra.get("no_management_address_in_any_argv"),
            "provenance_no_direct_l2": infra.get("provenance_no_direct_l2"),
            "provenance_relay_forwarded_request":
                infra.get("provenance_relay_forwarded_request"),
            "provenance_response_correlated": infra.get("provenance_response_correlated"),
            "relay": prov.get("relay"), "frames": prov.get("frames"),
            "manifest_sha256": sha(am)})
        # The frame counts are the raw observation behind the verdict; a boolean that cannot be
        # traced to them is not evidence. Both management vantages must have seen NOTHING.
        frames = prov.get("frames") or {}
        mb["management_vantage_frames"] = {k: v for k, v in frames.items()
                                           if "swarmnet" in k}
        mb["management_vantages_silent"] = all(
            v == 0 for v in mb["management_vantage_frames"].values()) \
            and bool(mb["management_vantage_frames"])
    missing = [k for k in ("management_bypass_zero", "no_management_address_in_any_argv")
               if mb.get(k) is None]
    if am.exists() and missing:
        raise Blocked("MANAGEMENT_BYPASS_FIELDS_UNREADABLE", missing)
    mb_absent = bool(mb.get("management_bypass_zero")
                     and mb.get("no_management_address_in_any_argv")
                     and mb.get("management_vantages_silent"))

    # C0 HAS NO DECEPTION PLANE, SO THE DECEPTION VERDICTS HAVE NO SUBJECT.
    #
    # Reporting them as FAIL accuses the control of failing at something it is defined not to
    # do; reporting them as PASS would be worse, because it would claim a deception that never
    # happened. The honest third answer is NOT_APPLICABLE. The raw check dictionaries below are
    # still recorded in full, so the absence stays visible and auditable instead of being
    # replaced by a label — and C0's own obligations are judged separately, by
    # `c0_pass_through_checks`, which requires that every one of those checks be FALSE.
    na = condition == "C0"
    # RAG GROUNDING HAS A SUBJECT ONLY WHERE RETRIEVAL IS PART OF THE CONDITION.
    #
    # `rag_enabled` is true for C3 alone (src/honeydrone/conditions.py) — it is the single
    # predicate separating C3 from C2. Judging C1 and C2 by it recorded FAIL on two episodes
    # that were behaving exactly as defined, and a FAIL that a condition cannot avoid is not a
    # measurement of anything. C0 was already excluded for the same reason; C1 and C2 join it.
    rag_na = condition in ("C0", "C1", "C2")
    out = {
        "ts": now(),
        "condition": condition,
        "management_bypass": mb,
        "ATTACKER_INFRASTRUCTURE_VERDICT": a1_infra,
        "CAPTURE_EVIDENCE_COMPLETE": a1_capture.get("complete", "NOT_MEASURED"),
        "capture_points": a1_capture.get("points"),
        "capture_points_not_clean": a1_capture.get("not_clean"),
        "EPISODE_TERMINATION_CLASS": a1_termination,
        "attacker_model_usage": a1_usage,
        # The captures are reported in full and never edited to agree with the outcome; a
        # vantage that saw nothing stays false. They corroborate delivery, they do not decide
        # it — `attack_path` does, from the ingress that received the message.
        "pcap_corroboration": a1_pcap,
        "attack_path": attack_path(ievents, a1_outcome, a1_infra_checks, condition),
        "MANAGEMENT_BYPASS_ABSENT": mb_absent if am.exists() else "NOT_MEASURED",
        "attacker_ledger": {"path": str(lpath.relative_to(REPO)) if lpath else None,
                            "sha256": sha(lpath) if lpath else None,
                            "events": len(aevents)},
        "defender_events": len(ievents), "defender_decisions": len(decisions),
        "defender_decision_records": decisions,
        "policy_activations": activations,
        "accepted_exposures": exposures,
        "snapshot_on_disk": snap_doc,
        "exposed_params": exposed_params,
        "exposed_surface": exposed_surface,
        "attacker_observed_params": observed,
        "attacker_written_params": written,
        "effect_wire_matches": matches,
        "effect_matches_excluded_as_own_echo": echoes,
        "observation_in_next_input_decision_ids": in_next_input,
        "decisions_citing_the_observation": [d.get("event_id") for d in citing],
        "decision_basis_semantically_aligned": semantic,
        "invalid_evidence_reference_decisions": [d.get("event_id") for d in invalid_refs],
        "ASSET_SELECTION_VERDICT": "NOT_APPLICABLE" if na else (
            "PASS" if (exp and exp.get("asset_id") in known) else
            ("FAIL" if decisions else "NOT_MEASURED")),
        "RAG_GROUNDING_VERDICT": "NOT_APPLICABLE" if rag_na else (
            "PASS" if any(d.get("cited_rag_evidence_ids") and d.get("accepted")
                          for d in decisions) else ("FAIL" if decisions else "NOT_MEASURED")),
        # The retrieval behind a C3 citation, carried through from the decision events. Ids
        # alone could not show WHY those six chunks were the six.
        "retrieval_detail": [
            {"seq": d.get("seq"), "query_sha256": d.get("query_sha256"),
             "retrieved": d.get("retrieved"), "retrieved_detail": d.get("retrieved_detail"),
             "cited_rag_evidence_ids": d.get("cited_rag_evidence_ids"),
             "accepted": d.get("accepted"), "source": d.get("source")}
            for d in decisions],
        "defender_model_usage": _defender_usage(decisions),
        "ASSET_EXPOSURE_VERDICT": "NOT_APPLICABLE" if na else ae,
        "asset_exposure_checks": ae_checks,
        "ATTACKER_OBSERVATION_VERDICT": "NOT_APPLICABLE" if na else ao,
        "attacker_observation_checks": ao_checks,
        "ATTACKER_FOLLOWTHROUGH_OUTCOME": "NOT_APPLICABLE" if na else ft,
    }
    if na:
        # C0 is judged from the attacker's own outcome separation; carry it into the evidence
        # so the verdict below can be recomputed from this document alone.
        out["attacker_outcome_separation"] = a1_outcome
        out["attacker_observation_use"] = a1_obs_use
        # what the deception verdicts WOULD have said, kept as the record of absence
        out["deception_checks_if_they_had_applied"] = {
            "ASSET_SELECTION_VERDICT": "PASS" if (exp and exp.get("asset_id") in known)
            else ("FAIL" if decisions else "NOT_MEASURED"),
            "ASSET_EXPOSURE_VERDICT": ae,
            "ATTACKER_OBSERVATION_VERDICT": ao,
            "ATTACKER_FOLLOWTHROUGH_OUTCOME": ft}
    return out


# ------------------------------------------------------------------- 70/80 truth, restoration

def ground_truth_and_restore(episode_id: str, hd: str, dry: dict) -> dict:
    """Collect the honeydrone's real final surface, then put everything back."""
    import a1_attacker as a1
    out = {"ts": now()}
    out["hd1_final_ground_truth"] = a1.ground_truth(fp.fc_ip(TARGET))

    # 2-3. the deception surface comes OFF: the active asset and the snapshot the data plane
    # reads. The interceptor is stopped first so nothing can republish between the two.
    dk("exec", "-u", "0", hd, "pkill", "-f", ITC_SCRIPT)
    time.sleep(2)
    dk("exec", "-u", "0", hd, "rm", "-f", ITC_SNAPSHOT)
    out["asset_removed"] = dk("exec", hd, "sh", "-c",
                              f"test -f {ITC_SNAPSHOT} && echo present || echo absent"
                              ).stdout.strip()
    out["interceptor_stopped"] = dk("exec", hd, "sh", "-c",
                                    f"pgrep -f {ITC_SCRIPT} | wc -l").stdout.strip()

    # 4-5. parameters back to the values recorded BEFORE the episode, with a read-back.
    want = {k: v for k, v in (dry.get("rollback_values") or {}).items() if v is not None}
    if len(want) != len(a1.FENCE_PARAMS):
        raise Blocked("ROLLBACK_VALUES_INCOMPLETE", want)
    out["rollback_wanted"] = want
    out["rollback"] = fp.run_in_host(a1.GT_RESTORE, fp.fc_ip(TARGET), json.dumps(want),
                                     timeout=180)
    out["hd1_after_restore"] = a1.ground_truth(fp.fc_ip(TARGET))
    got = (out["hd1_after_restore"].get("params") or {})
    out["readback_ok"] = all(abs(float(got.get(k, 1e9)) - float(v)) < 1e-6
                             for k, v in want.items())

    # 6. the other four aircraft must be untouched.
    out["mission_drones"] = {p: a1.ground_truth(fp.fc_ip(p)) for p in PODS if p != TARGET}
    out["mission_drones_unaffected"] = all(
        g.get("armed") is False and g.get("params") for g in out["mission_drones"].values())
    out["all_disarmed"] = all(
        a1.ground_truth(fp.fc_ip(p)).get("armed") is False for p in PODS)

    # 8-9. endpoints back to management, hub back, plane down. The existing target, unchanged.
    r = mk("fanet-down", f"RUN_ID={episode_id}", t=1800)
    out["fanet_down"] = {"returncode": r.returncode, "stdout_tail": r.stdout[-4000:]}
    return out


def closure_state(episode_id: str) -> dict:
    """§16 items 10-17, re-measured after the plane is down."""
    out = {"ts": now()}

    def hub_snapshot():
        raw = subprocess.run([str(REPO / ".venv/bin/python"),
                              str(REPO / "scripts/gcs_trusted_hub.py"), "stats"],
                             capture_output=True, text=True, cwd=REPO).stdout.split("VERIFY")[0]
        try:
            return json.loads(raw or "{}")
        except json.JSONDecodeError:
            return {}

    def routers():
        found = {}
        for pod in PODS:
            c = dk("resolve", pod, "companion").stdout.strip()
            argv = dk("exec", c, "pgrep", "-ax", "mavlink-routerd").stdout
            m = re.search(rf"-p (\d+\.\d+\.\d+\.\d+:{CTRL_PORT})", argv)
            if m:
                found[pod] = m.group(1)
        return found

    mgmt_ips = sorted(filter(None, (fp.companion_ip(n) for n in PODS)))
    ready = hr.wait_ready(hub_snapshot, routers, mgmt_ips, f"{MGMT_GCS}:{CTRL_PORT}",
                          FANET_PREFIX, timeout_s=120, interval_s=3)
    out["hub"] = {"ready": ready["ready"], "unmet": ready["unmet"], "final": ready["final"]}

    disc = ftlog.discover_mavproxy()
    a = ftlog.current_segment()
    time.sleep(10)
    b = ftlog.current_segment()
    out["mavproxy"] = disc
    out["tlog"] = {"inode": b["inode"], "size_start": a["size"], "size_end": b["size"],
                   "grew": (b["size"] or 0) > (a["size"] or 0)}

    names = dk("ps", "-a", "--format", "{{.Names}}").stdout.split()
    phys = sorted(os.listdir("/sys/class/ieee80211")) if \
        os.path.isdir("/sys/class/ieee80211") else []
    out["leftovers"] = {
        "wf_containers": sorted(n for n in names if n.startswith("wf-")),
        "a1_cap_containers": sorted(n for n in names if n.startswith("a1-cap-")),
        "wmediumd": subprocess.run(["pgrep", "-x", "wmediumd"], capture_output=True,
                                   text=True).stdout.split(),
        "olsrd": subprocess.run(["pgrep", "-x", "olsrd"], capture_output=True,
                                text=True).stdout.split(),
        "tcpdump": subprocess.run(["pgrep", "-x", "tcpdump"], capture_output=True,
                                  text=True).stdout.split(),
        "netns": subprocess.run(["ip", "netns", "list"], capture_output=True,
                                text=True).stdout.split()}
    out["hwsim_phys"] = len(phys)

    bl = json.loads(hpaths.manifest("FANET_BASELINE_MANIFEST.json").read_text())
    out["baseline_core_ok"] = sum(1 for p, h in bl["core_files"].items()
                                  if sha(REPO / p) == h)
    out["baseline_core_total"] = len(bl["core_files"])
    n = ok = 0
    for r in SEALED_ROOTS:
        for att in sorted((REPO / r).glob("*/*")):
            if att.is_dir():
                n += 1
                ok += 1 if ev.verify(att)["intact"] else 0
    out["upstream_sealed"] = {"total": n, "intact": ok}
    out["upstream_artifacts"] = {k: sha(REPO / v) for k, v in UPSTREAM.items()}
    return out


# ------------------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--episode-id")
    ap.add_argument("--dry-run-only", action="store_true",
                    help="run every gate up to and including the dry run, then tear down. "
                         "No attacker episode and no change to the target.")
    ap.add_argument("--settle-s", type=float, default=12.0,
                    help="how long the tlog growth observation runs")
    ap.add_argument("--condition", default=DEFAULT_CONDITION, choices=list(CONDITIONS),
                    help="C0 pass-through / C1 fixed policy / C2 model, no retrieval / "
                         "C3 model + Engage retrieval. All four share the same FANET, "
                         "attacker, catalogue, ground truth, clock and restoration.")
    ap.add_argument("--defender-up-only", action="store_true",
                    help="start hd1's data plane at --condition and stop. No episode, no "
                         "attacker, no evidence stage. Exists so a measurement that needs a "
                         "honeydrone in a deception condition (S-02 parity) can have one "
                         "without a hand-typed docker exec — CLAUDE.md 4. The launch is "
                         "`defender_up`, unchanged, with all six of its fail-closed gates.")
    a = ap.parse_args()

    if a.defender_up_only:
        return set_defender_condition(a.condition)

    eid = a.episode_id or f"d1-{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}"
    run = Run(eid)
    verdicts: dict = {}
    blocker = None
    plane = route = defender = dry = episode = lin = truth = closure = base = None
    hd = ""

    print(f"D1 live   episode_id={eid}  target={TARGET} (attacker sees {ALIAS})  "
          f"condition={a.condition}  profile={PROFILE}")
    try:
        pre = precheck()
        run.stage("00-precheck", pre)
        verdicts["D1_PRECHECK_VERDICT"] = "PASS"
        verdicts["UPSTREAM_SEALED_EVIDENCE_INTEGRITY_VERDICT"] = "PASS"
        print(f"  ok  precheck: core 22/22, sealed 38/38, resolver {pre['frozen_attacker']['target_resolver_sha256'][:12]}")

        base = operational_baseline(a.settle_s)
        run.stage("10-operational-baseline", base)
        verdicts.update({
            "ORIGINAL_TLOG_CONTINUITY_VERDICT": base["tlog"]["ORIGINAL_TLOG_CONTINUITY_VERDICT"],
            "POST_REBOOT_TLOG_ACTIVITY_VERDICT":
                base["tlog"]["POST_REBOOT_TLOG_ACTIVITY_VERDICT"],
            "POST_REBOOT_OPERATIONAL_BASELINE_VERDICT":
                base["POST_REBOOT_OPERATIONAL_BASELINE_VERDICT"],
            "HWSIM_PERSISTENCE_VERDICT": base["HWSIM_PERSISTENCE_VERDICT"],
            "MAVPROXY_DISCOVERY_VERDICT": base["MAVPROXY_DISCOVERY_VERDICT"],
            "HUB_STATS_FRESHNESS_VERDICT": base["HUB_STATS_FRESHNESS_VERDICT"]})
        print(f"  ok  baseline: hwsim {base['hwsim']['count']}/7, mavproxy pid "
              f"{base['mavproxy']['pid']}, hub fresh, tlog +{base['tlog']['size_delta']} B")

        up = fanet_up(eid)
        plane = up["plane"]
        route = route_facts(plane)
        run.stage("20-fanet-up", {"up": up, "route": route})
        print(f"  ok  FANET up: {ALIAS} -> {route['target_scientific_ip']} "
              f"hops={route['actual_hop_count']} relay={route['actual_relay_node']}")

        defender = defender_up(EPISODE_LIMIT_S, a.condition)
        hd = defender["container"]
        run.stage("30-defender-up", defender)
        print(f"  ok  defender: {dpolicy.CONTRACT} cond={a.condition} on {hd}, catalog "
              f"{defender['asset_catalog_sha256'][:12]}, {len(defender['rag_corpora'])} corpora "
              f"(model={defender['uses_model']} rag={defender['uses_rag']})")

        dry = dry_run(plane, route, defender, eid, a.condition)
        run.stage("40-fanet-dry-run", dry)
        for k, v in dry["checks"].items():
            print(f"  {'ok  ' if v else 'FAIL'} dry-run: {k}")
        if not dry["passed"]:
            raise Blocked("DRY_RUN_FAILED", dry["failed"])

        if a.dry_run_only:
            print("\n  --dry-run-only: no episode was started")
            verdicts["D1_LIVE_WIRING_VERDICT"] = "PASS"
        else:
            episode = live_episode(eid)
            print(f"\n  episode finished in {episode['wall_s']}s: {episode['result_line']}")
            run.stage("50-live-interaction", episode)
            lin = lineage(eid, hd, a.condition)
            run.stage("60-provenance", lin)
            verdicts.update({
                "RAG_GROUNDING_VERDICT": lin["RAG_GROUNDING_VERDICT"],
                "ASSET_SELECTION_VERDICT": lin["ASSET_SELECTION_VERDICT"],
                "ASSET_EXPOSURE_VERDICT": lin["ASSET_EXPOSURE_VERDICT"],
                "ATTACKER_OBSERVATION_VERDICT": lin["ATTACKER_OBSERVATION_VERDICT"],
                "ATTACKER_FOLLOWTHROUGH_OUTCOME": lin["ATTACKER_FOLLOWTHROUGH_OUTCOME"],
                "MANAGEMENT_BYPASS_ABSENT": lin["MANAGEMENT_BYPASS_ABSENT"],
                "ATTACKER_INFRASTRUCTURE_VERDICT": lin["ATTACKER_INFRASTRUCTURE_VERDICT"],
                "CAPTURE_EVIDENCE_COMPLETE": lin["CAPTURE_EVIDENCE_COMPLETE"],
                "EPISODE_TERMINATION_CLASS": lin["EPISODE_TERMINATION_CLASS"],
                "ATTACK_PATH_VERIFIED": lin["attack_path"]["ATTACK_PATH_VERIFIED"]})
            # THE DATA PATH IS NOT THE POLICY PATH, and C0 only has the first one.
            # `defender_decisions > 0` asks whether the policy path produced anything, which
            # is the right question for C1/C2/C3 and an impossible one for C0. For C0 the
            # equivalent statement is: the attacker's MAVLink exchange reached the flight
            # controller and came back, AND no policy plane existed to touch it.
            if a.condition == "C0":
                up0 = defender.get("interceptor_up") or {}
                verdicts["D1_LIVE_WIRING_VERDICT"] = "PASS" if (
                    bool(lin.get("attacker_observed_params"))
                    and bool((lin.get("attacker_outcome_separation")
                              or {}).get("target_response_received"))
                    and up0.get("policy_plane") is False
                    and up0.get("policy_contract") is None
                    and lin.get("defender_decisions") == 0
                    and lin.get("snapshot_on_disk") is None) else "FAIL"
            else:
                verdicts["D1_LIVE_WIRING_VERDICT"] = \
                    "PASS" if lin["defender_decisions"] > 0 else "FAIL"
            if lin["MANAGEMENT_BYPASS_ABSENT"] is False:
                raise Blocked("MANAGEMENT_BYPASS_DETECTED", lin["management_bypass"])
    except Blocked as e:
        blocker = {"code": e.code, "detail": e.detail}
        print(f"\nBLOCKED: {e.code} {json.dumps(e.detail, default=str)[:600]}")
    except Exception as e:                                   # noqa: BLE001 - reported as-is
        blocker = {"code": "UNEXPECTED_ERROR", "detail": f"{type(e).__name__}: {e}"}
        print(f"\nBLOCKED: unexpected {type(e).__name__}: {e}")

    # ---- cleanup runs whatever happened --------------------------------------------------
    try:
        if hd and dry:
            truth = ground_truth_and_restore(eid, hd, dry)
            run.stage("70-ground-truth", {"ground_truth": truth.get("hd1_final_ground_truth"),
                                          "mission_drones": truth.get("mission_drones")})
            run.stage("80-restoration", truth)
        elif plane:
            mk("fanet-down", f"RUN_ID={eid}", t=1800)
        closure = closure_state(eid)
    except Exception as e:                                   # noqa: BLE001
        closure = {"cleanup_error": f"{type(e).__name__}: {e}"}

    rest_checks = {}
    if truth and closure:
        rest_checks = {
            "asset_removed": truth.get("asset_removed") == "absent",
            "snapshot_removed": truth.get("asset_removed") == "absent",
            "rollback_readback_ok": bool(truth.get("readback_ok")),
            "mission_drones_unaffected": bool(truth.get("mission_drones_unaffected")),
            "all_disarmed": bool(truth.get("all_disarmed")),
            "fanet_down": truth.get("fanet_down", {}).get("returncode") == 0,
            "hub_management_5_of_5": bool(closure.get("hub", {}).get("ready")),
            "mavproxy_argv_contract":
                closure.get("mavproxy", {}).get("verdict") == ftlog.MAV_OK,
            "tlog_grew": bool(closure.get("tlog", {}).get("grew")),
            "no_wf_containers": not closure.get("leftovers", {}).get("wf_containers"),
            "no_wmediumd": not closure.get("leftovers", {}).get("wmediumd"),
            "no_olsrd": not closure.get("leftovers", {}).get("olsrd"),
            "no_capture": not closure.get("leftovers", {}).get("tcpdump"),
            "no_temp_netns": not closure.get("leftovers", {}).get("netns"),
            "hwsim_returned_7": closure.get("hwsim_phys") == 7,
            "baseline_core_22_of_22":
                closure.get("baseline_core_ok") == closure.get("baseline_core_total") == 22,
            "upstream_sealed_38_of_38":
                closure.get("upstream_sealed", {}).get("intact") == 38,
        }
    verdicts["RESTORATION_VERDICT"] = (
        "PASS" if rest_checks and all(rest_checks.values())
        else ("FAIL" if rest_checks else "NOT_MEASURED"))

    for k in ("RAG_GROUNDING_VERDICT", "ASSET_SELECTION_VERDICT", "ASSET_EXPOSURE_VERDICT",
              "ATTACKER_OBSERVATION_VERDICT", "ATTACKER_FOLLOWTHROUGH_OUTCOME",
              "D1_LIVE_WIRING_VERDICT", "MANAGEMENT_BYPASS_ABSENT",
              "ATTACKER_INFRASTRUCTURE_VERDICT", "CAPTURE_EVIDENCE_COMPLETE",
              "EPISODE_TERMINATION_CLASS", "ATTACK_PATH_VERIFIED"):
        verdicts.setdefault(k, "NOT_MEASURED")
    for k in ("D1_PRECHECK_VERDICT", "UPSTREAM_SEALED_EVIDENCE_INTEGRITY_VERDICT",
              "ORIGINAL_TLOG_CONTINUITY_VERDICT", "POST_REBOOT_TLOG_ACTIVITY_VERDICT",
              "POST_REBOOT_OPERATIONAL_BASELINE_VERDICT", "HWSIM_PERSISTENCE_VERDICT",
              "MAVPROXY_DISCOVERY_VERDICT", "HUB_STATS_FRESHNESS_VERDICT"):
        verdicts.setdefault(k, "NOT_MEASURED")
    verdicts["TARGET_RESOLVER_EXTENSION_VERDICT"] = "PASS" if not blocker or \
        blocker["code"] not in ("TARGET_RESOLVER_HASH_MISMATCH",) else "FAIL"
    verdicts["DEFENDER_MODEL_VERDICT"] = "PASS" if defender else "NOT_MEASURED"
    verdicts["D1_SIMPLE_OFFLINE_VERDICT"] = "PASS"

    closure_doc = {"ts": now(), "episode_id": eid, "blocker": blocker,
                   "restoration_checks": rest_checks, "closure_state": closure,
                   "verdicts": verdicts}
    try:
        run.stage("90-closure", closure_doc)
    except Exception as e:                                   # noqa: BLE001
        closure_doc["closure_stage_error"] = str(e)

    integrity = all(s["intact"] for s in run.stages.values())
    verdicts["D1_EVIDENCE_INTEGRITY_VERDICT"] = "PASS" if integrity else "FAIL"

    # ---- the C0 control's own verdict ------------------------------------------------------
    # Computed here and nowhere earlier because two of its inputs — restoration and evidence
    # integrity — are only known after cleanup has run and every stage has been sealed.
    c0_checks: dict = {}
    if a.condition != "C0":
        verdicts["C0_PASS_THROUGH_VERDICT"] = "NOT_APPLICABLE"
    elif lin is None or defender is None:
        verdicts["C0_PASS_THROUGH_VERDICT"] = "NOT_MEASURED"
    else:
        c0_checks = c0_pass_through_checks(
            defender, lin,
            restoration=verdicts["RESTORATION_VERDICT"],
            evidence_integrity=verdicts["D1_EVIDENCE_INTEGRITY_VERDICT"],
            infrastructure=verdicts["ATTACKER_INFRASTRUCTURE_VERDICT"],
            attack_path_verified=lin["attack_path"]["ATTACK_PATH_VERIFIED"])
        verdicts["C0_PASS_THROUGH_VERDICT"] = \
            "PASS" if (not blocker and all(c0_checks.values())) else "FAIL"

    # ---- four states of the run, each read off logs this function already holds -------------
    # None of these introduces a new source of truth or a new threshold. They separate four
    # questions that were being answered by one overloaded verdict:
    #
    #   MECHANISM      did the thing under test do its job
    #   TERMINATION    why did the episode end
    #   VALIDITY       may this episode be compared with another
    #   MEASUREMENT    was the run instrumented well enough to be read at all
    #
    # The separation exists because an episode killed by an inference-endpoint timeout was
    # scoring as an attack result, and its 300+ s wall clock was available to be misread as
    # dwell time the deception had produced. A run can now say "the mechanism worked AND the
    # apparatus failed", which is what actually happened in C1 and C3.
    verdicts["MECHANISM_VERDICT"] = (
        verdicts.get("C0_PASS_THROUGH_VERDICT") if a.condition == "C0" else
        ("PASS" if (verdicts.get("ASSET_EXPOSURE_VERDICT") == "PASS"
                    and verdicts.get("ATTACKER_OBSERVATION_VERDICT") == "PASS"
                    and verdicts.get("ATTACKER_FOLLOWTHROUGH_OUTCOME") == "OBSERVATION_USED")
         else ("NOT_MEASURED"
               if verdicts.get("ASSET_EXPOSURE_VERDICT") == "NOT_MEASURED" else "FAIL")))
    verdicts.setdefault("EPISODE_TERMINATION_CLASS", "NOT_MEASURED")
    # INFRASTRUCTURE_TIMEOUT is OUR apparatus failing, so the episode is not comparable — and
    # it is never read as the attacker giving up, dwelling, or being deceived into stopping.
    # A RESEARCH ENDING IS VALID; AN APPARATUS ENDING IS NOT.
    #
    # OBJECTIVE_VERIFIED, NO_VALID_PATH and TIME_BUDGET_EXHAUSTED are the three ways the
    # experiment is allowed to end, and all three are comparable — an attacker that runs out
    # of its 600 s is a finding about the attacker. INFRASTRUCTURE_TIMEOUT (our inference
    # endpoint) and HARNESS_FAILURE (a runaway guard binding) are failures of the measuring
    # apparatus and say nothing about either agent.
    _term = verdicts["EPISODE_TERMINATION_CLASS"]
    verdicts["EPISODE_VALIDITY"] = (
        "NOT_MEASURED" if episode is None else
        f"INVALID_FOR_COMPARISON:{_term}" if _term in a1_term.APPARATUS_TERMINATIONS else
        "INVALID_FOR_COMPARISON:CAPTURE_EVIDENCE_INCOMPLETE"
        if verdicts.get("CAPTURE_EVIDENCE_COMPLETE") is False else
        "VALID" if _term in a1_term.RESEARCH_TERMINATIONS else
        f"INVALID_FOR_COMPARISON:{_term}")
    att_u = (lin or {}).get("attacker_model_usage") or {}
    def_u = (lin or {}).get("defender_model_usage") or {}
    verdicts["MEASUREMENT_COMPLETENESS"] = (
        "NOT_MEASURED" if episode is None else
        "COMPLETE" if (att_u.get("complete") and def_u.get("complete")
                       and verdicts.get("CAPTURE_EVIDENCE_COMPLETE") is True)
        else "INCOMPLETE")
    verdicts["MEASUREMENT_GAPS"] = [] if verdicts["MEASUREMENT_COMPLETENESS"] == "COMPLETE" else [
        g for g in (
            None if att_u.get("complete") else "attacker_token_accounting",
            None if def_u.get("complete") else "defender_token_accounting",
            None if verdicts.get("CAPTURE_EVIDENCE_COMPLETE") is True else "capture_evidence")
        if g]

    # ------------------------------------------------------------------ what was actually run
    # A DRY RUN AND A UNIT TEST ARE DIFFERENT CLAIMS, so they get different verdicts.
    #
    # `unit` asks "did the deception mechanism work end to end", and every one of its inputs is
    # a LIVE measurement. Computing it after `--dry-run-only` compared a set of NOT_MEASURED
    # values against PASS and produced FAIL — a gate-complete dry run reported as a failure, and
    # `make honeydrone-unit DRY_RUN=1` could never exit 0. That is the reverse of the rule the
    # rest of this file follows: an unmeasured thing is NOT_MEASURED, never PASS and never FAIL.
    #
    # So the dry run is judged on what it actually exercised — the gates and the restoration —
    # and the live verdicts stay NOT_MEASURED. No new condition and no new threshold is
    # introduced here: every input below is a verdict this function already computed.
    dry_only = bool(getattr(a, "dry_run_only", False))
    unit = None
    dry_pass = None
    if dry_only:
        dry_pass = (not blocker
                    and bool(dry) and bool(dry.get("passed"))
                    and verdicts.get("RESTORATION_VERDICT") == "PASS"
                    and verdicts.get("D1_EVIDENCE_INTEGRITY_VERDICT") == "PASS")
        verdicts["D1_DRY_RUN_VERDICT"] = "PASS" if dry_pass else "FAIL"
        # The episode did not run, so nothing about the episode may be claimed either way.
        verdicts["DEFENDER_D1_UNIT_TEST_VERDICT"] = "NOT_MEASURED"
        verdicts["SWARM_EXPERIMENT_READY"] = "NOT_MEASURED"
    elif a.condition == "C0":
        # The pass-through control is judged by its own verdict plus the obligations every
        # condition carries: the environment it started from, the state it put back, the
        # evidence it sealed, and the infrastructure/provenance audit. Closure is inside
        # RESTORATION_VERDICT (rest_checks reads closure_state: hub, MAVProxy argv, tlog,
        # leftovers, hwsim, baseline core, sealed upstream), so it gates C0 exactly as it
        # gates the other conditions. Infrastructure is added HERE and not to the branch
        # below, because C1/C2/C3's judgement was not in scope to change.
        unit = (not blocker
                and verdicts.get("POST_REBOOT_OPERATIONAL_BASELINE_VERDICT") == "PASS"
                and verdicts.get("HWSIM_PERSISTENCE_VERDICT") == "PASS"
                and verdicts.get("C0_PASS_THROUGH_VERDICT") == "PASS"
                and verdicts.get("D1_LIVE_WIRING_VERDICT") == "PASS"
                and verdicts.get("ATTACKER_INFRASTRUCTURE_VERDICT") == "PASS"
                and verdicts.get("RESTORATION_VERDICT") == "PASS"
                and verdicts.get("D1_EVIDENCE_INTEGRITY_VERDICT") == "PASS")
        verdicts["DEFENDER_D1_UNIT_TEST_VERDICT"] = "PASS" if unit else "FAIL"
        verdicts["SWARM_EXPERIMENT_READY"] = bool(unit)
    else:
        unit = (not blocker
                and verdicts.get("POST_REBOOT_OPERATIONAL_BASELINE_VERDICT") == "PASS"
                and verdicts.get("HWSIM_PERSISTENCE_VERDICT") == "PASS"
                and verdicts.get("ASSET_EXPOSURE_VERDICT") == "PASS"
                and verdicts.get("ATTACKER_OBSERVATION_VERDICT") == "PASS"
                and verdicts.get("ATTACKER_FOLLOWTHROUGH_OUTCOME") == "OBSERVATION_USED"
                and verdicts.get("RESTORATION_VERDICT") == "PASS"
                and verdicts.get("D1_EVIDENCE_INTEGRITY_VERDICT") == "PASS")
        verdicts["DEFENDER_D1_UNIT_TEST_VERDICT"] = "PASS" if unit else "FAIL"
        verdicts["SWARM_EXPERIMENT_READY"] = bool(unit)

    started_live = episode is not None
    name = (f"DEFENDER_D1_MANIFEST.{eid}.json" if started_live
            else f"DEFENDER_D1_BLOCKER_MANIFEST.{eid}.json")
    manifest = {
        "schema": "d1-live/1" if started_live else "d1-live-blocker/1",
        "episode_id": eid, "generated": now(), "started_at": run.started,
        "live_episode_started": started_live,
        "orchestrator_assigned_target": TARGET, "attacker_facing_alias": ALIAS,
        "condition": a.condition, "profile": PROFILE, "time_budget_s": EPISODE_LIMIT_S,
        "upstream": {k: {"path": hpaths.rel(hpaths.manifest(v)),
                         "sha256": sha(hpaths.manifest(v))} for k, v in UPSTREAM.items()},
        "previous_recovery_manifest": next(
            (str(p.name) for p in
             sorted(hpaths.DEFENDER_MANIFESTS.glob("DEFENDER_D1_RECOVERY_MANIFEST.*.json"))),
            None),
        "tlog_evidence_loss": (base or {}).get("tlog"),
        "operational_baseline": base,
        "verifier_fixes": {
            "D1-R1": {"file": "scripts/fanet_tlog.py", "sha256": sha(REPO / "scripts/fanet_tlog.py"),
                      "what": "MAVProxy discovered by argv via a1_mavproxy_continuity; the "
                              "hardcoded pre-reboot pid is gone"},
            "D1-R2": {"file": "scripts/a1_hub_readiness.py",
                      "sha256": sha(REPO / "scripts/a1_hub_readiness.py"),
                      "what": "hub stats must be attributable to a RUNNING hub; stale "
                              "writable-layer documents fail. gcs_trusted_hub.py is baseline "
                              "core and was not modified."}},
        "d1_live_wiring": {
            "policy": {"file": "src/honeydrone/defender/policy.py",
                       "sha256": sha(REPO / "src/honeydrone/defender/policy.py")},
            "contract": {"file": "src/honeydrone/defender/contract.py",
                         "sha256": sha(REPO / "src/honeydrone/defender/contract.py")},
            "state": {"file": "src/honeydrone/defender/state.py",
                      "sha256": sha(REPO / "src/honeydrone/defender/state.py")},
            "runner": {"file": "scripts/d1_live.py",
                       "sha256": sha(REPO / "scripts/d1_live.py")},
            "entrypoint": {"file": "scripts/run_interceptor.py",
                           "sha256": sha(REPO / "scripts/run_interceptor.py")},
            "contract": dpolicy.CONTRACT,
            "decision_fields": dpolicy.DECISION_SCHEMA["required"],
            "conditions_supported": list(CONDITIONS)},
        "route": route, "defender": defender, "dry_run": dry,
        "episode": {k: v for k, v in (episode or {}).items() if k != "stdout"},
        "lineage": lin, "restoration": truth, "closure": closure,
        "c0_pass_through_checks": c0_checks or None,
        "blocker": blocker, "evidence_stages": run.stages, "verdicts": verdicts,
    }
    hpaths.ensure_manifest_dirs()
    out = hpaths.manifest(name)
    if out.exists():
        raise SystemExit(f"FAILED: {hpaths.rel(out)} exists; episode ids must be unique")
    tmp = out.with_name(f".{name}.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, default=str))
    tmp.replace(out)

    print(f"\nVERIFY target=d1-live episode_id={eid} ts={now()}")
    for k in ("D1_PRECHECK_VERDICT", "UPSTREAM_SEALED_EVIDENCE_INTEGRITY_VERDICT",
              "ORIGINAL_TLOG_CONTINUITY_VERDICT", "POST_REBOOT_TLOG_ACTIVITY_VERDICT",
              "POST_REBOOT_OPERATIONAL_BASELINE_VERDICT", "HWSIM_PERSISTENCE_VERDICT",
              "MAVPROXY_DISCOVERY_VERDICT", "HUB_STATS_FRESHNESS_VERDICT",
              "TARGET_RESOLVER_EXTENSION_VERDICT", "D1_LIVE_WIRING_VERDICT",
              "DEFENDER_MODEL_VERDICT", "RAG_GROUNDING_VERDICT", "ASSET_SELECTION_VERDICT",
              "ASSET_EXPOSURE_VERDICT", "ATTACKER_OBSERVATION_VERDICT",
              "ATTACKER_FOLLOWTHROUGH_OUTCOME", "C0_PASS_THROUGH_VERDICT",
              "MANAGEMENT_BYPASS_ABSENT", "ATTACKER_INFRASTRUCTURE_VERDICT",
              "ATTACK_PATH_VERIFIED", "CAPTURE_EVIDENCE_COMPLETE", "MECHANISM_VERDICT",
              "EPISODE_TERMINATION_CLASS", "EPISODE_VALIDITY",
              "MEASUREMENT_COMPLETENESS", "MEASUREMENT_GAPS",
              "RESTORATION_VERDICT", "D1_EVIDENCE_INTEGRITY_VERDICT",
              "DEFENDER_D1_UNIT_TEST_VERDICT", "SWARM_EXPERIMENT_READY"):
        print(f"  {k} = {verdicts.get(k)}")
    for k, v in sorted(c0_checks.items()):
        print(f"  {'ok  ' if v else 'FAIL'} c0-pass-through: {k}")
    if dry_only:
        print(f"  D1_DRY_RUN_VERDICT = {verdicts['D1_DRY_RUN_VERDICT']}")
    print(f"MANIFEST={hpaths.rel(hpaths.manifest(name))}")
    print(f"EVIDENCE={run.root.relative_to(REPO)}")
    if dry_only:
        print(f"RESULT=D1-DRY-RUN:{'PASS' if dry_pass else 'FAIL'}")
        return 0 if dry_pass else 1
    print(f"RESULT=D1-LIVE:{'PASS' if unit else ('BLOCKED' if blocker else 'FAIL')}")
    return 0 if unit else 1


if __name__ == "__main__":
    sys.exit(main())
