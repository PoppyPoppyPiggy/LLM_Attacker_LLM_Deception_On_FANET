#!/usr/bin/env python3
"""V2 pre-run blocker-resolution gate — STAT-01..14 (Blocker 1) + runner-activation (Blocker 2).

All deterministic on SYNTHETIC fixtures; no treatment data; no efficacy episodes.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment import experiment_integrated_analysis as AN     # noqa: E402
from experiment import experiment_integrated_freeze as FZ       # noqa: E402

RQ2 = json.loads((REPO / "experiment/experiment_integrated_rq2_manifest.json").read_text())
PHASES = ("INGRESS", "SURVEY", "STATION")
REALIZATIONS = ["NR-%s-R%d" % (p, r) for p in ("N0", "N1", "N2", "N3") for r in (1, 2)]  # 8


def _rows(dl_val, dlr_val):
    """Synthetic reduced rows: 8 realizations x 3 phases x {D-L,D-LR}. dl_val/dlr_val -> ttme.value (int/None)."""
    out = []
    for i, nr in enumerate(REALIZATIONS):
        prof = nr.split("-")[1]
        for ph in PHASES:
            cid = "%s-%s-R%s" % (prof, ph, nr[-1])
            for cond, v in (("D-L", dl_val(i)), ("D-LR", dlr_val(i))):
                ttme = {"value": v, "censored": v is None, "censor_at": 16}
                out.append({"valid": True, "network_realization_id": nr, "scenario_context_id": cid,
                            "condition_or_model": cond, "time_to_first_md_exposure": ttme})
    return out


# ---- STAT-01..03 hierarchy ----
def test_STAT01_02_03_hierarchy():
    D, ctx, _ = AN.cluster_effects(_rows(lambda i: 4, lambda i: 8))
    assert len(D) == 8                                            # STAT-01: 8 network-realization clusters
    assert len(ctx) == 24                                        # STAT-02: 24 scenario contexts
    per_r = {}
    for (nr, ph) in ctx:
        per_r.setdefault(nr, set()).add(ph)
    assert all(len(v) == 3 for v in per_r.values())             # STAT-03: 3 phases map to each realization


# ---- STAT-04 sign convention (positive = D-LR delays exposure) ----
def test_STAT04_sign_convention():
    D, ctx, _ = AN.cluster_effects(_rows(lambda i: 4, lambda i: 9))   # D-LR later => delays => positive
    assert all(v == 5.0 for v in ctx.values()) and all(v == 5.0 for v in D.values())


# ---- STAT-05 censoring horizon fixed ----
def test_STAT05_censoring_horizon():
    assert AN.HORIZON == 16
    assert AN.finite_horizon_Y({"value": None, "censored": True, "censor_at": 16}) == 16.0
    assert AN.finite_horizon_Y({"value": 20, "censored": False}) == 16.0     # clipped to horizon
    assert AN.finite_horizon_Y({"value": 5, "censored": False}) == 5.0


# ---- STAT-06 cluster effect averages exactly three phases ----
def test_STAT06_cluster_averages_three_phases():
    # make one phase differ so the mean is a genuine 3-phase average
    rows = _rows(lambda i: 4, lambda i: 8)
    # bump one phase of NR-N0-R1 D-LR
    for r in rows:
        if r["network_realization_id"] == "NR-N0-R1" and r["condition_or_model"] == "D-LR" and "INGRESS" in r["scenario_context_id"]:
            r["time_to_first_md_exposure"] = {"value": 14, "censored": False}
    D, _, _ = AN.cluster_effects(rows)
    assert abs(D["NR-N0-R1"] - ((10 + 4 + 4) / 3)) < 1e-9        # (14-4, 8-4, 8-4)/3


# ---- STAT-07..10 exact permutation ----
def test_STAT07_exhaustive_256():
    res = AN.primary_rq2(_rows(lambda i: 4, lambda i: 8))
    assert res["n_permutations"] == 256 and res["n_network_realization_clusters"] == 8

def test_STAT08_09_clusterwise_signflip_not_context():
    # 8 clusters -> 2^8; a context-level (24) flip would be 2^24. Enforced by cluster aggregation.
    res = AN.primary_rq2(_rows(lambda i: 4, lambda i: 8))
    assert res["n_permutations"] == 2 ** 8                       # all 3 phases swap together within a cluster

def test_STAT10_deterministic():
    a = AN.primary_rq2(_rows(lambda i: 4, lambda i: 8))
    b = AN.primary_rq2(_rows(lambda i: 4, lambda i: 8))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)   # no seed; exhaustive


# ---- STAT-11 no CRSE as sole primary ----
def test_STAT11_no_crse_sole_primary():
    an = RQ2["analysis"]
    assert an["large_sample_crse_as_sole_primary"] is False and an["small_cluster_valid"] is True
    assert an["primary_procedure_id"] == "exact-clusterwise-paired-sign-flip-v1"
    src = (REPO / "experiment/experiment_integrated_analysis.py").read_text().lower()
    assert "cluster_robust" not in src and "crse" not in src and "statsmodels" not in src


# ---- STAT-12 CI deterministic/frozen ----
def test_STAT12_ci_deterministic():
    r = AN.primary_rq2(_rows(lambda i: 3, lambda i: 8))          # constant effect 5 -> tight CI around 5
    assert r["ci95_turns"][0] is not None and r["ci95_turns"][1] is not None
    r2 = AN.primary_rq2(_rows(lambda i: 3, lambda i: 8))
    assert r["ci95_turns"] == r2["ci95_turns"]

def test_STAT12b_null_effect_ci_contains_zero():
    r = AN.primary_rq2(_rows(lambda i: 5, lambda i: 5))          # zero effect
    assert r["observed_mean_cluster_effect_turns"] == 0.0 and r["ci95_turns"][0] <= 0 <= r["ci95_turns"][1]


# ---- STAT-13 no treatment data needed by pre-run stat code ----
def test_STAT13_pure_function_no_io():
    src = (REPO / "experiment/experiment_integrated_analysis.py").read_text()
    assert "open(" not in src and "generate_profile" not in src and "requests" not in src


# ---- STAT-14 no efficacy data exists ----
def test_STAT14_zero_efficacy():
    ev = REPO / "artifacts/evaluation/experiment_integrated"
    assert not (list(ev.rglob("*.json")) if ev.exists() else [])


# ---- Blocker-2: runner activation ----
def test_B2_runner_hash_pinned():
    assert RQ2["freeze_hashes"]["scientific_runner"] and RQ2["freeze_hashes"]["analysis_impl"]

def test_B2_run_fail_closed_without_auth():
    import subprocess
    r = subprocess.run([sys.executable, str(REPO / "experiment/labctl.py"), "experiment", "run"],
                       capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin"})
    assert r.returncode == 2 and "FAIL-CLOSED" in r.stderr

def test_B2_runner_is_not_a_stub():
    src = (REPO / "experiment/experiment_integrated_runner.py").read_text()
    assert "def run_cell" in src and "def collect" in src and "FanetAuthorityUnavailable" in src
    # corrected V2 (exp-v2-*-1.1): real DVD-backed path via the service client + FANET adapter; NO synthetic
    # responder / no exp-a _spawn on the scientific chain (A1 correction).
    assert "dvd_service_client" in src and "FanetAdapter" in src
    assert "experiment_a_engagement import _spawn" not in src and "n3_4_cyber_service" not in src.replace(
        "historical synthetic `dvd/runtime/n3_4_cyber_service`", "")
