"""D1-R1 — the tlog's MAVProxy discovery, after the hardcoded pid was removed.

WHAT BROKE. `fanet_tlog.current_segment()` ran `ps -o pid=,args= -p 10 | grep mavproxy`.
Pid 10 was the ground station's MAVProxy in the session that line was written in. After the
2026-08-15 host reboot MAVProxy came back as pid 9, the probe matched nothing, and every
segment recorded since said "mavproxy: NOT RUNNING" about a live process. These tests pin the
replacement: discovery by ARGV, fail-closed on absence and on ambiguity, and no pid constant
anywhere in the module.
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import a1_mavproxy_continuity as mc                          # noqa: E402
import fanet_tlog as ft                                      # noqa: E402

GOOD_ARGV = "/usr/bin/python3 /usr/local/bin/mavproxy.py --master=udp:0.0.0.0:14550"


def snap(candidates, error=None, inode=4197376, size=1000):
    return {"ts": "2026-08-15T04:00:00-04:00", "container": "swarm-gcs",
            "tlog_path": "/mav.tlog",
            "probe": {"command": [], "exit_code": None if error else 0, "error": error},
            "candidates": candidates, "tlog": {"inode": inode, "size": size}}


def cand(pid, state="S", cmdline=GOOD_ARGV, comm="mavproxy.py"):
    import shlex
    return {"pid": pid, "state": state, "comm": comm, "cmdline": cmdline,
            "argv": shlex.split(cmdline) if cmdline else []}


def discover(candidates, error=None):
    return ft.discover_mavproxy("swarm-gcs", prober=lambda c: snap(candidates, error))


# --------------------------------------------------------------- 1. the healthy single case
def test_1_single_live_process_is_found_by_argv():
    d = discover([cand(9)])
    assert d["verdict"] == ft.MAV_OK
    assert d["pid"] == 9
    assert d["argv"] == GOOD_ARGV
    assert d["candidates_live"] == 1


# ------------------------------------------------------ 2. a CHANGED pid is not a failure
@pytest.mark.parametrize("pid", [1, 9, 10, 4321, 99999])
def test_2_any_pid_is_accepted_the_identity_is_the_argv(pid):
    """The defect was a pid constant. No pid may be privileged, including the old one."""
    d = discover([cand(pid)])
    assert d["verdict"] == ft.MAV_OK, f"pid {pid} was rejected"
    assert d["pid"] == pid


def test_2b_no_pid_literal_survives_in_executable_code():
    """Prose may describe the defect; CODE may not contain a pid. Strings and comments are
    stripped first so the docstring that explains the old `-p 10` does not defeat the check."""
    import io, tokenize
    src = pathlib.Path(ft.__file__).read_text()
    code = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type in (tokenize.COMMENT, tokenize.STRING):
            continue
        code.append(tok.string)
    body = " ".join(code)
    assert "-p 10" not in body
    assert not re.search(r"ps\s+-o[^\n]*-p\s+\d+", body), "a pid is hardcoded into a ps call"


# ------------------------------------------------------------------- 3. nothing is running
def test_3_no_candidates_fails_closed():
    d = discover([])
    assert d["verdict"] == ft.MAV_NONE
    assert d["pid"] is None


def test_3b_only_unrelated_processes_fail_closed():
    d = discover([cand(1, cmdline="/usr/bin/expect /init", comm="expect"),
                  cand(112, cmdline="python3 /tmp/gcs_trusted_hub.py 14551", comm="python3")])
    assert d["verdict"] == ft.MAV_NONE
    assert d["pid"] is None


# ------------------------------------------------------------------------- 4. zombies only
def test_4_zombies_only_is_reported_as_zombies_not_as_absence():
    d = discover([cand(10, state="Z"), cand(11, state="Z")])
    assert d["verdict"] == ft.MAV_ZOMBIE
    assert d["candidates_zombie"] == 2
    assert d["candidates_live"] == 0
    assert d["pid"] is None


def test_4b_a_zombie_never_wins_over_nothing():
    """A reaped child keeps its pid; it must not be selected."""
    d = discover([cand(10, state="Z")])
    assert d["pid"] is None
    assert any("zombie" in (e["why"] or "") for e in d["excluded"])


# ---------------------------------------------------------------------- 5. multiple live
def test_5_multiple_live_candidates_fail_rather_than_guess():
    d = discover([cand(9), cand(77)])
    assert d["verdict"] == ft.MAV_MULTIPLE
    assert d["pid"] is None, "ambiguity must not resolve to the first candidate"
    assert sorted(d["live_pids"]) == [9, 77]


def test_5b_one_live_beside_a_zombie_is_still_unambiguous():
    d = discover([cand(9), cand(10, state="Z")])
    assert d["verdict"] == ft.MAV_OK
    assert d["pid"] == 9


# ------------------------------------------------------------------------ 6. argv mismatch
def test_6_argv_without_the_expected_script_fails():
    d = discover([cand(9, cmdline="/usr/bin/python3 /opt/other/mavproxy_shim.py --master=x")])
    assert d["verdict"] == ft.MAV_SCRIPT


def test_6b_argv_without_the_master_endpoint_fails():
    d = discover([cand(9, cmdline="/usr/bin/python3 /usr/local/bin/mavproxy.py --daemon")])
    assert d["verdict"] == ft.MAV_MASTER


def test_6c_an_empty_cmdline_is_not_a_live_process():
    d = discover([cand(9, cmdline="")])
    assert d["verdict"] == ft.MAV_NONE


# -------------------------------------------------------------------- 7. probe failure
def test_7_probe_error_is_not_process_absence():
    d = discover([], error="Error: No such container: swarm-gcs")
    assert d["verdict"] == ft.MAV_PROBE_ERROR
    assert d["verdict"] != ft.MAV_NONE
    assert d["probe_error"]


def test_7b_a_raised_prober_is_reported_as_a_probe_error():
    def boom(_c):
        return mc.probe("swarm-gcs", runner=lambda cmd: (_ for _ in ()).throw(
            OSError("docker socket gone")))
    d = ft.discover_mavproxy("swarm-gcs", prober=boom)
    assert d["verdict"] == ft.MAV_PROBE_ERROR


def test_7c_none_is_never_equal_to_none():
    """Two unobserved ends must not agree. Both sides absent is still a failure."""
    assert discover([])["pid"] is None
    assert mc.evaluate(None, None)["verdict"] == "FAIL"


# ------------------------------------------------------------------ 8. live smoke test
@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not available")
def test_8_smoke_the_real_ground_station_is_discovered():
    r = subprocess.run(["docker", "ps", "--filter", "name=swarm-gcs", "--format", "{{.Names}}"],
                       capture_output=True, text=True)
    if "swarm-gcs" not in r.stdout:
        pytest.skip("swarm-gcs is not running")
    d = ft.discover_mavproxy()
    assert d["verdict"] == ft.MAV_OK, d
    assert isinstance(d["pid"], int) and d["pid"] > 0
    assert mc.SCRIPT in d["argv"] and mc.MASTER in d["argv"]
    assert d["candidates_live"] == 1
