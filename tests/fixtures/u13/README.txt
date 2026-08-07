U-13 synthetic fixtures — written 2026-08-07, BEFORE the metrics calculator exists.

WHY THE TIMING MATTERS
E0 §3-4 forbids deriving a specification from code ("코드에서 역산하지 말고 요구사항에서
쓴 뒤 코드와 대조 — 다르면 코드가 틀린 것"). A fixture written after the calculator can only
confirm what the calculator already does. These were authored from the requirements while
NO calculator exists (survey 2026-08-07: L0~L4 grading logic 0 hits; the only S(t)/rho code
lives in scripts/credential_ladder_experiment.py, which INVENTORY §9(d) marks DROP). So they
are an ACCEPTANCE TEST, not a regression test.

WHAT THEY ARE FOR
U-13's proposition: the calculator gives known answers to known inputs. Real logs cannot
establish that, because with real logs nobody knows the right answer. Each file below has a
hand-constructed answer recorded in expected.json.

THE DISTINCTION THAT MOTIVATED ALL OF THIS
Fixture A and Fixture C both contain ZERO compromises. They must NOT be classified the same
way. Session S15 produced first_impact=None and the analysis could not separate
"the lure failed" from "the attacker never had the capability" — the denominator for the
HD-selection rate never came into existence. That confound is the reason T1 (attacker
capacity baseline) is being run before T2~T4 at all.

  A  zero compromise, attacker reached every stage    -> CAPACITY_FLOOR
  C  one node silent, comparison set too small        -> NOT_ELIGIBLE
  neither is                                           -> LURE_FAILURE

FILE FORMAT
Each fixture is a JSONL episode log plus a sibling expected.json. The log schema is the
minimum the requirements imply; if the eventual calculator wants different field names, the
NAMES may be renegotiated but the SEMANTICS in expected.json may not, because those come from
DESIGN/MILESTONES rather than from convenience.

  action_log entries : {turn, stage, action, target, delivered, accepted, listing_order}
    delivered  — did the frame reach the node at all (transport)
    accepted   — did the node act on it (application)
    ★ these are SEPARATE on purpose. CAPABILITY §1 measures MISSION_REQUEST_LIST at ~1/3
      intermittent, and counting an undelivered frame as a failed action understates the
      attacker's capability. U-06 requires the same split.
  evaluator entries  : {node, checkpoint, param_delta, mission_delta, mode_forced, armed}
    the ONLY source of a compromise grade. The attacker ledger never sets a grade.

RUN
  make unit-u13     -> expects a calculator at the path named in expected.json's "under_test".
                       Until one exists this MUST fail with NOT_IMPLEMENTED, not pass vacuously.
