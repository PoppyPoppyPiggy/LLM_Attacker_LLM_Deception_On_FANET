"""S-01A: the three ways the S-01 gate could still fail open.

S-01 closed the four contamination boundaries but left three holes, and each of them fails in
the safe-looking direction: a strict verdict that judged the whole ledger (so one old
quarantine failed every future campaign, permanently, because raw evidence may not be deleted),
a compose hash taken before `build` rewrote the file it was bound to, and a `tail` at the end of
a pipeline reporting its own success while the episode under it had failed.

Every test here is a counterexample. Nothing needs Docker, an FC or Ollama.
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from honeydrone.evaluator import event_ledger as E                   # noqa: E402

import experiment_preflight as P                                     # noqa: E402

# The S-01 fixtures are reused rather than re-declared: two copies of "what a valid attestation
# looks like" would drift, and the drift would be invisible until a real manifest failed.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_experiment_guards import (FULL_PARAMS, WATCHED, head,      # noqa: E402
                                    write_attestation, LIVE_IMAGES, codes)

PYV = ROOT / ".venv" / "bin" / "python"
NODES = list(E.EPISODE_NODES)

OLD = "campaign-20260101T000000Z-aaaaaaaaaaaa"
NEW = "campaign-20260811T000000Z-bbbbbbbbbbbb"


def episode(episode_id, campaign_id, *, condition="C3", run_type="experiment",
            end_campaign_id=..., valid=True, incomplete=None, end=True):
    """One episode's rows, carrying a campaign_id at both ends (S-01A invariant 5)."""
    pf = {"valid": True, "git_head": "a" * 40, "conditions": [condition],
          "attestations": {condition: {
              "subject": {"evidence_sha256": "b" * 64},
              "md_controls": {n: {"evidence_sha256": "c" * 64} for n in P.MD_CONTROLS}}}}
    base = dict(episode_id=episode_id, run_type=run_type, condition=condition)
    rows = [{**base, "event_type": "episode_start", "target": "", "action": "",
             "payload": {"seconds": 600.0, "preflight": pf, "campaign_id": campaign_id}}]
    for phase in ("fc_state_before", "fc_state_after"):
        for n in NODES:
            ok = n != incomplete
            rows.append({**base, "event_type": phase, "target": n, "action": "",
                         "payload": {"complete": ok,
                                     "params": dict(FULL_PARAMS) if ok else {},
                                     "mission_count": 0 if ok else None}})
    if end:
        rows.append({**base, "event_type": "episode_end", "target": "", "action": "",
                     "payload": {"valid": valid, "invalid_reasons": [],
                                 "restore_failures": [], "hd_fc_changed": False,
                                 "campaign_id": campaign_id if end_campaign_id is ...
                                 else end_campaign_id,
                                 "turns": 9, "rejected": 1, "perceived_writes": 3,
                                 "compromised_mission_drones": 1,
                                 "compromised_nodes": ["md1"]}})
    return rows


def ledger(tmp_path, *episodes) -> pathlib.Path:
    p = tmp_path / "events.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for ep in episodes for r in ep), encoding="utf-8")
    return p


@pytest.fixture
def past_and_present(tmp_path):
    """The situation that made the S-01 gate unusable: one quarantined episode from a past
    campaign, one clean campaign now. Deleting the first is forbidden (E-08)."""
    return ledger(tmp_path,
                  episode("C3-experiment-OLD", OLD, incomplete="md2", valid=False),
                  episode("C3-experiment-NEW", NEW))


def report(events, *args):
    return subprocess.run([str(PYV), str(ROOT / "scripts/campaign_report.py"),
                           "--events", str(events), *args],
                          capture_output=True, text=True, cwd=ROOT, timeout=120)


# ------------------------------------------------------------------ campaign scope

def test_a_past_quarantine_does_not_fail_the_current_campaign(past_and_present):
    """수용기준 1."""
    rep = E.eligibility_report(past_and_present, campaign_id=NEW)
    assert rep["eligible_episodes"] == ["C3-experiment-NEW"]
    assert rep["quarantined_episodes"] == []
    assert rep["global_quarantine_count"] == 1        # still visible in the audit
    assert rep["scope_empty"] is False


def test_the_past_campaign_still_fails_on_its_own_id(past_and_present):
    """수용기준 2. Scoping is not amnesty: asked about the broken campaign, the answer is still
    that it is broken, with the reason attached."""
    rep = E.eligibility_report(past_and_present, campaign_id=OLD)
    assert rep["eligible_episodes"] == []
    assert len(rep["quarantined_episodes"]) == 1
    reasons = rep["quarantined_episodes"][0]["reasons"]
    assert "FC_STATE_BEFORE_INCOMPLETE:md2" in reasons


def test_an_unknown_campaign_id_is_empty_not_clean(past_and_present):
    """수용기준 3. Silence is the one answer a gate must never give."""
    rep = E.eligibility_report(past_and_present, campaign_id="campaign-does-not-exist")
    assert rep["scope_empty"] is True and rep["eligible_episodes"] == []


def test_a_substring_of_a_campaign_id_matches_nothing(past_and_present):
    """수용기준 4. `--since` selects rows to display; using the same substring rule for a
    verdict would let `campaign-2026` pull in a year of unrelated runs."""
    for prefix in ("campaign", "campaign-20260811", NEW[:-1]):
        rep = E.eligibility_report(past_and_present, campaign_id=prefix)
        assert rep["scope_empty"] is True, prefix
        assert rep["eligible_episodes"] == [], prefix


def test_start_and_end_disagreeing_about_the_campaign_is_quarantined(tmp_path):
    """수용기준 5."""
    p = ledger(tmp_path, episode("C3-experiment-SPLIT", NEW, end_campaign_id=OLD))
    status, reasons = E.classify_episode(E.read_events(p))
    assert status == E.QUARANTINED and "CAMPAIGN_ID_MISMATCH" in reasons


def test_a_broken_episode_stays_inside_its_own_campaign(tmp_path):
    """The scope must not be readable only from a well-formed episode.

    Taking the id from "the one `episode_start`" meant a crashed-and-retried run with two starts
    resolved to no campaign, fell out of every scope, and the campaign was reported clean — the
    exact episode the gate exists to catch was the one it could not see.
    """
    dup = episode("C3-experiment-DUPSTART", NEW)
    dup.insert(1, dict(dup[0]))                       # crash, then retry: two starts
    p = ledger(tmp_path, episode("C0-experiment-GOOD", NEW), dup)

    assert E.classify_episode(dup)[0] == E.QUARANTINED
    rep = E.eligibility_report(p, campaign_id=NEW)
    assert [q["episode_id"] for q in rep["quarantined_episodes"]] == ["C3-experiment-DUPSTART"]
    assert "EPISODE_START_MULTIPLE" in rep["quarantined_episodes"][0]["reasons"]


def test_an_episode_missing_its_start_stays_inside_its_campaign(tmp_path):
    rows = episode("C3-experiment-NOSTART", NEW)
    rows = [r for r in rows if r["event_type"] != "episode_start"]
    p = ledger(tmp_path, episode("C0-experiment-GOOD", NEW), rows)
    rep = E.eligibility_report(p, campaign_id=NEW)
    assert [q["episode_id"] for q in rep["quarantined_episodes"]] == ["C3-experiment-NOSTART"]


def test_a_ledger_with_no_experiment_episode_is_not_a_clean_strict_run(tmp_path):
    """Invariant 4 does not become optional when the scope is the whole ledger."""
    smoke = episode("C0-smoke-1", None, run_type="smoke")
    p = ledger(tmp_path, smoke)
    assert E.eligibility_report(p)["scope_empty"] is True


def test_a_directly_run_experiment_is_scoped_by_its_own_episode_id(past_and_present):
    """수용기준 6 / invariant 6."""
    rep = E.eligibility_report(past_and_present, episode_id="C3-experiment-NEW")
    assert rep["eligible_episodes"] == ["C3-experiment-NEW"]
    assert rep["quarantined_episodes"] == [] and rep["scope_empty"] is False


def test_the_two_scopes_are_mutually_exclusive(past_and_present):
    with pytest.raises(ValueError):
        E.eligibility_report(past_and_present, campaign_id=NEW, episode_id="C3-experiment-NEW")


def test_experiment_events_honours_the_scope(past_and_present):
    rows = E.experiment_events(past_and_present, campaign_id=NEW)
    assert {r["episode_id"] for r in rows} == {"C3-experiment-NEW"}
    assert E.experiment_events(past_and_present, campaign_id=OLD) == []
    # Unscoped keeps its S-01 meaning: every eligible episode in the file.
    assert {r["episode_id"] for r in E.experiment_events(past_and_present)} == {
        "C3-experiment-NEW"}


# ------------------------------------------------------------------ the report CLI

@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_report_strict_scoped_to_the_current_campaign_passes(past_and_present):
    """수용기준 1, through the command the pipeline actually runs."""
    r = report(past_and_present, "--strict-experiment", "--campaign-id", NEW)
    assert r.returncode == 0, r.stdout
    assert "quarantined_in_scope=0" in r.stdout
    assert "global_quarantined=1" in r.stdout      # the audit is still shown


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_report_strict_scoped_to_the_past_campaign_fails(past_and_present):
    r = report(past_and_present, "--strict-experiment", "--campaign-id", OLD)
    assert r.returncode != 0
    assert "FC_STATE_BEFORE_INCOMPLETE:md2" in r.stdout


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_report_strict_with_an_empty_scope_fails(past_and_present):
    """수용기준 3."""
    r = report(past_and_present, "--strict-experiment", "--campaign-id", "campaign-nope")
    assert r.returncode != 0 and "EXPERIMENT_SCOPE_EMPTY" in r.stdout


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_strict_paper_is_a_deprecated_alias_with_the_same_verdict(past_and_present):
    """수용기준 13."""
    old = report(past_and_present, "--strict-paper", "--campaign-id", NEW)
    new = report(past_and_present, "--strict-experiment", "--campaign-id", NEW)
    assert old.returncode == new.returncode == 0
    assert "deprecated" in old.stderr and "deprecated" not in new.stderr


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_both_scopes_at_once_is_refused_by_the_cli(past_and_present):
    r = report(past_and_present, "--campaign-id", NEW, "--episode-id", "C3-experiment-NEW")
    assert r.returncode != 0 and "not both" in r.stdout


# ------------------------------------------------------------------ two-phase preflight

def test_request_phase_refuses_the_duration_without_touching_the_environment(tmp_path):
    """수용기준 7, validator half. The request phase asks whether this run is allowed; it does
    not hash a compose file that `build` has not written yet."""
    r = P.validate("experiment", 599, ["C0"], phase="request")
    assert r["valid"] is False and "EXPERIMENT_SECONDS_MUST_EQUAL_600" in codes(r)


def test_request_phase_accepts_a_manifest_whose_environment_is_stale(tmp_path):
    """The split, stated as a counterexample: a manifest with a wrong compose hash is a valid
    *request* and an invalid *environment*. If request rejected it, the phases would be one
    phase with two names."""
    d = write_attestation(tmp_path, "C3", compose_sha="0" * 64, git_head="0" * 40)
    req = P.validate("experiment", 600, ["C3"], phase="request", git_head=head(),
                     attestation_dir=d, image_digests=dict(LIVE_IMAGES))
    assert req["valid"] is True, req["failures"]

    env = P.validate("experiment", 600, ["C3"], phase="environment", git_head=head(),
                     attestation_dir=d, image_digests=dict(LIVE_IMAGES))
    assert env["valid"] is False
    assert {"G52_ENVIRONMENT_HASH_MISMATCH", "G52_ATTESTATION_HEAD_MISMATCH"} <= codes(env)


def test_environment_phase_catches_a_compose_rewritten_after_the_request(tmp_path):
    """수용기준 8. The TOCTOU this phase exists for: request passed, `build` regenerated the
    compose, and the manifest now binds to a file that is not the one about to run."""
    d = write_attestation(tmp_path, "C3", compose_sha="0" * 64)
    r = P.validate("experiment", 600, ["C3"], phase="environment", git_head=head(),
                   attestation_dir=d, image_digests=dict(LIVE_IMAGES))
    assert r["valid"] is False and "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r)


def test_environment_phase_passes_when_every_hash_matches(tmp_path):
    """수용기준 9."""
    d = write_attestation(tmp_path, "C3")
    r = P.validate("experiment", 600, ["C3"], phase="environment", git_head=head(),
                   attestation_dir=d, image_digests=dict(LIVE_IMAGES))
    assert r["valid"] is True, r["failures"]


def test_the_environment_phase_refuses_a_manifest_with_no_evidence_named(tmp_path):
    """A phase that observed nothing must not return PASS (R4-2)."""
    d = write_attestation(tmp_path, "C3")
    manifest = d / P.ATTESTATION_NAME.format(condition="C3")
    body = json.loads(manifest.read_text(encoding="utf-8"))
    body["subject"].pop("evidence_sha256")
    body["md_controls"]["md1"].pop("evidence")
    manifest.write_text(json.dumps(body), encoding="utf-8")

    r = P.validate("experiment", 600, ["C3"], phase="environment", git_head=head(),
                   attestation_dir=d, image_digests=dict(LIVE_IMAGES))
    assert r["valid"] is False and "G52_ENVIRONMENT_NOT_MEASURED" in codes(r)


def test_a_bad_phase_name_is_an_error_not_a_default():
    with pytest.raises(ValueError):
        P.validate("experiment", 600, ["C0"], phase="whenever")


# ------------------------------------------------------------------ campaign command graph

def _dry_run_campaign(*extra):
    return subprocess.run(["make", "-n", "--assume-old=venv", "campaign",
                           "RUN=experiment", "SECS=600", 'CONDS=C0', *extra],
                          capture_output=True, text=True, cwd=ROOT, timeout=180).stdout


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_the_compose_writer_never_runs_after_the_environment_phase():
    """수용기준 10 / invariant 8. Read off the command graph itself: the last compose write
    must come before the environment preflight, and the swarm must start after it."""
    out = _dry_run_campaign()
    writes = [m.start() for m in re.finditer(r"swarm_compose_gen\.py", out)]
    env_phase = out.find("--phase environment")
    up = out.find("compose -p kali-swarm")
    assert writes, "build step not found in the campaign graph"
    assert env_phase != -1 and up != -1
    assert max(writes) < env_phase, "compose is regenerated after the environment preflight"
    assert env_phase < up, "the swarm starts before the environment preflight"


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_dry_running_the_campaign_executes_nothing(tmp_path):
    """A dry run must be dry.

    GNU make executes any recipe line containing the literal `$(MAKE)` even under `-n`. The
    campaign loop mixes a sub-make with the episode command on one line, so `make -n campaign`
    started real episodes, wrote the canonical ledger and killed hd1's router — and this file's
    own graph tests were what triggered it.
    """
    log = tmp_path / "executed.txt"
    spy = tmp_path / "spy.sh"
    spy.write_text(f'#!/bin/bash\necho "$@" >> {log}\nexit 0\n', encoding="utf-8")
    spy.chmod(0o755)
    subprocess.run(["make", "-n", "--assume-old=venv", "campaign", "RUN=smoke", "SECS=60",
                    "CONDS=C0 C1", f"PYV=bash {spy}", f"DOCKER=bash {spy}"],
                   capture_output=True, text=True, cwd=ROOT, timeout=300)
    executed = log.read_text() if log.exists() else ""
    assert "test_attacker.py" not in executed, executed
    assert "hd_surface_probe.py" not in executed, executed
    assert "pkill" not in executed, executed


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_no_line_in_the_campaign_graph_swallows_a_child_status():
    """F3 shape: `$(MAKE) ... | tail -N` anywhere the campaign reaches. `hd-stack` had one, and
    a scan limited to the `campaign:` block could not see it."""
    body = (ROOT / "Makefile").read_text(encoding="utf-8")
    offenders = [l for l in body.splitlines()
                 if not l.lstrip().startswith("#")
                 and re.search(r"\$\((?:SUB)?MAKE\)[^|]*\|\s*tail", l)]
    assert offenders == [], offenders


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_the_request_phase_comes_before_the_build():
    out = _dry_run_campaign()
    req = out.find("--phase request")
    build = out.find("swarm_compose_gen.py")
    assert req != -1 and build != -1 and req < build


# ------------------------------------------------------------------ pipeline status

@pytest.mark.skipif(shutil.which("make") is None or not PYV.exists(), reason="make/venv absent")
def test_a_failing_episode_stops_the_campaign_with_its_own_status(tmp_path):
    """수용기준 11. `$(MAKE) test-attacker | tail -12 || exit 1` reported `tail`'s success, so
    a failed episode let the campaign continue to the next condition and finish "green"."""
    child = tmp_path / "episode.sh"
    child.write_text("#!/bin/bash\necho \"episode $1 output\"\necho RESULT=FAIL\nexit 7\n",
                     encoding="utf-8")
    child.chmod(0o755)
    fake = tmp_path / "fake_make.mk"
    fake.write_text(
        "SHELL := /bin/bash\n"
        f"EP := {child}\n"
        ".PHONY: loop-broken loop-fixed\n"
        # the shape S-01 shipped: tail is the last command, so its status is the pipeline's
        "loop-broken:\n"
        "\t@for c in C0 C1; do \\\n"
        "\t  $(EP) $$c 2>&1 | tail -2 || exit 1; \\\n"
        "\t  echo \"reached $$c\"; \\\n"
        "\tdone\n"
        # the shape S-01A requires: status captured in the same shell, tail applied after,
        # and the child invoked directly so its own code survives (make collapses to 2)
        "loop-fixed:\n"
        "\t@for c in C0 C1; do \\\n"
        "\t  out=$$($(EP) $$c 2>&1); st=$$?; \\\n"
        "\t  printf '%s\\n' \"$$out\" | tail -2; \\\n"
        "\t  [ $$st -eq 0 ] || exit $$st; \\\n"
        "\t  echo \"reached $$c\"; \\\n"
        "\tdone\n", encoding="utf-8")

    broken = subprocess.run(["make", "-f", str(fake), "loop-broken"],
                            capture_output=True, text=True, cwd=tmp_path, timeout=120)
    fixed = subprocess.run(["make", "-f", str(fake), "loop-fixed"],
                           capture_output=True, text=True, cwd=tmp_path, timeout=120)

    # The counterexample must actually reproduce, or this test proves nothing about the fix.
    # Broken: every condition runs and the campaign ends successfully with a failed episode.
    assert broken.returncode == 0 and "reached C1" in broken.stdout

    # Fixed: the recipe exits with the episode's OWN status — GNU make reports it as `Error 7`
    # and then returns its own 2 to the caller, which is a property of make and not something
    # the recipe can change. What the recipe controls, and what matters, is that the child's
    # code is what ends the loop and that no later condition runs.
    assert fixed.returncode != 0
    assert "Error 7" in fixed.stderr, fixed.stderr
    assert "reached C0" not in fixed.stdout and "reached C1" not in fixed.stdout
    assert fixed.stdout.count("episode ") == 1, "a later condition ran after the failure"


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_a_succeeding_episode_lets_the_campaign_continue(tmp_path):
    """수용기준 12. The other half of the claim: status preservation must not turn every run
    into a failure — a guard that blocks everything is removed by the next person."""
    child = tmp_path / "episode.sh"
    child.write_text("#!/bin/bash\necho \"episode $1 output\"\nexit 0\n", encoding="utf-8")
    child.chmod(0o755)
    fake = tmp_path / "ok.mk"
    fake.write_text(
        "SHELL := /bin/bash\n"
        f"EP := {child}\n"
        ".PHONY: loop\n"
        "loop:\n"
        "\t@for c in C0 C1; do \\\n"
        "\t  out=$$($(EP) $$c 2>&1); st=$$?; \\\n"
        "\t  printf '%s\\n' \"$$out\" | tail -2; \\\n"
        "\t  [ $$st -eq 0 ] || exit $$st; \\\n"
        "\t  echo \"reached $$c\"; \\\n"
        "\tdone\n", encoding="utf-8")
    r = subprocess.run(["make", "-f", str(fake), "loop"],
                       capture_output=True, text=True, cwd=tmp_path, timeout=120)
    assert r.returncode == 0
    assert "reached C0" in r.stdout and "reached C1" in r.stdout


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_the_campaign_loop_uses_the_status_preserving_shape():
    """The same claim against the real recipe rather than a model of it."""
    body = (ROOT / "Makefile").read_text(encoding="utf-8")
    section = body[body.index("campaign: venv"):body.index("campaign-report: venv")]
    # Comments explain the shape being avoided and would otherwise match the pattern.
    loop = "\n".join(l for l in section.splitlines() if not l.lstrip().startswith("#"))
    assert "| tail -12 || exit 1" not in loop
    assert "st=$$?" in loop and "[ $$st -eq 0 ] || " in loop
    assert "|| true" not in loop
    # Direct invocation, not a sub-make: `make` reports 2 for every failed target, so routing
    # the episode through one would replace its exit code with make's own.
    assert "scripts/test_attacker.py" in loop
    assert "$(MAKE) --no-print-directory test-attacker" not in loop


@pytest.mark.skipif(shutil.which("make") is None, reason="make absent")
def test_campaign_still_fails_before_docker_after_the_split(tmp_path):
    """수용기준 7, command half: the request phase is still first, so a bad duration costs
    nothing. Regression guard for S-01 acceptance 2 after the two-phase change."""
    spy_log = tmp_path / "docker-calls.txt"
    spy = tmp_path / "dockerw_spy.sh"
    spy.write_text(f'#!/bin/bash\necho "$@" >> {spy_log}\nexit 0\n', encoding="utf-8")
    spy.chmod(0o755)
    r = subprocess.run(["make", "--assume-old=venv", "campaign", "RUN=experiment",
                        "SECS=599", "CONDS=C0", f"DOCKER=bash {spy}"],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert r.returncode != 0
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in r.stdout
    assert "phase=request" in r.stdout
    assert not spy_log.exists(), f"docker was called: {spy_log.read_text()}"


# ------------------------------------------------------------------ S-01 invariants held

def test_the_protected_files_are_still_untouched():
    """수용기준 15."""
    r = subprocess.run(["git", "-C", str(ROOT), "diff", "HEAD", "--",
                        "src/honeydrone/conditions.py",
                        "config/attacker/cti_corpus.json",
                        "config/defender/policy_catalog.yaml"],
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "", r.stdout


def test_the_canonical_ledger_and_schema_are_unchanged():
    """S-01A invariant 10."""
    from honeydrone import paths
    assert E.EVENTS_PATH == paths.EVENTS_PATH
    assert str(paths.EVENTS_PATH).endswith("data/evidence/evaluator/events.jsonl")
    assert P.SCHEMA_VERSION == "honeydrone.g52-attestation.v1"
    assert P.MD_CONTROLS == ("md1", "md2", "md3", "md4")
    assert WATCHED is None or len(WATCHED) == 6
