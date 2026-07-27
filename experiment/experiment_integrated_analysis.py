#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 — FROZEN primary RQ2 small-cluster inference (Blocker-1 resolution).

Resolves the pre-run statistical-specification ambiguity: with only 8 independent OMNeT network-realization
clusters, ordinary large-sample cluster-robust SEs are INVALID as the sole primary inference. This module freezes
an EXACT (exhaustive, deterministic, seed-free) clusterwise paired sign-flip permutation test for the primary
contrast D-LR vs D-L on the already-frozen endpoint time_to_first_md_exposure (right-censored at the frozen
horizon). It NEVER inspects raw treatment data during pre-run; it operates on reduced Layer-2 rows and is fully
deterministic (tests validate it on synthetic fixtures). No efficacy is executed here.

Hierarchy (frozen): 8 network realizations x 3 mission phases = 24 scenario contexts. The 3 phases of a
realization SHARE its OMNeT trace and are NOT independent network samples -> aggregate to 8 cluster effects.
"""
from __future__ import annotations

import itertools

HORIZON = 16                     # frozen action budget = right-censoring horizon (ADR / exp-a stopping rule)
ALPHA = 0.05
_CI_STEP = 0.01                  # frozen deterministic CI-inversion grid step (turns); numerical tolerance
_CI_RANGE = HORIZON              # search shifts in [-HORIZON, +HORIZON]
PROCEDURE_ID = "exact-clusterwise-paired-sign-flip-v1"


def _phase_of(scenario_context_id: str) -> str:
    # e.g. "N0-INGRESS-R1" -> "INGRESS"
    return scenario_context_id.split("-")[1]


def finite_horizon_Y(ttme) -> float:
    """Deterministic representation of the FROZEN endpoint: Y = min(T_MD_exposure, horizon); censored -> horizon.
    ttme is the reducer's dict {value, censored, censor_at}. NOT a new endpoint."""
    if ttme is None or ttme.get("censored") or ttme.get("value") is None:
        return float(HORIZON)
    return float(min(ttme["value"], HORIZON))


def cluster_effects(rows):
    """From reduced rows -> (D[r] for the 8 clusters, per-context d[r,p], censoring counts).
    d[r,p] = Y[D-LR,r,p] - Y[D-L,r,p]  (positive = D-LR DELAYS MD exposure). D[r] = mean over the 3 phases."""
    by = {}                                                          # (realization, phase) -> {condition: Y}
    cens = {"D-L": 0, "D-LR": 0}
    for r in rows:
        if not r.get("valid", True):
            continue
        cond = r["condition_or_model"]
        if cond not in ("D-L", "D-LR"):
            continue
        nr = r["network_realization_id"]; ph = _phase_of(r["scenario_context_id"])
        ttme = r["time_to_first_md_exposure"]
        by.setdefault((nr, ph), {})[cond] = finite_horizon_Y(ttme)
        if isinstance(ttme, dict) and ttme.get("censored"):
            cens[cond] += 1
    context_d = {}
    for (nr, ph), cd in by.items():
        if "D-L" in cd and "D-LR" in cd:
            context_d[(nr, ph)] = round(cd["D-LR"] - cd["D-L"], 6)     # sign: + => D-LR delays exposure
    realizations = sorted({nr for (nr, _ph) in context_d})
    D = {}
    for nr in realizations:
        ds = [context_d[(nr, ph)] for (r2, ph) in context_d if r2 == nr]
        if ds:
            D[nr] = round(sum(ds) / len(ds), 6)                       # mean over the (<=3) phases of this cluster
    return D, context_d, cens


def _sign_flip_pvalue(effects):
    """Exact two-sided p from ALL 2^k clusterwise sign configurations (seed-free enumeration).
    statistic = mean of the k cluster-level effects."""
    k = len(effects)
    obs = sum(effects) / k
    n_ge = 0
    for signs in itertools.product((-1, 1), repeat=k):               # exhaustive: 2^k
        stat = sum(s * e for s, e in zip(signs, effects)) / k
        if abs(stat) >= abs(obs) - 1e-12:
            n_ge += 1
    return obs, n_ge / (2 ** k), 2 ** k


def _ci_by_inversion(effects):
    """95% CI = {delta : sign-flip test on (effects - delta) is NOT rejected at ALPHA}. Deterministic grid."""
    lo = hi = None
    delta = -_CI_RANGE
    while delta <= _CI_RANGE + 1e-9:
        shifted = [e - delta for e in effects]
        _, p, _ = _sign_flip_pvalue(shifted)
        if p >= ALPHA:
            if lo is None:
                lo = round(delta, 4)
            hi = round(delta, 4)
        delta += _CI_STEP
    return lo, hi


def primary_rq2(rows):
    """FROZEN primary RQ2 analysis: exact clusterwise paired sign-flip test on D-LR - D-L, plus effect + CI.
    Reports effect magnitude AND interval AND raw distributions AND censoring (never p-value alone)."""
    D, context_d, cens = cluster_effects(rows)
    realizations = sorted(D)
    effects = [D[r] for r in realizations]
    if len(effects) < 2:
        return {"procedure": PROCEDURE_ID, "n_clusters": len(effects), "insufficient_clusters": True}
    obs, pval, n_perm = _sign_flip_pvalue(effects)
    lo, hi = _ci_by_inversion(effects)
    return {
        "procedure": PROCEDURE_ID, "primary_contrast": "D-LR - D-L",
        "endpoint": "time_to_first_md_exposure (finite-horizon Y=min(T,%d), right-censored)" % HORIZON,
        "n_network_realization_clusters": len(effects), "n_permutations": n_perm,
        "observed_mean_cluster_effect_turns": round(obs, 4), "exact_two_sided_p": round(pval, 6),
        "ci95_turns": [lo, hi], "ci_method": "exhaustive sign-flip inversion (deterministic grid step %.2f)" % _CI_STEP,
        "cluster_effects": {r: D[r] for r in realizations},
        "context_level_paired_diffs": {("%s|%s" % (nr, ph)): context_d[(nr, ph)] for (nr, ph) in sorted(context_d)},
        "censored_counts": cens,
        "note": "8 clusters -> exact permutation is primary; NO large-sample cluster-robust SE used as sole inference",
    }


# ---- PREREGISTERED mission-threshold sensitivity (secondary / model-robustness; frozen pre-data) ----
def swarm_threshold_sensitivity(final_md_states, reachable_ids):
    """Deterministic terminal swarm-capability outcome for ALL feasible integer thresholds K in {1,2,3,4}.

    MODEL-ASSUMPTION robustness (docs/PRE_DATA_CORRECTION_PARAMETER_AND_NETWORK_RECONCILIATION.md §2): the primary
    endpoint does NOT depend on K; this only characterizes the modeled downstream swarm requirement. Frozen
    pre-data; thresholds never selected after data. `final_md_states` = {MD: state}; `reachable_ids` = set of
    FANET-reachable MDs at horizon."""
    from dvd.runtime import mission_state as _MS
    capable = {m for m, st in final_md_states.items() if st == _MS.OPERATIONAL and m in set(reachable_ids)}
    n_capable = len(capable)
    return {"n_capable_mds": n_capable, "reachable_ids": sorted(reachable_ids),
            "meets_requirement_by_K": {K: (n_capable >= K) for K in (1, 2, 3, 4)}}
