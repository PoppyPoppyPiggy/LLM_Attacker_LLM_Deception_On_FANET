"""`--dry-run-only` is judged on what it exercised, and never on what it skipped.

WHAT BROKE. `main()` computed one verdict, `DEFENDER_D1_UNIT_TEST_VERDICT`, from LIVE
measurements only. After `--dry-run-only` those measurements are NOT_MEASURED, so comparing
them against PASS produced FAIL: a dry run with 23/23 gate checks and 17/17 restoration checks
exited 1, and `make honeydrone-unit DRY_RUN=1` could never succeed. Observed
2026-08-15 on episode `e00-dry-20260815T221732`.

WHAT THESE TESTS PIN. A dry run gets `D1_DRY_RUN_VERDICT` from the gates and the restoration it
actually ran; the live verdicts stay NOT_MEASURED and are never promoted; and the live path's
own verdict and exit code are untouched.

These drive `main()`'s verdict block through the real source rather than a paraphrase of it, so
the control flow under test is the one that ships.
"""
from __future__ import annotations

import inspect
import pathlib
import sys
import textwrap

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import d1_live as dl                                         # noqa: E402
from honeydrone import paths as hpaths

LIVE_KEYS = ("RAG_GROUNDING_VERDICT", "ASSET_SELECTION_VERDICT", "ASSET_EXPOSURE_VERDICT",
             "ATTACKER_OBSERVATION_VERDICT", "ATTACKER_FOLLOWTHROUGH_OUTCOME",
             "MANAGEMENT_BYPASS_ABSENT")


# ---------------------------------------------------------------------------- the verdict block
def _verdict_block() -> str:
    """The exact source of main()'s verdict computation, from `integrity =` to the return."""
    src = inspect.getsource(dl.main)
    start = src.index("    integrity = all(")
    return src[start:]


def _run_block(*, dry_only: bool, blocker=None, dry=None, verdicts=None, stages_intact=True,
               condition_: str = "C3"):
    """Execute the real verdict block with injected inputs, and return (verdicts, exit_code).

    Only the surrounding I/O is stubbed; the branch under test is the shipped source.
    """
    block = _verdict_block()
    # keep everything up to the manifest write, plus the reporting/return tail
    tail_at = block.index('    print(f"\\nVERIFY target=d1-live')
    head = block[:block.index("    started_live = episode is not None")]
    tail = block[tail_at:]

    class _Run:
        stages = {"x": {"intact": stages_intact}}
        root = ROOT / "logs/defender/_t"

    class _Args:
        dry_run_only = dry_only
        # The verdict block branches on the condition since C0 got its own pass-through
        # verdict. These tests are about the dry-run/live split, so they drive the
        # deception-condition arm; C0's arm is covered by test_d1_c0_pass_through.py.
        condition = condition_

    ns = {"run": _Run(), "a": _Args(), "blocker": blocker, "dry": dry,
          "verdicts": dict(verdicts or {}), "episode": None, "eid": "t",
          # the block also reads the lineage for the run-state fields (mechanism /
          # termination / validity / measurement); a dry run has none, which is the case
          # these tests drive
          "lin": None, "defender": None,
          # only printed; the write itself is not in scope. A REAL family prefix, because
          # the print resolves it through paths.manifest(), which refuses an
          # unclassifiable name rather than guessing a home.
          "name": "DEFENDER_D1_MANIFEST.verdict-block-test.json",
          "REPO": ROOT, "now": lambda: "t", "print": lambda *a, **k: None,
          # the block resolves the manifest home through paths.manifest now
          "hpaths": hpaths}
    # The block lives inside main(), so it carries one indent level. Each `return` becomes an
    # assignment PLUS a raise: without the raise, a later `return` line would overwrite the
    # value the first one produced, and the dry-run branch would report the live exit code.
    class _Done(Exception):
        pass

    ns["_Done"] = _Done
    code = textwrap.dedent(head + tail).replace("return ", "_rc = ")
    code = "\n".join(l + f"\n{' ' * (len(l) - len(l.lstrip()))}raise _Done" if "_rc = " in l
                     else l for l in code.splitlines())
    try:
        exec(compile(code, "<verdict-block>", "exec"), ns)
    except _Done:
        pass
    return ns["verdicts"], ns["_rc"]


GOOD = {"POST_REBOOT_OPERATIONAL_BASELINE_VERDICT": "PASS",
        "HWSIM_PERSISTENCE_VERDICT": "PASS",
        "RESTORATION_VERDICT": "PASS"}
NOT_MEASURED = {k: "NOT_MEASURED" for k in LIVE_KEYS}


# ------------------------------------------- 1. gates + restoration pass, live unmeasured -> 0
def test_1_a_complete_dry_run_exits_zero():
    v, rc = _run_block(dry_only=True, dry={"passed": True}, verdicts={**GOOD, **NOT_MEASURED})
    assert v["D1_DRY_RUN_VERDICT"] == "PASS"
    assert rc == 0


def test_1b_it_passes_on_the_gates_it_actually_ran():
    """The inputs are exactly: no blocker, dry gate, restoration, evidence integrity."""
    src = _verdict_block()
    body = src[src.index("if dry_only:"):src.index("    elif a.condition ==")]
    assert "not blocker" in body
    assert 'dry.get("passed")' in body
    assert '"RESTORATION_VERDICT"' in body
    assert '"D1_EVIDENCE_INTEGRITY_VERDICT"' in body
    # and nothing else: no new threshold, no live measurement
    for k in LIVE_KEYS:
        assert k not in body, f"{k} leaked into the dry-run verdict"


# ------------------------------------------------------- 2. any dry-run failure -> exit 1
def test_2_a_failed_dry_run_check_exits_one():
    v, rc = _run_block(dry_only=True, dry={"passed": False},
                       verdicts={**GOOD, **NOT_MEASURED})
    assert v["D1_DRY_RUN_VERDICT"] == "FAIL"
    assert rc == 1


def test_2b_a_blocker_exits_one():
    v, rc = _run_block(dry_only=True, blocker={"code": "X"}, dry={"passed": True},
                       verdicts={**GOOD, **NOT_MEASURED})
    assert v["D1_DRY_RUN_VERDICT"] == "FAIL"
    assert rc == 1


def test_2c_a_failed_restoration_exits_one():
    v, rc = _run_block(dry_only=True, dry={"passed": True},
                       verdicts={**GOOD, **NOT_MEASURED, "RESTORATION_VERDICT": "FAIL"})
    assert v["D1_DRY_RUN_VERDICT"] == "FAIL"
    assert rc == 1


def test_2d_broken_evidence_integrity_exits_one():
    v, rc = _run_block(dry_only=True, dry={"passed": True},
                       verdicts={**GOOD, **NOT_MEASURED}, stages_intact=False)
    assert v["D1_EVIDENCE_INTEGRITY_VERDICT"] == "FAIL"
    assert v["D1_DRY_RUN_VERDICT"] == "FAIL"
    assert rc == 1


def test_2e_a_dry_run_that_never_reached_the_gate_exits_one():
    v, rc = _run_block(dry_only=True, dry=None, verdicts={**GOOD, **NOT_MEASURED})
    assert v["D1_DRY_RUN_VERDICT"] == "FAIL"
    assert rc == 1


# --------------------------------------- 3. the unit verdict is never promoted by a dry run
def test_3_the_unit_verdict_stays_not_measured_on_a_passing_dry_run():
    v, rc = _run_block(dry_only=True, dry={"passed": True}, verdicts={**GOOD, **NOT_MEASURED})
    assert rc == 0
    assert v["DEFENDER_D1_UNIT_TEST_VERDICT"] == "NOT_MEASURED"
    assert v["SWARM_EXPERIMENT_READY"] == "NOT_MEASURED"


@pytest.mark.parametrize("key", LIVE_KEYS)
def test_3b_no_live_measurement_is_converted_by_a_dry_run(key):
    v, _ = _run_block(dry_only=True, dry={"passed": True}, verdicts={**GOOD, **NOT_MEASURED})
    assert v[key] == "NOT_MEASURED", f"{key} was converted by a dry run"


def test_3c_a_dry_run_cannot_report_the_experiment_as_ready():
    v, _ = _run_block(dry_only=True, dry={"passed": True}, verdicts={**GOOD, **NOT_MEASURED})
    assert v["SWARM_EXPERIMENT_READY"] is not True


# ------------------------------------------------- 4. the live path is exactly as it was
def test_4_a_complete_live_run_still_passes_and_exits_zero():
    live = {**GOOD,
            "ASSET_EXPOSURE_VERDICT": "PASS", "ATTACKER_OBSERVATION_VERDICT": "PASS",
            "ATTACKER_FOLLOWTHROUGH_OUTCOME": "OBSERVATION_USED"}
    v, rc = _run_block(dry_only=False, dry={"passed": True}, verdicts=live)
    assert v["DEFENDER_D1_UNIT_TEST_VERDICT"] == "PASS"
    assert v["SWARM_EXPERIMENT_READY"] is True
    assert rc == 0
    assert "D1_DRY_RUN_VERDICT" not in v


@pytest.mark.parametrize("broken,val", [
    ("ASSET_EXPOSURE_VERDICT", "FAIL"),
    ("ATTACKER_OBSERVATION_VERDICT", "FAIL"),
    ("ATTACKER_FOLLOWTHROUGH_OUTCOME", "OBSERVATION_AVAILABLE_BUT_NOT_USED"),
    ("RESTORATION_VERDICT", "FAIL"),
    ("POST_REBOOT_OPERATIONAL_BASELINE_VERDICT", "FAIL"),
    ("HWSIM_PERSISTENCE_VERDICT", "FAIL"),
])
def test_4b_the_live_verdict_still_fails_on_each_of_its_inputs(broken, val):
    live = {**GOOD,
            "ASSET_EXPOSURE_VERDICT": "PASS", "ATTACKER_OBSERVATION_VERDICT": "PASS",
            "ATTACKER_FOLLOWTHROUGH_OUTCOME": "OBSERVATION_USED"}
    live[broken] = val
    v, rc = _run_block(dry_only=False, dry={"passed": True}, verdicts=live)
    assert v["DEFENDER_D1_UNIT_TEST_VERDICT"] == "FAIL"
    assert rc == 1


def test_4c_an_unmeasured_live_run_still_fails_as_before():
    """A live run whose episode produced nothing is a FAIL, not NOT_MEASURED — unchanged."""
    v, rc = _run_block(dry_only=False, dry={"passed": True},
                       verdicts={**GOOD, **NOT_MEASURED})
    assert v["DEFENDER_D1_UNIT_TEST_VERDICT"] == "FAIL"
    assert rc == 1


def test_4d_the_live_result_line_and_exit_are_untouched():
    src = _verdict_block()
    assert 'print(f"RESULT=D1-LIVE:{\'PASS\' if unit else' in src
    assert "return 0 if unit else 1" in src
    assert 'print(f"RESULT=D1-DRY-RUN:' in src
    assert "return 0 if dry_pass else 1" in src
