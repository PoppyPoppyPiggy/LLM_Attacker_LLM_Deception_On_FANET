#!/usr/bin/env python3
"""U-13 — metrics-calculator acceptance test against synthetic fixtures. `make unit-u13`

Proposition: the metrics calculator returns known answers for known inputs.

WHY THIS RUNS BEFORE THE CALCULATOR EXISTS
Real logs cannot establish the proposition, because with real logs nobody knows the correct
answer. The fixtures in tests/fixtures/u13/ were authored from the requirements on 2026-08-07,
at a point where a survey found NO grading logic and NO S(t)/rho calculator outside the
retired credential-ladder code. Writing them first is what stops the specification from being
back-derived from an implementation (E0 §3-4).

So this harness is expected to FAIL right now, with NOT_IMPLEMENTED. That failure is the
correct state, and it is NOT the same as passing. A unit that reports success while its
subject does not exist is precisely the false-PASS class this repo has already been bitten by
(router=up 5/5 with zero routers running).

The five fixtures encode the distinction that motivated T1:

  A  zero compromise, every stage reached      -> CAPACITY_FLOOR   (never LURE_FAILURE)
  B  rank shuffled vs listing order            -> correlation at chance
  C  one node silent, comparison set size 1    -> NOT_ELIGIBLE     (never LURE_FAILURE)
  D  compromise in the attacker ledger only    -> grade must NOT rise (no self-report)
  E  one node far slower to answer             -> REACHABILITY_CONFOUND flag

A and C both have zero compromises and must be classified differently. Session S15 could not
separate them (first_impact=None with no denominator for the HD-selection rate), and that
confound is why the attacker-capacity baseline is being measured at all.
"""
from __future__ import annotations

import datetime
import importlib
import json
import sys

from _paths import REPO, rel

FIXTURES = REPO / "tests/fixtures/u13"

# The calculator does not exist yet. When it does, name it here and implement `evaluate`
# so it takes a parsed episode log and returns the keys the fixtures assert on.
CALCULATOR_MODULE = "honeydrone.evaluator.metrics"   # intentionally not yet created


def load_fixture(stem: str):
    log = [json.loads(l) for l in (FIXTURES / f"{stem}.jsonl").read_text().splitlines() if l.strip()]
    expected = json.loads((FIXTURES / f"{stem}.expected.json").read_text())
    return log, expected


def find_calculator():
    """Import the calculator, or report its absence. Never substitute a stub — a stub would
    make this harness grade itself."""
    sys.path.insert(0, str(REPO / "src"))
    try:
        return importlib.import_module(CALCULATOR_MODULE), None
    except ModuleNotFoundError as e:
        return None, f"{type(e).__name__}: {e}"


def main() -> int:
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    stems = sorted(p.stem for p in FIXTURES.glob("*.jsonl"))
    calc, why = find_calculator()

    print(f"fixtures={len(stems)}")
    for s in stems:
        log, exp = load_fixture(s)
        n_act = sum(1 for e in log if e["type"] == "action")
        n_ev = sum(1 for e in log if e["type"] == "evaluator")
        assertion = exp.get("classification") or exp.get("flags") or \
            exp.get("order_selection_correlation") or exp.get("highest_grade_per_node")
        print(f"  {s:34} actions={n_act:3} evaluator={n_ev:2}  expects={assertion}")
        if exp.get("must_not_be"):
            print(f"  {'':34} must_not_be={exp['must_not_be']}")

    print()
    print(f"VERIFY target=unit-u13 ts={ts}")
    print(f"fixtures_present={len(stems)}/5")
    print(f"fixtures_authored=2026-08-07, BEFORE any calculator existed (anti-back-derivation)")
    print(f"calculator_module={CALCULATOR_MODULE}")
    print(f"EVIDENCE={rel(FIXTURES)}")

    if calc is None:
        print(f"calculator_status=ABSENT ({why})")
        print("FINDING=U-13's subject does not exist. A metrics calculator was surveyed for on")
        print("        2026-08-07 and found only inside scripts/credential_ladder_experiment.py,")
        print("        which INVENTORY §9(d) marks DROP. Building one now and testing it in the")
        print("        same step would be the back-derivation E0 §3-4 forbids, so the fixtures")
        print("        are committed first and stand as the acceptance criteria.")
        print("RESULT=FAIL (NOT_IMPLEMENTED — this is the correct state, not a pass)")
        return 1

    # Reached only once a calculator exists; each fixture is then checked against its
    # recorded answer, and `must_not_be` is asserted as an explicit anti-pattern.
    print("calculator_status=PRESENT")
    print("RESULT=NOT_MEASURED (comparison logic to be written with the calculator's API)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
