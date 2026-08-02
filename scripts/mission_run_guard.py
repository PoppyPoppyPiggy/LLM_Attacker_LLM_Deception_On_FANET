#!/usr/bin/env python3
"""Shared fail-closed guards for the mission measurement pipeline (FANET-0R sections 6 and 10).

Two responsibilities:

  assert_barrier_ok(log_dir)   — refuse to process a run whose ready barrier did not complete
                                 with every expected peer, or that emitted any application
                                 packet before the shared epoch.
  claim_run_dir(run_id, ...)   — allocate results/runs/<run_id>/ and refuse to reuse one that
                                 already exists unless --overwrite was passed explicitly.

Both raise SystemExit with a non-zero status. Callers must not catch and continue.
"""
from __future__ import annotations
import os, sys, json, glob, hashlib, subprocess, datetime

REPO = "/home/user/honeydrone"
RUNS = f"{REPO}/results/runs"
RETIRED_TOKENS = ("N0", "N1", "N2", "N3")


class RunGuardError(SystemExit):
    pass


def _fail(code: str, detail: str) -> None:
    raise RunGuardError(f"{code}:\n{detail}")


def assert_barrier_ok(log_dir: str, expected_peers: int = 5) -> dict:
    """Fail closed unless the barrier completed for every node. Returns a summary dict."""
    bars = sorted(glob.glob(os.path.join(log_dir, "barrier_*.json")))
    if not bars:
        _fail("BARRIER_EVIDENCE_MISSING",
              f"  no barrier_*.json under {log_dir}\n"
              "  A run without barrier evidence cannot be validated and is rejected.")
    nodes = [json.load(open(b)) for b in bars]

    if len(nodes) != expected_peers:
        _fail("BARRIER_INCOMPLETE",
              f"  barrier records: {len(nodes)}, expected {expected_peers}\n"
              f"  present: {sorted(n['node'] for n in nodes)}")
    bad = [n["node"] for n in nodes if not n.get("barrier_ok")]
    if bad:
        _fail("BARRIER_INCOMPLETE", f"  nodes with barrier_ok=false: {bad}")
    invalid = [n["node"] for n in nodes if n.get("run_valid") is False]
    if invalid:
        _fail("RUN_MARKED_INVALID", f"  nodes reporting run_valid=false: {invalid}")
    ready = [n.get("ready_peers", len(n.get("peer_ready_ns", {}))) for n in nodes]
    if any(r != expected_peers for r in ready):
        _fail("BARRIER_INCOMPLETE",
              f"  ready_peers per node: {dict(zip([n['node'] for n in nodes], ready))}"
              f" (expected {expected_peers} everywhere)")
    epochs = {n.get("mission_epoch_ns") for n in nodes}
    if len(epochs) != 1 or None in epochs:
        _fail("BARRIER_EPOCH_DISAGREEMENT", f"  distinct mission_epoch_ns values: {epochs}")

    # No application packet may precede the shared epoch.
    pre = 0
    offered = 0
    for fp in glob.glob(os.path.join(log_dir, "send_*.jsonl")):
        for ln in open(fp):
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("event"):          # barrier abort events are not application packets
                _fail("RUN_ABORTED_BEFORE_APPLICATION_TRAFFIC",
                      f"  abort event present in {os.path.basename(fp)}: {r['event']}")
            offered += 1
            if r.get("pre_barrier"):
                pre += 1
    if pre:
        _fail("PRE_BARRIER_APPLICATION_TRAFFIC",
              f"  {pre} application packets were sent before the shared epoch")
    if offered <= 0:
        _fail("NO_APPLICATION_TRAFFIC", "  application_offered is 0; nothing to process")

    return {"expected_peers": expected_peers, "ready_peers": expected_peers,
            "barrier_ok": True, "mission_epoch_ns": epochs.pop(),
            "pre_barrier_application_packets": 0, "raw_send_records": offered}


def assert_no_retired_tokens(paths, label="artifact") -> None:
    """Refuse artifacts carrying a retired profile label (FANET-0R section 3)."""
    import re
    hits = []
    for p in paths:
        if not os.path.exists(p):
            continue
        txt = open(p, errors="replace").read()
        for tok in RETIRED_TOKENS:
            if re.search(rf"\b{tok}\b", txt):
                hits.append(f"{os.path.basename(p)}: {tok}")
    if hits:
        _fail("RETIRED_PROFILE_LABEL_IN_ARTIFACT",
              f"  {label} carries retired N-series labels: {sorted(set(hits))}\n"
              "  Use a neutral run id such as FANET-STATIC-BARRIER-S07.")


def sha256(path: str) -> str | None:
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None


def claim_run_dir(run_id: str, overwrite: bool = False) -> str:
    """results/runs/<run_id>/ — fail closed if it already exists."""
    for tok in RETIRED_TOKENS:
        import re
        if re.search(rf"\b{tok}\b", run_id):
            _fail("RETIRED_PROFILE_LABEL_IN_RUN_ID",
                  f"  run_id '{run_id}' contains the retired label '{tok}'.\n"
                  "  Use a neutral id such as FANET-STATIC-BARRIER-S07.")
    d = os.path.join(RUNS, run_id)
    if os.path.exists(d) and not overwrite:
        _fail("RUN_DIRECTORY_EXISTS",
              f"  {d}\n"
              "  Results are immutable by default. Choose a new run_id, or pass --overwrite\n"
              "  (development only; it is recorded in the manifest and must not be used for\n"
              "  a run whose numbers will be published).")
    os.makedirs(d, exist_ok=True)
    return d


def write_run_manifest(run_dir: str, run_id: str, *, run_type: str, seed=None,
                       inputs: dict | None = None, configs: dict | None = None,
                       outputs: dict | None = None, overwrite_used: bool = False,
                       run_valid: bool = True, extra: dict | None = None) -> dict:
    man = {
        "run_id": run_id,
        "run_type": run_type,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                                        capture_output=True, text=True).stdout.strip(),
        "seed": seed,
        "input_hashes": inputs or {},
        "config_hashes": configs or {},
        "output_hashes": outputs or {},
        "overwrite_used": overwrite_used,
        "run_valid": run_valid,
    }
    if extra:
        man.update(extra)
    json.dump(man, open(os.path.join(run_dir, "run_manifest.json"), "w"), indent=2)
    return man


if __name__ == "__main__":
    # CLI: mission_run_guard.py check-barrier <log_dir>
    if len(sys.argv) >= 3 and sys.argv[1] == "check-barrier":
        s = assert_barrier_ok(sys.argv[2])
        print(f"BARRIER_OK ready={s['ready_peers']}/{s['expected_peers']} "
              f"epoch={s['mission_epoch_ns']} pre_barrier={s['pre_barrier_application_packets']} "
              f"raw_send_records={s['raw_send_records']}")
    else:
        print(__doc__)
