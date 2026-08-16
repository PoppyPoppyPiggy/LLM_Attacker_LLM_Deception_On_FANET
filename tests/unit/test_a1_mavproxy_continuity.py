"""MAVProxy continuity judging, with injected observations. No Docker, no MAVProxy, no waiting.

The twelve cases §3 asks for. The one that matters most is case 2: before and after both
unobserved must FAIL, because the defect this module replaces passed exactly that situation.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import a1_mavproxy_continuity as mc          # noqa: E402

ARGV = "/usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
BASELINE = {"mavproxy": f"10 {ARGV}"}


def cand(pid, cmdline, state="S", comm="python3"):
    return {"pid": pid, "state": state, "comm": comm, "cmdline": cmdline,
            "argv": cmdline.split() if cmdline else []}


def snap(candidates, inode=4197376, size=1000, error=None, ts="2026-08-14T02:00:00-04:00"):
    return {"ts": ts, "container": "swarm-gcs", "tlog_path": "/mav.tlog",
            "probe": {"command": ["…"], "exit_code": 0 if error is None else 1, "error": error},
            "candidates": list(candidates),
            "tlog": {"inode": inode, "size": size} if inode is not None
            else {"inode": None, "size": None}}


def live_pair(before_size=1000, after_size=2000, pid=10, argv=ARGV):
    return snap([cand(pid, argv)], size=before_size), snap([cand(pid, argv)], size=after_size)


# ---- 1. one live process, pid and argv identical --------------------------------------------

def test_single_live_identical_passes():
    b, a = live_pair()
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "PASS", r["reasons"]
    assert r["reasons"] == []
    assert r["before"]["pid"] == 10 and r["after"]["pid"] == 10


# ---- 2. nothing observed on either side -----------------------------------------------------

def test_none_on_both_sides_is_never_a_pass():
    r = mc.evaluate(None, None, BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.NO_OBSERVATION}" in r["reasons"]
    assert f"after:{mc.NO_OBSERVATION}" in r["reasons"]
    # the exact defect: absence must not agree with absence
    assert r["before"]["pid"] is None and r["after"]["pid"] is None
    assert r["checks"]["pid_unchanged"] is False
    assert r["checks"]["argv_unchanged"] is False


def test_empty_candidate_lists_also_fail():
    r = mc.evaluate(snap([]), snap([]), BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.NO_LIVE_PROCESS}" in r["reasons"]


# ---- 3. only zombies ------------------------------------------------------------------------

def test_only_zombies_fails():
    z = snap([cand(60, "", state="Z"), cand(112, "", state="Z")])
    r = mc.evaluate(z, z, BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.ONLY_ZOMBIES}" in r["reasons"]
    assert f"after:{mc.ONLY_ZOMBIES}" in r["reasons"]


# ---- 4. live alongside zombies: the live one is used ----------------------------------------

def test_live_is_chosen_over_zombies():
    b = snap([cand(60, "", state="Z"), cand(10, ARGV), cand(112, "", state="Z")], size=1000)
    a = snap([cand(10, ARGV), cand(165, "", state="Z")], size=2000)
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "PASS", r["reasons"]
    assert r["before"]["selection"]["live_count"] == 1
    assert r["before"]["selection"]["zombie_count"] == 2
    assert r["checks"]["no_zombie_selected"] is True
    # exclusions carry a stated reason
    assert all("excluded_because" in e for e in r["before"]["selection"]["excluded"])


# ---- 5. two live candidates ------------------------------------------------------------------

def test_two_live_candidates_fails():
    two = snap([cand(10, ARGV), cand(77, ARGV)])
    r = mc.evaluate(two, two, BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.MULTIPLE_LIVE}" in r["reasons"]


# ---- 6. the pid moved -------------------------------------------------------------------------

def test_pid_change_fails():
    b = snap([cand(10, ARGV)], size=1000)
    a = snap([cand(4242, ARGV)], size=2000)
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "FAIL"
    assert mc.PID_CHANGED in r["reasons"]


# ---- 7. the argv changed ----------------------------------------------------------------------

def test_argv_change_fails():
    b = snap([cand(10, ARGV)], size=1000)
    a = snap([cand(10, ARGV + " --daemon")], size=2000)
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "FAIL"
    assert mc.ARGV_CHANGED in r["reasons"]


# ---- 8. disagrees with the baseline manifest --------------------------------------------------

def test_baseline_mismatch_fails():
    """The baseline binds the COMMAND. A different pid is not a mismatch — a pid does not
    survive a reboot, and requiring one failed a healthy episode on 2026-08-15 (see
    `test_a1_baseline_pid_contract.py`). A different argv still is."""
    other = "python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
    b, a = live_pair(pid=99, argv=other)
    r = mc.evaluate(b, a, {"mavproxy": f"10 {ARGV}"})
    assert r["verdict"] == "FAIL"
    assert f"{mc.BASELINE_MISMATCH}:argv" in r["reasons"]
    assert r["checks"]["matches_baseline_contract"] is False


def test_a_baseline_pid_that_differs_is_not_a_mismatch():
    b, a = live_pair(pid=99)
    r = mc.evaluate(b, a, {"mavproxy": f"10 {ARGV}"})
    assert r["verdict"] == "PASS", r["reasons"]
    assert not [x for x in r["reasons"] if x.endswith(":pid")]


def test_missing_master_endpoint_fails():
    argv = "/usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:15550"
    b, a = live_pair(argv=argv)
    r = mc.evaluate(b, a, {"mavproxy": f"10 {argv}"})
    assert r["verdict"] == "FAIL"
    assert mc.MASTER_MISSING in r["reasons"]


def test_missing_script_path_fails():
    argv = "/usr/bin/python3 /opt/other.py --master=udp:0.0.0.0:14550"
    b, a = live_pair(argv=argv)
    r = mc.evaluate(b, a, {"mavproxy": f"10 {argv}"})
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.NO_LIVE_PROCESS}" in r["reasons"] or mc.SCRIPT_MISSING in r["reasons"]


# ---- 9. the tlog inode changed ----------------------------------------------------------------

def test_tlog_inode_change_fails():
    b = snap([cand(10, ARGV)], inode=4197376, size=1000)
    a = snap([cand(10, ARGV)], inode=9999999, size=2000)
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "FAIL"
    assert mc.TLOG_INODE_CHANGED in r["reasons"]


# ---- 10. the tlog did not grow -----------------------------------------------------------------

def test_tlog_not_grown_fails():
    b, a = live_pair(before_size=5000, after_size=5000)
    r = mc.evaluate(b, a, BASELINE)
    assert r["verdict"] == "FAIL"
    assert mc.TLOG_NOT_GROWN in r["reasons"]

    b2, a2 = live_pair(before_size=5000, after_size=4000)     # truncated
    r2 = mc.evaluate(b2, a2, BASELINE)
    assert r2["verdict"] == "FAIL"
    assert mc.TLOG_NOT_GROWN in r2["reasons"]


# ---- 11. the probe itself failed ---------------------------------------------------------------

def test_probe_error_is_its_own_reason_code():
    broken = snap([], error="TimeoutExpired: docker exec")
    ok = snap([cand(10, ARGV)], size=2000)
    r = mc.evaluate(broken, ok, BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.PROBE_ERROR}" in r["reasons"]
    # a probe failure must NOT be reported as a process anomaly
    assert mc.PID_CHANGED not in r["reasons"]
    assert mc.ARGV_CHANGED not in r["reasons"]


def test_probe_exception_is_recorded_not_raised():
    def boom(cmd):
        raise subprocess.TimeoutExpired(cmd, 90)

    s = mc.probe("swarm-gcs", runner=boom)
    assert s["probe"]["error"].startswith("TimeoutExpired")
    assert s["candidates"] == []
    r = mc.evaluate(s, s, BASELINE)
    assert r["verdict"] == "FAIL"
    assert f"before:{mc.PROBE_ERROR}" in r["reasons"]


# ---- 12. the real baseline pid/argv string parses ------------------------------------------------

def test_real_baseline_string_parses_and_matches():
    real = "10 /usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"
    b, a = live_pair(pid=10, argv=real.split(" ", 1)[1])
    r = mc.evaluate(b, a, {"mavproxy": real})
    assert r["verdict"] == "PASS", r["reasons"]
    assert r["checks"]["matches_baseline_contract"] is True


def test_probe_parses_a_realistic_shell_output():
    out = ("CAND\t10\tS\tpython3\t/usr/bin/python3 /usr/local/bin/mavproxy.py "
           "--master=udp:0.0.0.0:14550 \n"
           "CAND\t60\tZ\tpython3\t\n"
           "TLOG\t4197376 1760694862\n")

    def runner(cmd):
        return subprocess.CompletedProcess(cmd, 0, out, "")

    s = mc.probe("swarm-gcs", runner=runner)
    assert s["tlog"] == {"inode": 4197376, "size": 1760694862}
    sel = mc.select_live(s)
    assert sel["live_count"] == 1 and sel["chosen"]["pid"] == 10
    assert sel["zombie_count"] == 1
