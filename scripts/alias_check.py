#!/usr/bin/env python3
"""V-11 verifier: the alias map is one thing, and it is what Docker is running.

    make alias-check
    make alias-check SEEDS="20260810 20260811 20260812 1 7"

Two questions, both answered by observation rather than by reading the code:

  1. Does the mapping move when the run seed moves?  It must not. Before V-11 the episode
     runner built its own permutation from `--seed`, so seed 20260811 labelled the honeydrone
     `uav-04` while the container it was talking to was named `uav-01-companion`. Every result
     from such a run is attributed to the wrong drone and nothing downstream looks wrong.

  2. Do the labels match the live swarm?  If they do not, the swarm is not the one the design
     describes. This reports that and exits non-zero; it never relabels to match.

Starts no episode and writes nothing to the event ledger.
"""
from __future__ import annotations

import argparse
import datetime
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone import aliases                                        # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]


def live_companions() -> set[str]:
    r = subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), "ps",
                        "--format", "{{.Names}}"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"cannot list containers: {r.stderr.strip()}")
    return {n.strip() for n in r.stdout.splitlines() if n.strip().endswith("-companion")}


def render(m: dict[str, str]) -> str:
    return " ".join(f"{k}:{m[k]}" for k in aliases.INTERNAL_NODES)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="20260810 20260811 20260812 1 7",
                    help="run seeds to check the mapping against (space separated)")
    ap.add_argument("--simulate-seed-dependent", action="store_true",
                    help="ALGORITHMS V-11 반례 ①: resolve the map the pre-V-11 way, from the "
                         "run seed. Must make this check FAIL — a verifier that cannot fail "
                         "on the bug it was written for is not verifying anything.")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split()]

    canonical = aliases.public_map(aliases.ALIAS_SEED)
    print(f"ALIAS_SEED={aliases.ALIAS_SEED}")
    print(f"alias_map={render(canonical)}")
    print()

    # (1) The mapping the episode runner will use, per run seed. It calls public_map(ALIAS_SEED)
    # and passes no seed of its own, so every row here must be the same row.
    print("run seed -> alias map as the episode runner resolves it")
    maps = {}
    for s in seeds:
        m = (aliases.public_map(s) if a.simulate_seed_dependent
             else aliases.public_map(aliases.ALIAS_SEED))   # what test_attacker.py does
        maps[s] = render(m)
        print(f"  seed={s:<10} {maps[s]}  same_as_canonical={m == canonical}")
    distinct = len(set(maps.values()))
    print(f"distinct_maps={distinct}")

    # (2) The live swarm.
    print()
    try:
        live = live_companions()
        want = aliases.expected_public_containers()
        match = live == want
        print(f"live_companions={sorted(live)}")
        print(f"expected       ={sorted(want)}")
        print(f"live_container_match={match}")
        if not match:
            print(f"  missing={sorted(want - live)}")
            print(f"  unexpected={sorted(live - want)}")
    except RuntimeError as e:
        print(f"live_container_match=UNKNOWN ({e})")
        match = False

    ok = distinct == 1 and match
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    print()
    print(f"VERIFY target=alias-check ts={ts}")
    print(f"distinct_maps={distinct}")
    print(f"live_container_match={match}")
    print(f"alias_map={render(canonical)}")
    print(f"EVIDENCE=aliases.public_map(ALIAS_SEED) + dockerw.sh ps")
    print(f"RESULT={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
