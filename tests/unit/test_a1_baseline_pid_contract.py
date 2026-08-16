"""The baseline contract holds MAVProxy to its COMMAND, never to a pid.

WHAT BROKE. `FANET_BASELINE_MANIFEST.json` records MAVProxy as `"<pid> <argv>"` — the line as
it stood when the baseline was sealed. `evaluate()` parsed the pid out and required the current
process to have it. After the 2026-08-15 host reboot the ground station's MAVProxy came back as
pid 9 against a baseline recording pid 10, so `a1-closure` reported
`BASELINE_CONTRACT_MISMATCH:pid` on episode `a1-20260815T232120` — an episode in which the
process never moved (`pid_unchanged` and `argv_unchanged` both held, tlog inode unchanged, tlog
grew, params back at baseline, 5/5 disarmed, no leftovers).

That is the same defect `fanet_tlog.py` carried as a hardcoded `ps -p 10`, stored as data
instead of as code, and it contradicts this module's own rule: across a reboot a new pid is
EXPECTED, and only a missing or ambiguous observation is a failure.

WHAT THESE TESTS PIN. The pid comparison against the baseline is gone; everything else that
made the check meaningful still fails when it should.
"""
from __future__ import annotations

import pathlib
import shlex
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import a1_mavproxy_continuity as mc                          # noqa: E402

ARGV = "/usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
BASELINE = {"inode": 4197376, "size": 1642704252, "mavproxy": f"10 {ARGV}"}


def snap(pid, argv=ARGV, *, inode=4197376, size=1000, state="S"):
    return {"ts": "2026-08-15T23:00:00-04:00", "container": "swarm-gcs",
            "tlog_path": "/mav.tlog",
            "probe": {"command": [], "exit_code": 0, "error": None},
            "candidates": [{"pid": pid, "state": state, "comm": "mavproxy.py",
                            "cmdline": argv, "argv": shlex.split(argv) if argv else []}],
            "tlog": {"inode": inode, "size": size}}


def ev(before, after, baseline=BASELINE):
    return mc.evaluate(before, after, baseline)


# --------------------------------- 1. a reboot-changed pid is not a contract violation
def test_1_a_pid_that_differs_from_the_baseline_passes_when_argv_matches():
    """The exact shape of episode a1-20260815T232120: baseline pid 10, live pid 9."""
    r = ev(snap(9, size=1000), snap(9, size=2000))
    assert r["verdict"] == "PASS", r["reasons"]
    assert r["checks"]["matches_baseline_contract"] is True
    assert not [x for x in r["reasons"] if x.endswith(":pid")]


@pytest.mark.parametrize("pid", [1, 9, 10, 4321, 99999])
def test_1b_no_pid_value_is_privileged_by_the_baseline(pid):
    r = ev(snap(pid, size=1000), snap(pid, size=2000))
    assert r["verdict"] == "PASS", f"pid {pid}: {r['reasons']}"


def test_1c_the_pid_comparison_is_gone_from_the_source():
    import inspect, io, tokenize
    src = inspect.getsource(mc.evaluate)
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    assert "bl_pid" not in code, "the baseline pid comparison survived"
    assert "bl_argv" in code, "the baseline argv comparison was removed too"


# ------------------------------------- 2. within-episode continuity is NOT relaxed
def test_2_a_pid_that_changes_across_the_episode_fails():
    r = ev(snap(9, size=1000), snap(77, size=2000))
    assert r["verdict"] == "FAIL"
    assert mc.PID_CHANGED in r["reasons"]
    assert r["checks"]["pid_unchanged"] is False


def test_2b_an_argv_that_changes_across_the_episode_fails():
    other = "/usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14551"
    r = ev(snap(9, size=1000), snap(9, other, size=2000))
    assert r["verdict"] == "FAIL"
    assert mc.ARGV_CHANGED in r["reasons"]
    assert r["checks"]["argv_unchanged"] is False


# ---------------------------------------------- 3. the baseline ARGV contract still binds
def test_3_an_argv_that_differs_from_the_baseline_fails():
    """Still the expected script and endpoint — so it stays LIVE and reaches the baseline
    comparison — but not the command the baseline recorded."""
    other = "python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
    r = ev(snap(9, other, size=1000), snap(9, other, size=2000))
    assert r["verdict"] == "FAIL"
    assert f"{mc.BASELINE_MISMATCH}:argv" in r["reasons"]
    assert r["checks"]["matches_baseline_contract"] is False


def test_3b_a_baseline_line_without_a_pid_prefix_still_compares_argv():
    r = ev(snap(9, size=1000), snap(9, size=2000), baseline={**BASELINE, "mavproxy": ARGV})
    assert r["verdict"] == "PASS", r["reasons"]
    other = "python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
    bad = ev(snap(9, other, size=1000), snap(9, other, size=2000),
             baseline={**BASELINE, "mavproxy": ARGV})
    assert f"{mc.BASELINE_MISMATCH}:argv" in bad["reasons"]


# ------------------------------------- 4. script and endpoint checks are untouched
def test_4_a_missing_expected_script_fails():
    other = "/usr/bin/python3 /usr/local/bin/other.py --master=udp:0.0.0.0:14550"
    r = ev(snap(9, other, size=1000), snap(9, other, size=2000))
    assert r["verdict"] == "FAIL"
    assert r["checks"]["argv_runs_expected_script"] is False


def test_4b_a_missing_master_endpoint_fails():
    other = "/usr/bin/python3 /usr/local/bin/mavproxy.py --daemon"
    r = ev(snap(9, other, size=1000), snap(9, other, size=2000))
    assert r["verdict"] == "FAIL"
    assert mc.MASTER_MISSING in r["reasons"]
    assert r["checks"]["argv_has_master_endpoint"] is False


# ------------------------------------------------- 5. tlog continuity is untouched
def test_5_a_changed_tlog_inode_fails():
    r = ev(snap(9, size=1000, inode=1), snap(9, size=2000, inode=2))
    assert r["verdict"] == "FAIL"
    assert mc.TLOG_INODE_CHANGED in r["reasons"]


def test_5b_a_tlog_that_did_not_grow_fails():
    r = ev(snap(9, size=2000), snap(9, size=2000))
    assert r["verdict"] == "FAIL"
    assert mc.TLOG_NOT_GROWN in r["reasons"]


# ------------------------------------ 6. absence is still never agreement
def test_6_an_unobserved_side_still_fails():
    assert mc.evaluate(None, snap(9), BASELINE)["verdict"] == "FAIL"
    assert mc.evaluate(snap(9), None, BASELINE)["verdict"] == "FAIL"
    assert mc.evaluate(None, None, BASELINE)["verdict"] == "FAIL"


def test_6b_zombies_and_ambiguity_still_fail():
    z = snap(9, size=1000)
    z["candidates"][0]["state"] = "Z"
    assert ev(z, snap(9, size=2000))["verdict"] == "FAIL"
    two = snap(9, size=1000)
    two["candidates"].append({"pid": 77, "state": "S", "comm": "mavproxy.py",
                              "cmdline": ARGV, "argv": shlex.split(ARGV)})
    r = ev(two, snap(9, size=2000))
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.MULTIPLE_LIVE}" in r["reasons"]
