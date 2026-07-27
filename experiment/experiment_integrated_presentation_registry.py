#!/usr/bin/env python3
"""Corrected V2 — PRE-REGISTERED target presentation / alias registry (A2b deconfounding).

The frozen attacker confounded target ROLE with target POSITION: HD1 had the fixed alias `UAV-A` and targets
were `sorted(...)`, so the honeydrone was ALWAYS alphabetically first. This registry breaks BOTH couplings
(role<->alias and role<->position) with a PRE-DATA, deterministic, balance-constrained schedule.

Per `scenario_context_id` it freezes:
  * `role_to_alias`      — bijection true-node(MD1-4,HD1) -> attacker-visible alias(UAV-A..E). True role hidden.
  * `presentation_order` — the exact order aliases are shown to the attacker (NEVER re-sorted downstream).

Balance across the 24 scenarios (24/5 = 4.8, so perfect equality is impossible; require max-min count
imbalance <= 1):
  * every true role appears in every presentation POSITION within +-1;
  * every true role receives every ALIAS within +-1;
  * => no role (in particular HD1) is systematically first, and none systematically gets UAV-A.

Generation (§14): a FIXED-seed deterministic search proposes candidate schedules and accepts the first that
satisfies the balance constraints; the resulting EXPLICIT schedule is frozen to a manifest and is thereafter
authoritative (the search is not re-run at collection). `presentation_plan_id` + the two mappings are recorded
in each raw episode as design provenance (not efficacy).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from experiment.lab import scenario_registry as SR          # noqa: E402

REGISTRY_VERSION = "exp-v2-presentation-registry-1.0"
ROLES = ("MD1", "MD2", "MD3", "MD4", "HD1")                  # true nodes (hidden)
ALIASES = ("UAV-A", "UAV-B", "UAV-C", "UAV-D", "UAV-E")     # attacker-visible
SEARCH_SEED = 20260727                                       # fixed pre-registration search seed
MAX_IMBALANCE = 1
OUT = REPO / "experiment/experiment_integrated_presentation_registry.json"


def _imbalances(schedule):
    n = len(ALIASES)
    role_alias = {r: [0] * n for r in ROLES}
    role_pos = {r: [0] * n for r in ROLES}
    for plan in schedule:
        r2a = plan["role_to_alias"]
        order = plan["presentation_order"]
        for r in ROLES:
            role_alias[r][ALIASES.index(r2a[r])] += 1
            role_pos[r][order.index(r2a[r])] += 1
    def imb(counts):
        return max(max(c) - min(c) for c in counts.values())
    return imb(role_alias), imb(role_pos)


def _structured_schedule(sids, alias_step, order_step):
    """Latin-square construction. Scenario i (in fixed sid order): role_j -> alias[(j + i)*? ...].

    role_to_alias uses a cyclic shift s_i = (alias_step*i) % 5; presentation_order is ALIASES rotated by
    t_i = (order_step*i) % 5. Both mappings are bijections; over 24 scenarios each role's alias distribution and
    position distribution follow the shift-count distribution [5,5,5,5,4] => imbalance exactly 1."""
    n = len(ALIASES)
    sched = []
    for i, sid in enumerate(sids):
        s = (alias_step * i) % n
        t = (order_step * i) % n
        r2a = {ROLES[j]: ALIASES[(j + s) % n] for j in range(n)}          # cyclic role->alias bijection
        order = [ALIASES[(k + t) % n] for k in range(n)]                  # rotated presentation order
        sched.append({"scenario_context_id": sid, "role_to_alias": r2a, "presentation_order": order})
    return sched


def build() -> dict:
    sids = [c["scenario_context_id"] for c in SR.load_contexts()]
    if len(sids) != 24:
        raise RuntimeError("expected 24 scenario contexts, got %d" % len(sids))
    # Deterministic generation: enumerate coprime (alias_step, order_step) candidates (fixed order) and accept
    # the first satisfying the balance constraints. A fixed-seed RNG only breaks ties in candidate ordering.
    rng = random.Random(SEARCH_SEED)
    candidates = [(a, o) for a in (1, 2, 3, 4) for o in (1, 2, 3, 4)]
    rng.shuffle(candidates)
    best = None
    for attempt, (a, o) in enumerate(candidates):
        sched = _structured_schedule(sids, a, o)
        ia, ip = _imbalances(sched)
        if best is None or (ia + ip) < best[0]:
            best = (ia + ip, attempt, sched, ia, ip)
        if ia <= MAX_IMBALANCE and ip <= MAX_IMBALANCE:
            best = (ia + ip, attempt, sched, ia, ip)
            break
    _, attempt, sched, ia, ip = best
    if ia > MAX_IMBALANCE or ip > MAX_IMBALANCE:
        raise RuntimeError("no balanced schedule found (role_alias_imb=%d pos_imb=%d)" % (ia, ip))
    for i, plan in enumerate(sched):
        blob = json.dumps({k: plan[k] for k in ("role_to_alias", "presentation_order")}, sort_keys=True)
        plan["presentation_plan_id"] = "PP-%02d-%s" % (i, hashlib.sha256(blob.encode()).hexdigest()[:8])
    canonical = json.dumps([{k: p[k] for k in ("scenario_context_id", "role_to_alias", "presentation_order")}
                            for p in sched], sort_keys=True, separators=(",", ":"))
    return {"registry_version": REGISTRY_VERSION, "search_seed": SEARCH_SEED, "roles": list(ROLES),
            "aliases": list(ALIASES), "accepted_attempt": attempt, "role_alias_imbalance": ia,
            "position_imbalance": ip, "max_imbalance": MAX_IMBALANCE, "scenario_count": len(sched),
            "plans": {p["scenario_context_id"]: p for p in sched},
            "registry_hash": hashlib.sha256(canonical.encode()).hexdigest()}


def write() -> dict:
    reg = build()
    OUT.write_text(json.dumps(reg, indent=1) + "\n")
    return {"written": str(OUT), "scenarios": reg["scenario_count"], "role_alias_imbalance": reg["role_alias_imbalance"],
            "position_imbalance": reg["position_imbalance"], "registry_hash": reg["registry_hash"]}


def load() -> dict:
    return json.loads(OUT.read_text())


def plan_for(scenario_id: str, reg: dict | None = None) -> dict:
    return (reg or load())["plans"][scenario_id]


def alias_to_role(scenario_id: str, reg: dict | None = None) -> dict:
    p = plan_for(scenario_id, reg)
    return {a: r for r, a in p["role_to_alias"].items()}


if __name__ == "__main__":
    if "--check" in sys.argv:
        a, b = build()["registry_hash"], build()["registry_hash"]
        print(json.dumps({"deterministic": a == b, "registry_hash": a}, indent=1))
    else:
        print(json.dumps(write(), indent=1))
