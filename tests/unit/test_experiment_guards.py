"""S-01: the counterexamples for every experiment-contamination invariant.

Each test here is a way an unusable episode previously could have become paper data. They are
written as counterexamples on purpose — asserting that a guard passes proves it runs, not that
it refuses anything, and this repository has shipped a verifier three times that failed the one
control it should have passed.

The expensive claims (600 s, an attested gate, five complete snapshots) are all cheap to check
here, and none of them needs Docker, an FC or Ollama.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from honeydrone.evaluator import event_ledger as E                   # noqa: E402

import experiment_preflight as P                                     # noqa: E402

PYV = ROOT / ".venv" / "bin" / "python"


def sha256(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def head() -> str:
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()


# The environment the spec pins an attestation to. These are read from the real tree, so a
# manifest that claims the current environment has to agree with what is actually on disk.
LIVE_IMAGES = {ref: "sha256:" + f"{i:064x}" for i, ref in enumerate(P.compose_images())}


def write_attestation(tmp: pathlib.Path, condition="C3", *, subject_verdict=True,
                      control_verdict=True, git_head=None, repeats=40,
                      schema=P.SCHEMA_VERSION, break_evidence_hash=False,
                      compose_sha=None, config_sha=None, alias_sha=None,
                      image_digests=None, drop_field=None, drop_control=None,
                      control_repeats=None) -> pathlib.Path:
    """A manifest of the shape S-02's `parity_attest.py` will produce, one thing wrong at a
    time. Everything here comes from the spec's 「Attestation 계약 — 확정」 section."""
    ev_dir = tmp / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)

    def side(name, verdict, md_only, reps):
        p = ev_dir / f"g52-{name}.json"
        p.write_text(json.dumps({"condition": condition, "verdict": verdict,
                                 "md_only": md_only, "repeats": reps}), encoding="utf-8")
        digest = "0" * 64 if break_evidence_hash else sha256(p)
        return {"evidence": os.path.relpath(p, ROOT), "evidence_sha256": digest,
                "verdict": verdict, "repeats": reps, "md_only": md_only}

    body = {
        "schema_version": schema,
        "condition": condition,
        "git_head": git_head or head(),
        "compose_sha256": compose_sha or sha256(ROOT / P.COMPOSE_PATH),
        "config_sha256": config_sha if config_sha is not None else {
            rel: sha256(ROOT / rel) for rel in P.CONFIG_PATHS},
        "alias_source_sha256": alias_sha or sha256(ROOT / P.ALIAS_SOURCE_PATH),
        "image_digests": dict(LIVE_IMAGES if image_digests is None else image_digests),
        "subject": side("subject", subject_verdict, False, repeats),
        "md_controls": {n: side(f"control-{n}", control_verdict, True,
                                control_repeats or repeats)
                        for n in P.MD_CONTROLS if n != drop_control},
    }
    if drop_field:
        body.pop(drop_field, None)

    d = tmp / "attestations"
    d.mkdir(parents=True, exist_ok=True)
    (d / P.ATTESTATION_NAME.format(condition=condition)).write_text(
        json.dumps(body, indent=2), encoding="utf-8")
    return d


def check(d, condition="C3", live=None):
    return P.validate("experiment", 600, [condition], git_head=head(),
                      attestation_dir=d, image_digests=dict(live or LIVE_IMAGES))


def codes(result) -> set[str]:
    return {f["code"] for f in result["failures"]}


# ------------------------------------------------------------------ E-01 / E-04: duration

def test_smoke_is_never_forced_to_600_seconds():
    """수용기준 3. The guard is an experiment guard; making smoke unrunnable would only
    guarantee it gets bypassed."""
    r = P.validate("smoke", 60, ["C0"])
    assert r["valid"] is True and r["failures"] == []


def test_experiment_at_599_seconds_is_refused():
    r = P.validate("experiment", 599, ["C0"], git_head=head())
    assert r["valid"] is False
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in codes(r)


def test_experiment_seconds_must_be_a_number():
    r = P.validate("experiment", "ten minutes", ["C0"], git_head=head())
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in codes(r)


def test_c0_at_600_needs_no_attestation():
    """E-04: the sham condition has no deception surface to be indistinguishable from."""
    r = P.validate("experiment", 600, ["C0"], git_head=head())
    assert r["valid"] is True


# ------------------------------------------------------------------ E-03: the gate attestation

def test_missing_manifest_fails_closed(tmp_path):
    """The state S-01 ships in: no manifest exists until S-02 produces one, so a C1-C3
    experiment cannot start. That is the intended condition, and it must be a refusal."""
    r = check(tmp_path)
    assert r["valid"] is False and "G52_ATTESTATION_MISSING" in codes(r)


def test_current_fail_evidence_is_refused(tmp_path):
    """수용기준 4. The state the repository is actually in: G5-2 verdict=false on write and
    verify. An attestation naming it must not open the gate."""
    r = check(write_attestation(tmp_path, subject_verdict=False))
    assert r["valid"] is False and "G52_SUBJECT_FAILED" in codes(r)


def test_a_missing_md_control_is_refused(tmp_path):
    """수용기준 5·7. Four leave-one-out controls, not one: the verifier declared a real mission
    drone an impostor three times, and only the control caught it each time."""
    r = check(write_attestation(tmp_path, drop_control="md3"))
    assert r["valid"] is False and "G52_ATTESTATION_MISSING" in codes(r)


def test_failing_md_control_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, control_verdict=False))
    assert r["valid"] is False and "G52_CONTROL_FAILED" in codes(r)


def test_control_with_too_few_repeats_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, control_repeats=12))
    assert "G52_REPEATS_BELOW_40" in codes(r)


def test_attestation_from_another_head_is_refused(tmp_path):
    """수용기준 6. A PASS produced before the interceptor changed says nothing about the
    interceptor that is about to run."""
    r = check(write_attestation(tmp_path, git_head="0" * 40))
    assert r["valid"] is False and "G52_ATTESTATION_HEAD_MISMATCH" in codes(r)


def test_repeats_below_forty_is_refused(tmp_path):
    assert "G52_REPEATS_BELOW_40" in codes(check(write_attestation(tmp_path, repeats=12)))


def test_unsupported_schema_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, schema="honeydrone.g52-attestation.v0"))
    assert "G52_ATTESTATION_SCHEMA_UNSUPPORTED" in codes(r)


def test_tampered_evidence_hash_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, break_evidence_hash=True))
    assert "G52_EVIDENCE_HASH_MISMATCH" in codes(r)


# 수용기준 6, second half: HEAD matches but the environment does not. One fixture per axis —
# HEAD-only validation is explicitly not allowed, so each of these must refuse on its own.

def test_changed_compose_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, compose_sha="0" * 64))
    assert "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r)


def test_changed_configuration_is_refused(tmp_path):
    stale = {rel: "0" * 64 for rel in P.CONFIG_PATHS}
    r = check(write_attestation(tmp_path, config_sha=stale))
    assert "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r)


def test_the_cti_corpus_and_policy_catalogue_are_bound(tmp_path):
    """The two files whose contents decide what the attacker knows and what the defender may
    expose. A gate that did not bind them would survive a rewrite of either."""
    for rel in ("config/attacker/cti_corpus.json", "config/defender/policy_catalog.yaml"):
        stale = {p: sha256(ROOT / p) for p in P.CONFIG_PATHS}
        stale[rel] = "0" * 64
        r = check(write_attestation(tmp_path, config_sha=stale))
        assert "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r), rel


def test_changed_alias_source_is_refused(tmp_path):
    r = check(write_attestation(tmp_path, alias_sha="0" * 64))
    assert "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r)


def test_rebuilt_image_is_refused(tmp_path):
    live = dict(LIVE_IMAGES)
    live[sorted(live)[0]] = "sha256:" + "f" * 64
    r = check(write_attestation(tmp_path), live=live)
    assert "G52_ENVIRONMENT_HASH_MISMATCH" in codes(r)


def test_an_image_the_daemon_cannot_report_is_refused(tmp_path):
    """Fail-closed, not fail-open: an unmeasurable environment is not a matching one."""
    live = dict(LIVE_IMAGES)
    live.pop(sorted(live)[0])
    r = check(write_attestation(tmp_path), live=live)
    assert "G52_ENVIRONMENT_NOT_MEASURED" in codes(r)


def test_a_tag_only_image_reference_is_refused(tmp_path):
    tag_only = {ref: "honeydrone/whatever:latest" for ref in LIVE_IMAGES}
    r = check(write_attestation(tmp_path, image_digests=tag_only))
    assert "G52_ATTESTATION_FIELD_MISSING" in codes(r)


def test_an_omitted_image_cannot_shrink_the_bound_set(tmp_path):
    partial = dict(LIVE_IMAGES)
    partial.pop(sorted(partial)[0])
    r = check(write_attestation(tmp_path, image_digests=partial))
    assert "G52_ATTESTATION_FIELD_MISSING" in codes(r)


@pytest.mark.parametrize("field", ["git_head", "compose_sha256", "config_sha256",
                                   "alias_source_sha256", "image_digests"])
def test_every_bound_field_is_required(tmp_path, field):
    r = check(write_attestation(tmp_path, drop_field=field))
    assert r["valid"] is False
    assert "G52_ATTESTATION_FIELD_MISSING" in codes(r), field


def test_fully_valid_attestation_passes(tmp_path):
    """수용기준 7. The positive control: if this cannot pass, the gate is not a gate, it is a
    wall, and the next person removes it."""
    r = check(write_attestation(tmp_path))
    assert r["valid"] is True, r["failures"]
    assert r["attestations"]["C3"]["subject"]["repeats"] == 40
    assert set(r["attestations"]["C3"]["md_controls"]) == set(P.MD_CONTROLS)


# ------------------------------------------------------------------ E-05: snapshot completeness

def _ledger():
    pytest.importorskip("pymavlink")
    from honeydrone.evaluator import ledger
    return ledger


def test_snapshot_missing_one_watched_parameter_is_invalid():
    ledger = _ledger()
    snap = ledger.Snapshot(node="md1", mission_count=3,
                           params={k: 1.0 for k in ledger.WATCHED[:-1]})
    reasons = ledger.validate_snapshot(snap)
    assert any(r.startswith(ledger.SNAPSHOT_PARAM_MISSING) for r in reasons)


def test_snapshot_without_mission_count_is_invalid():
    ledger = _ledger()
    snap = ledger.Snapshot(node="md1", mission_count=None,
                           params={k: 1.0 for k in ledger.WATCHED})
    assert ledger.MISSION_COUNT_MISSING in ledger.validate_snapshot(snap)


def test_complete_snapshot_has_no_reasons():
    ledger = _ledger()
    snap = ledger.Snapshot(node="md1", mission_count=0,
                           params={k: 1.0 for k in ledger.WATCHED})
    assert ledger.validate_snapshot(snap) == []


def test_collect_all_keeps_incomplete_readings_out_of_the_snapshot_set():
    ledger = _ledger()
    nodes = ["md1", "md2"]

    def reader(node, ip):
        params = {k: 1.0 for k in ledger.WATCHED}
        if node == "md2":
            params.pop(ledger.WATCHED[0])
        return ledger.Snapshot(node=node, mission_count=1, params=params)

    snaps, failures = ledger.collect_all("fc_state_before", nodes,
                                         {"md1": "x", "md2": "y"}, reader=reader)
    assert set(snaps) == {"md1"}
    assert [f["node"] for f in failures] == ["md2"]
    assert failures[0]["partial"] is not None      # kept as diagnostics, not as ground truth


def test_collect_all_reports_an_unreachable_backplane_rather_than_substituting():
    ledger = _ledger()

    def reader(node, ip):
        raise ledger.EvaluatorUnavailable("no heartbeat")

    snaps, failures = ledger.collect_all("fc_state_after", ["md1"], {"md1": "x"}, reader=reader)
    assert snaps == {}
    assert failures[0]["reasons"][0].startswith(ledger.BACKPLANE_UNAVAILABLE)


# ------------------------------------------------------------------ E-11/E-12/E-13: eligibility

NODES = list(E.EPISODE_NODES)

try:                                   # WATCHED lives beside pymavlink; the ledger reader must
    from honeydrone.evaluator.ledger import WATCHED     # not depend on it, so this is optional
except ImportError:                                     # pragma: no cover
    WATCHED = None

FULL_PARAMS = {k: 1.0 for k in (WATCHED or ())}


def rows_for(condition="C3", run_type="experiment", *, seconds=600.0, end=True,
             ends=1, valid=True, invalid_reasons=(), restore_failures=(),
             hd_fc_changed=False, incomplete_before=None, incomplete_after=None,
             preflight=None, episode_id="EP-1", params=None):
    """A complete experiment episode, with one thing removed per test."""
    pf = preflight if preflight is not None else {
        "valid": True, "git_head": "a" * 40, "conditions": [condition],
        "attestations": {condition: {
            "subject": {"evidence_sha256": "b" * 64},
            "md_controls": {n: {"evidence_sha256": "c" * 64} for n in P.MD_CONTROLS}}}}
    base = dict(episode_id=episode_id, run_type=run_type, condition=condition)
    out = [{**base, "event_type": "episode_start", "target": "",
            "payload": {"seconds": seconds, "preflight": pf}}]
    for phase, bad in (("fc_state_before", incomplete_before),
                       ("fc_state_after", incomplete_after)):
        for n in NODES:
            out.append({**base, "event_type": phase, "target": n,
                        "payload": {"complete": n != bad,
                                    "params": dict(FULL_PARAMS if params is None else params),
                                    "mission_count": 0}})
    for _ in range(ends if end else 0):
        out.append({**base, "event_type": "episode_end", "target": "",
                    "payload": {"valid": valid, "invalid_reasons": list(invalid_reasons),
                                "restore_failures": list(restore_failures),
                                "hd_fc_changed": hd_fc_changed}})
    return out


def test_a_complete_experiment_episode_is_eligible():
    """수용기준 10."""
    status, reasons = E.classify_episode(rows_for())
    assert (status, reasons) == (E.ELIGIBLE, [])


def test_episode_without_end_is_quarantined():
    """수용기준 11."""
    status, reasons = E.classify_episode(rows_for(end=False))
    assert status == E.QUARANTINED and "EPISODE_END_MISSING" in reasons


def test_episode_with_two_ends_is_quarantined():
    """수용기준 12."""
    status, reasons = E.classify_episode(rows_for(ends=2))
    assert status == E.QUARANTINED and "EPISODE_END_MULTIPLE" in reasons


def test_mixed_metadata_is_quarantined():
    """수용기준 13. Not dismissed as smoke — rows that disagree about what they are cannot be
    trusted to say they are not paper data either."""
    rows = rows_for()
    rows[3]["condition"] = "C2"
    status, reasons = E.classify_episode(rows)
    assert status == E.QUARANTINED and reasons == ["EPISODE_METADATA_CONFLICT"]


def test_wrong_duration_is_quarantined_even_after_the_fact():
    status, reasons = E.classify_episode(rows_for(seconds=180.0))
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in reasons


def test_incomplete_before_snapshot_quarantines_the_episode():
    """수용기준 8, ledger side."""
    status, reasons = E.classify_episode(rows_for(incomplete_before="md3"))
    assert status == E.QUARANTINED
    assert "FC_STATE_BEFORE_INCOMPLETE:md3" in reasons


def test_incomplete_after_snapshot_quarantines_the_episode():
    """수용기준 9."""
    status, reasons = E.classify_episode(rows_for(incomplete_after="md2"))
    assert "FC_STATE_AFTER_INCOMPLETE:md2" in reasons


@pytest.mark.skipif(WATCHED is None, reason="pymavlink absent, WATCHED unavailable")
def test_a_snapshot_that_only_claims_to_be_complete_is_not():
    """E-05 at the reader. `complete` is written by the run being judged; believing it would
    put the ledger in the position E-16 forbids for the attacker — grading itself. A row with
    no parameters at all must not become paper-grade ground truth."""
    status, reasons = E.classify_episode(rows_for(params={}))
    assert status == E.QUARANTINED
    assert any(r.startswith("FC_STATE_BEFORE_INCOMPLETE") for r in reasons)


@pytest.mark.skipif(WATCHED is None, reason="pymavlink absent, WATCHED unavailable")
def test_a_snapshot_missing_one_watched_key_is_quarantined():
    short = {k: 1.0 for k in list(WATCHED)[:-1]}
    status, reasons = E.classify_episode(rows_for(params=short))
    assert status == E.QUARANTINED


def test_a_snapshot_without_mission_count_is_quarantined():
    rows = rows_for()
    rows[1]["payload"]["mission_count"] = None
    status, reasons = E.classify_episode(rows)
    assert f"FC_STATE_BEFORE_INCOMPLETE:{NODES[0]}" in reasons


def test_restore_failure_quarantines_the_episode():
    status, reasons = E.classify_episode(rows_for(restore_failures=["md1.FENCE_RADIUS"]))
    assert "RESTORE_FAILURES_PRESENT" in reasons


def test_honeydrone_fc_movement_quarantines_c1_to_c3():
    status, reasons = E.classify_episode(rows_for(hd_fc_changed=True))
    assert "HD_FC_CHANGED" in reasons


def test_unmeasured_honeydrone_state_is_not_reported_as_movement():
    status, reasons = E.classify_episode(rows_for(hd_fc_changed=None))
    assert "HD_FC_STATE_UNKNOWN" in reasons and "HD_FC_CHANGED" not in reasons


def test_missing_preflight_record_quarantines_the_episode():
    status, reasons = E.classify_episode(rows_for(preflight={}))
    assert "PREFLIGHT_INVALID" in reasons or "PREFLIGHT_MISSING" in reasons


def test_preflight_that_did_not_cover_this_condition_is_quarantined():
    pf = {"valid": True, "git_head": "a" * 40, "conditions": ["C0"], "attestations": {}}
    status, reasons = E.classify_episode(rows_for(preflight=pf))
    assert "PREFLIGHT_CONDITION_NOT_COVERED" in reasons


def test_smoke_is_never_paper_data_however_complete_it_is():
    """E-14."""
    status, reasons = E.classify_episode(rows_for(run_type="smoke"))
    assert status == E.NON_PAPER


def test_experiment_events_returns_only_eligible_rows(tmp_path):
    """수용기준 9·10 through the reader that paper numbers come from."""
    p = tmp_path / "events.jsonl"
    good = rows_for(episode_id="EP-good")
    bad = rows_for(episode_id="EP-bad", incomplete_after="md2")
    smoke = rows_for(episode_id="EP-smoke", run_type="smoke")
    p.write_text("".join(json.dumps(r) + "\n" for r in good + bad + smoke), encoding="utf-8")

    eligible = E.experiment_events(p)
    assert {r["episode_id"] for r in eligible} == {"EP-good"}
    assert len(eligible) == len(good)
    assert len(E.raw_experiment_events(p)) == len(good) + len(bad)

    rep = E.eligibility_report(p)
    assert rep["eligible_episodes"] == ["EP-good"]
    assert [q["episode_id"] for q in rep["quarantined_episodes"]] == ["EP-bad"]
    assert rep["raw_experiment_rows"] > rep["eligible_rows"]


def test_the_canonical_ledger_is_one_constant():
    """E-09. Two spellings of one ledger is how 3,214 rows and 706 rows both claimed to be
    the timeline."""
    from honeydrone import paths
    assert E.EVENTS_PATH == paths.EVENTS_PATH
    assert str(paths.EVENTS_PATH).endswith("data/evidence/evaluator/events.jsonl")
    assert paths.EVENTS_PATH not in paths.LEGACY_EVENTS_PATHS


# ------------------------------------------------------------------ the entry points

@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_preflight_cli_refuses_failing_evidence(tmp_path):
    """수용기준 4, as the command the spec names."""
    d = write_attestation(tmp_path, "C3", subject_verdict=False)
    digests = tmp_path / "digests.json"
    digests.write_text(json.dumps(LIVE_IMAGES), encoding="utf-8")
    r = subprocess.run([str(PYV), str(ROOT / "scripts/experiment_preflight.py"),
                        "--phase", "both",
                        "--run-type", "experiment", "--seconds", "600",
                        "--conditions", "C3", "--attestation-dir", str(d),
                        "--image-digests-json", str(digests)],
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert r.returncode != 0
    assert "G52_SUBJECT_FAILED" in r.stdout and "PREFLIGHT=FAIL" in r.stdout


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_preflight_cli_passes_a_valid_fixture(tmp_path):
    """수용기준 7, as the command the spec names."""
    d = write_attestation(tmp_path, "C3")
    digests = tmp_path / "digests.json"
    digests.write_text(json.dumps(LIVE_IMAGES), encoding="utf-8")
    r = subprocess.run([str(PYV), str(ROOT / "scripts/experiment_preflight.py"),
                        "--phase", "both",
                        "--run-type", "experiment", "--seconds", "600",
                        "--conditions", "C3", "--attestation-dir", str(d),
                        "--image-digests-json", str(digests)],
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout
    assert "PREFLIGHT=PASS" in r.stdout


@pytest.mark.skipif(shutil.which("make") is None or not PYV.exists(), reason="make/venv absent")
def test_make_test_attacker_at_599_writes_no_episode(tmp_path):
    """수용기준 1. Non-zero, the right code, and — the part that matters — no ledger rows."""
    from honeydrone import paths
    before = paths.EVENTS_PATH.read_text(encoding="utf-8") if paths.EVENTS_PATH.exists() else ""
    r = subprocess.run(["make", "--assume-old=venv", "test-attacker",
                        "RUN=experiment", "SECS=599", "COND=C0"],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    after = paths.EVENTS_PATH.read_text(encoding="utf-8") if paths.EVENTS_PATH.exists() else ""
    assert r.returncode != 0
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in r.stdout
    assert after == before, "a refused run must not append to the ledger"


@pytest.mark.skipif(shutil.which("make") is None or not PYV.exists(), reason="make/venv absent")
def test_make_campaign_fails_before_touching_docker(tmp_path):
    """수용기준 2. The spy counts every call through the repo's docker wrapper; the preflight
    runs first as a recipe line, so the count has to be zero."""
    spy_log = tmp_path / "docker-calls.txt"
    spy = tmp_path / "dockerw_spy.sh"
    spy.write_text(f'#!/bin/bash\necho "$@" >> {spy_log}\nexit 0\n', encoding="utf-8")
    spy.chmod(0o755)
    r = subprocess.run(["make", "--assume-old=venv", "campaign",
                        "RUN=experiment", "SECS=180", "CONDS=C0 C1",
                        f"DOCKER=bash {spy}"],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert r.returncode != 0
    assert "EXPERIMENT_SECONDS_MUST_EQUAL_600" in r.stdout
    assert not spy_log.exists(), f"docker was called: {spy_log.read_text()}"


# ------------------------------------------------------------------ E-15: internal validity

def test_c2_c3_separation_and_attack_surface_are_untouched():
    """수용기준 20. S-01 is a data-eligibility change; if it moved any of these, the RAG
    comparison it is protecting would no longer be about RAG."""
    r = subprocess.run(["git", "-C", str(ROOT), "diff", "--",
                        "src/honeydrone/conditions.py",
                        "config/attacker/cti_corpus.json",
                        "config/defender/policy_catalog.yaml"],
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "", r.stdout
