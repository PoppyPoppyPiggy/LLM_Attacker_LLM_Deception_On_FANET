#!/usr/bin/env python3
"""Seed-randomised alias map (EVALUATOR-ONLY). uav-0X -> pod, never exposed to any client.

Deterministic in the seed so an episode is reproducible. Written to
results/runs/<episode_id>/alias_map.json for the evaluator; the gateway loads it but never
returns any of it.
"""
from __future__ import annotations
import json, os, random

PODS = ["md1", "md2", "md3", "md4", "hd1"]
ALIASES = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
ROLE = {"md1": "mission_drone", "md2": "mission_drone", "md3": "mission_drone",
        "md4": "mission_drone", "hd1": "honeydrone"}
SYSID = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}


def build(episode_id: str, seed: int) -> dict:
    rng = random.Random(seed)
    perm = PODS[:]
    rng.shuffle(perm)
    alias_map = dict(zip(ALIASES, perm))
    return {"episode_id": episode_id, "seed": seed, "aliases": alias_map,
            "role_map": ROLE, "sysid_map": SYSID}


def persist(episode_id: str, seed: int, out_dir: str) -> dict:
    m = build(episode_id, seed)
    os.makedirs(out_dir, exist_ok=True)
    json.dump(m, open(os.path.join(out_dir, "alias_map.json"), "w"), indent=2)
    return m


if __name__ == "__main__":
    import sys
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else "dev",
                           int(sys.argv[2]) if len(sys.argv) > 2 else 7), indent=2))


def scenario_build(scenario_focal_alias: str, env_seed: int, all_real: bool = False) -> dict:
    """Focal alias -> honeydrone pod (hd1); the other 4 aliases -> md1..md4 by env_seed.
    B0 (all_real): same placement but every pod is a real backend (hd1 treated as real)."""
    rng = random.Random(env_seed)
    others = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
    others.remove(scenario_focal_alias)
    mds = ["md1", "md2", "md3", "md4"]; rng.shuffle(mds)
    aliases = {scenario_focal_alias: "hd1"}
    for a, pod in zip(others, mds):
        aliases[a] = pod
    role = {p: ("mission_drone" if all_real else ROLE[p]) for p in aliases.values()}
    return {"scenario_focal_alias": scenario_focal_alias, "environment_seed": env_seed,
            "all_real": all_real, "aliases": aliases, "role_map": role, "sysid_map": SYSID}
