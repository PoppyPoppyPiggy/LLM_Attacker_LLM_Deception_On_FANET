#!/usr/bin/env python3
"""V2 collection operator-wrapper gate — NO-science paths only. No efficacy episodes are generated."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAP = REPO / "scripts/run_scientific_integrated.sh"
TMUX = REPO / "scripts/start_scientific_integrated_tmux.sh"


def _run(*args, timeout=120):
    return subprocess.run(["bash", str(WRAP), *args], capture_output=True, text=True, timeout=timeout, cwd=str(REPO))


def test_W_scripts_exist_and_executable():
    assert WRAP.exists() and TMUX.exists()
    assert WRAP.read_text().startswith("#!/usr/bin/env bash")


def test_W_bash_syntax_valid():
    for s in (WRAP, TMUX):
        r = subprocess.run(["bash", "-n", str(s)], capture_output=True, text=True)
        assert r.returncode == 0, "%s: %s" % (s.name, r.stderr)


def test_W_strict_mode_and_traps():
    src = WRAP.read_text()
    assert "set -Eeuo pipefail" in src
    assert "trap on_err ERR" in src and "trap on_int INT TERM" in src and "trap on_exit EXIT" in src


def test_W_no_scientific_variables_in_wrapper():
    src = WRAP.read_text()
    # operational config must NOT expose editable scientific variables
    for bad in ("SEED=", "MODEL=qwen", "CONDITION=", "NETWORK=N", "MISSION_PHASE=", "MAX_TURNS=",
                "TEMPERATURE=", "CENSOR", "STOPPING"):
        assert bad not in src, bad


def test_W_operational_config_present():
    src = WRAP.read_text()
    for v in ("AUTO_START_DVD", "AUTO_STOP_DVD", "REQUIRE_MANUAL_CHECKPOINT_BETWEEN_RQ2_RQ1",
              "AUTO_REDUCE", "AUTO_ANALYZE", "MIN_FREE_GB", "OPERATOR_LOG_DIR", "KEEP_DVD_UP_ON_FAILURE"):
        assert v in src


def test_W_no_scientific_cell_retry_loop():
    src = WRAP.read_text()
    # health-check retries are allowed; scientific-cell retry loops are not
    assert "NOT scientific-cell retries" in src
    assert "retry N times" not in src.lower()
    # the run function must not wrap `experiment run` in a while/until retry
    run_fn = src.split("_run_rq()")[1].split("run_rq2()")[0]
    assert "while" not in run_fn and "until" not in run_fn


def test_W_authorization_scoped_not_global():
    src = WRAP.read_text()
    assert "SCIENTIFIC_EXECUTE=1" in src
    # must not export SCIENTIFIC_EXECUTE globally at top-level
    assert "export SCIENTIFIC_EXECUTE" not in src


def test_W_uses_real_cli_no_invented_syntax():
    src = WRAP.read_text()
    assert "experiment run" in src and "experiment verify" in src and "network matrix" in src
    assert "experiment integrity" in src and "experiment reduce" in src


def test_W_print_plan_no_science(tmp_path):
    r = _run("--print-plan", "rq2")
    assert r.returncode == 0 and "scheduled_cells" in r.stdout and "NO science executed" in r.stdout
    assert not (REPO / "artifacts/evaluation/experiment_integrated").exists() or \
        not list((REPO / "artifacts/evaluation/experiment_integrated").rglob("*__*.json"))


def test_W_unknown_mode_fails():
    r = _run("bogus-mode")
    assert r.returncode != 0


def test_W_usage_on_no_args():
    r = _run()
    assert "Usage:" in r.stdout and "preflight" in r.stdout


def test_W_status_and_integrity_no_efficacy():
    # status + integrity must run without generating any scientific episode
    s = _run("status", timeout=90)
    assert s.returncode == 0
    d = json.loads(s.stdout[s.stdout.index("{"):])
    assert d["rq2"]["scheduled"] == 96 and d["rq1"]["scheduled"] == 96
    # no efficacy dataset created by these operational paths
    ev = REPO / "artifacts/evaluation/experiment_integrated"
    assert not (list(ev.rglob("*__*.json")) if ev.exists() else [])


def test_W_env_example_operational_only():
    ex = (REPO / "experiment/scientific_integrated_runtime.env.example").read_text()
    assert "AUTO_START_DVD" in ex and "MIN_FREE_GB" in ex
    for bad in ("SEED=", "MODEL=qwen", "CONDITION=", "MAX_TURNS=", "TEMPERATURE="):
        assert bad not in ex
