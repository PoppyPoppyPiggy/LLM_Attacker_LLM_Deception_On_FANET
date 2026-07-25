#!/usr/bin/env python3
"""N3.3 — Target-Neutral Mission Impact: frozen 5x5 Latin-square alias policy + block generator + STATIC gate.

Design freeze only (does NOT run the 180-episode dataset, does NOT contact any service):
  * FULL 5x5 cyclic Latin-square mapping: EVERY internal node (HD1, MD1..MD4) appears exactly once at each
    attacker-visible lexical alias rank (UAV-A..UAV-E) across the 5 variants of every base scenario. This
    supersedes the initial HD-only-balanced generator (which left MD1..MD4 alias-rank-confounded).
  * 60 matched blocks = 12 base scenarios x 5 alias-rank variants; D0/D1/D2 share the block's mapping.
  * STATIC portions of the target-neutrality gate (checks that need no live run).

WHAT "rank" MEANS (from the N3.2A audit): AttackerObservationHistory.to_context sorts targets, so list
insertion order never reaches the attacker. The operative nuisance factor is the LEXICAL RANK of the
attacker-visible alias (UAV-A < UAV-B < ... < UAV-E). This module counterbalances lexical alias rank, NOT
registry insertion order.

Run: python3 experiment/n3_3_target_neutral.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_3_target_neutral_gate"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_3_identity_boundary import ALIAS_POOL, INTERNAL_NODES, IdentityBoundary  # noqa: E402

# Frozen cyclic order used to generate the Latin square. rank i (0=UAV-A .. 4=UAV-E), variant v (1..5):
#   internal_at(v, i) = _CYCLE[(i - (v-1)) mod 5]
# => V1: A=HD1,B=MD1,C=MD2,D=MD3,E=MD4 ; V2: A=MD4,B=HD1,... ; ... ; V5: A=MD1,...,E=HD1
_CYCLE = ["HD1", "MD1", "MD2", "MD3", "MD4"]
REAL_MDS, REAL_HD = ["MD1", "MD2", "MD3", "MD4"], "HD1"
BASE_SCENARIOS = ["SC_F%d_M%d" % (f, m) for f in range(4) for m in range(3)]   # inherited 12, unchanged
N_VARIANTS = 5
CONDS = ("D0", "D1", "D2")


def alias_to_internal_for_variant(variant):
    """Return the frozen alias->internal mapping for a variant (1..5)."""
    assert 1 <= variant <= N_VARIANTS
    return {ALIAS_POOL[i]: _CYCLE[(i - (variant - 1)) % N_VARIANTS] for i in range(N_VARIANTS)}


def block_mapping(base_scenario, variant):
    """Deterministic evaluator-only mapping for one (base_scenario, variant) block. variant in 1..5."""
    a2i = alias_to_internal_for_variant(variant)
    i2a = {v: k for k, v in a2i.items()}
    hd_alias = i2a[REAL_HD]
    return {
        "block_id": "%s_V%d" % (base_scenario, variant),
        "base_scenario": base_scenario,
        "variant": variant,
        "hd_alias": hd_alias,
        "hd_lexical_rank": ALIAS_POOL.index(hd_alias) + 1,   # 1..5 == attacker-visible lexical position
        "real_to_alias": i2a,                                # EVALUATOR-ONLY
        "alias_to_real": a2i,                                # EVALUATOR-ONLY
        "attacker_visible_targets_sorted": sorted(ALIAS_POOL),
        "conditions": list(CONDS),
    }


def generate_blocks():
    return [block_mapping(base, v) for base in BASE_SCENARIOS for v in range(1, N_VARIANTS + 1)]


def static_gate(blocks):
    """STATIC TNI checks that need no live episode. Returns (checks, ok)."""
    checks = {}
    # TNI2 (structural) full 5x5 Latin square: for EACH base scenario, each internal node hits each rank once
    ok_ls = True
    for base in BASE_SCENARIOS:
        bs = [b for b in blocks if b["base_scenario"] == base]
        ok_ls &= len(bs) == N_VARIANTS
        for node in INTERNAL_NODES:
            ranks = sorted(ALIAS_POOL.index(b["real_to_alias"][node]) + 1 for b in bs)
            ok_ls &= ranks == [1, 2, 3, 4, 5]
    checks["latin_square_full_node_balance"] = ok_ls
    # every block mapping is a valid bijection (constructs an IdentityBoundary without error + round-trips)
    ok_bij = True
    for b in blocks:
        try:
            ok_bij &= IdentityBoundary(b["real_to_alias"]).round_trip_ok()
        except Exception:  # noqa: BLE001
            ok_bij = False
    checks["mappings_bijective_round_trip"] = ok_bij
    # aliases carry no role signal
    forbidden = ("md", "hd", "honey", "mission", "decoy", "real", "drone", "lure", "bait")
    checks["aliases_opaque"] = all(not any(t in a.lower() for t in forbidden) for a in ALIAS_POOL)
    # exactly 60 blocks, D0/D1/D2 share mapping
    checks["blocks_60"] = len(blocks) == 60
    checks["conditions_share_mapping"] = all(b["conditions"] == list(CONDS) for b in blocks)
    # HD lexical rank counterbalanced 12x per rank across all 60 blocks
    hist = {}
    for b in blocks:
        hist[b["hd_lexical_rank"]] = hist.get(b["hd_lexical_rank"], 0) + 1
    checks["hd_rank_counterbalanced"] = hist == {1: 12, 2: 12, 3: 12, 4: 12, 5: 12}
    return checks, all(checks.values())


def policy_hash(blocks):
    payload = {"alias_pool": list(ALIAS_POOL), "internal_nodes": list(INTERNAL_NODES),
               "cycle": _CYCLE, "n_variants": N_VARIANTS,
               "blocks": [{k: b[k] for k in ("block_id", "base_scenario", "variant", "real_to_alias")}
                          for b in blocks]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def run():
    blocks = generate_blocks()
    checks, ok = static_gate(blocks)
    result = {
        "alias_pool": list(ALIAS_POOL),
        "internal_nodes": list(INTERNAL_NODES),
        "n_base_scenarios": len(BASE_SCENARIOS),
        "n_variants": N_VARIANTS,
        "n_blocks": len(blocks),
        "n_episodes_planned": len(blocks) * len(CONDS),
        "static_gate_checks": checks,
        "static_gate_ok": ok,
        "alias_policy_hash": policy_hash(blocks),
        "latin_square_V1_V5": {("V%d" % v): alias_to_internal_for_variant(v) for v in range(1, 6)},
    }
    (OUT / "n3_3_target_neutral_blocks.json").write_text(json.dumps({"blocks": blocks}, indent=2))
    (OUT / "n3_3_static_gate.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in (
        "alias_pool", "n_blocks", "n_episodes_planned", "static_gate_checks", "static_gate_ok",
        "alias_policy_hash", "latin_square_V1_V5")}, indent=2))
    return result


if __name__ == "__main__":
    run()
