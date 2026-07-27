#!/usr/bin/env python3
"""LAB-V1 increment F gate — labctl researcher CLI (structure + non-destructive command behavior)."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment import labctl          # noqa: E402

CLI = [sys.executable, str(REPO / "experiment/labctl.py")]


def _run(*args, timeout=60):
    return subprocess.run(CLI + list(args), capture_output=True, text=True, timeout=timeout)


def test_F_parser_has_all_command_groups():
    p = labctl.build_parser()
    # argparse: the subparsers action holds the group names
    groups = set()
    for act in p._actions:
        if hasattr(act, "choices") and act.choices:
            groups.update(act.choices.keys())
    for g in ("doctor", "network", "dvd", "diagnostic", "inspect", "plan", "experiment"):
        assert g in groups, g


def test_F_experiment_run_fail_closed():
    r = _run("experiment", "run")
    assert r.returncode == 2 and "FAIL-CLOSED" in r.stderr


def test_F_experiment_show_and_plan():
    d = json.loads(_run("experiment", "show", "rq2").stdout)
    assert d["primary_endpoint"]["name"] == "time_to_first_md_exposure"
    p = json.loads(_run("experiment", "plan", "rq1").stdout)
    assert p["scheduled_cells"] == 96 and "PLANNING ONLY" in p["NOTE"]


def test_F_network_list_profiles():
    r = _run("network", "list")
    d = json.loads(r.stdout)
    for p in ("N0", "N1", "N2", "N3"):                              # LAB-V1.1: all four executable
        assert d["profiles"][p]["status"] == "available"
    assert set(d["phases"]) == {"ingress", "survey_active", "station_keeping"}
    assert d["distinct_network_realizations"] == 8 and d["scenario_contexts"] == 24


def test_F_network_generate_refuses_unknown_profile():
    r = _run("network", "generate", "--profile", "N9", "--seed", "0")
    assert r.returncode == 2 and "REFUSING" in r.stderr


def test_K_network_matrix():
    d = json.loads(_run("network", "matrix").stdout)
    assert d["distinct_network_realizations"] == 8 and d["scenario_contexts"] == 24 and d["all_ready"] is True


@pytest.mark.parametrize("rq", ["rq1", "rq2", "rq3"])
def test_F_plan_is_planning_only(rq):
    r = _run("plan", rq)
    d = json.loads(r.stdout)
    assert "PLANNING ONLY" in d["NOTE"] and "not executed" in d["NOTE"].lower()


def test_F_plan_rq2_defender_contrasts():
    d = json.loads(_run("plan", "rq2").stdout)
    assert d["plan"]["primary"] == "D-LR vs D-L" and d["plan"]["secondary"] == "D-LR vs D-R"


def test_F_dvd_status_runs():
    r = _run("dvd", "status")
    d = json.loads(r.stdout)
    assert "MD1" in d and "HD1" in d and "GCS" in d
