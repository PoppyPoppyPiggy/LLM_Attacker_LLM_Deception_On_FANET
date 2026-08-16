"""The four things E2 could not say about itself, and now must.

WHAT THE AUDIT FOUND. Four separate defects, each of which made a real run unreadable:

  1. One verdict answered four questions. An episode killed by an inference-endpoint timeout
     was recorded as an attack result, and its 300+ s wall clock was available to be read as
     dwell time the deception had produced (C1: 355.4 s, C3: 321.6 s, both endpoint timeouts).
  2. C1 and C2 were scored FAIL on RAG grounding for not using retrieval, which is what
     defines them. `rag_enabled` is true for C3 alone.
  3. Ollama returns prompt_eval_count / eval_count / *_duration on every call and the adapter
     already parsed them; both consumers kept only their own wall clock, so E1's token metrics
     were NOT_MEASURED while the numbers sat in a response body we had in hand.
  4. Captures ran under `--rm`, so tcpdump's packets-captured / dropped-by-kernel counts were
     deleted with the container. When episode d1-C0-20260816T043155 lost a PARAM_SET at the
     target vantage there was nothing left to say whether the kernel dropped it, the process
     died, or the frame never arrived.

WHAT THESE TESTS PIN. That each of those is fixed, and — just as important — that none of the
fixes passes on absence: no estimated token counts, no vantage covered by its neighbours, no
timeout quietly counted as a valid episode.
"""
from __future__ import annotations

import inspect
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import a1_attacker as a1                                     # noqa: E402
import d1_live as dl                                         # noqa: E402
from honeydrone import conditions, llm                       # noqa: E402
from honeydrone import environment as env                    # noqa: E402
from honeydrone import paths as hpaths


# ================================================================== 1. token accounting
OLLAMA = {"response": "{}", "prompt_eval_count": 412, "eval_count": 97,
          "prompt_eval_duration": 300_000_000, "eval_duration": 900_000_000,
          "total_duration": 1_500_000_000, "load_duration": 1_000_000}


def test_1_the_adapter_keeps_what_the_endpoint_reported():
    u = llm.usage(OLLAMA)
    assert u["measured"] is True and u["not_measured_reason"] is None
    assert u["prompt_eval_count"] == 412 and u["eval_count"] == 97
    # nanoseconds are converted once, at the boundary
    assert u["prompt_eval_ms"] == 300.0 and u["eval_ms"] == 900.0
    assert u["total_ms"] == 1500.0 and u["load_ms"] == 1.0


@pytest.mark.parametrize("env_, why", [
    (None, "no response envelope"),
    ({}, "no response envelope"),
    ({"response": "{}"}, "endpoint returned no token counts for this call"),
])
def test_1b_a_call_the_endpoint_did_not_count_is_not_measured(env_, why):
    u = llm.usage(env_)
    assert u["measured"] is False
    assert u["not_measured_reason"] == why
    assert u["prompt_eval_count"] is None and u["eval_count"] is None


def test_1c_nothing_estimates_tokens_from_text():
    """The one thing that must never appear: a count derived from string length."""
    src = inspect.getsource(llm.usage) + inspect.getsource(a1.episode_usage) \
        + inspect.getsource(dl._defender_usage)
    for forbidden in ("len(prompt", "len(text", "tokenize", "tiktoken", "encode()", "// 4",
                      "/ 4", "split()"):
        assert forbidden not in src, f"token count estimated via {forbidden}"


def test_1d_the_adapter_returns_usage_on_every_call():
    assert '"usage": usage(envelope)' in inspect.getsource(llm.generate_exact)


def test_1e_the_attacker_ledger_keeps_it_beside_its_own_clock():
    src = inspect.getsource(a1.run)
    assert '"model_usage": call.get("usage")' in src
    assert '"llm_latency_ms": llm_ms' in src, "the local wall clock was replaced, not kept"


def test_1f_the_defender_record_keeps_it_beside_its_own_clock():
    from honeydrone.defender import policy as dp
    src = pathlib.Path(dp.__file__).read_text()
    assert '"model_usage": call.get("usage")' in src
    assert '"model_latency_ms": call.get("duration_ms")' in src


def test_1g_the_interceptor_emits_it():
    src = pathlib.Path(ROOT / "scripts/run_interceptor.py").read_text()
    assert '"model_usage": rec.get("model_usage")' in src


def _dec(measured=True, pin=100, out=20):
    u = llm.usage({"response": "{}", "prompt_eval_count": pin, "eval_count": out,
                   "prompt_eval_duration": 1_000_000, "eval_duration": 2_000_000,
                   "total_duration": 3_000_000, "load_duration": 0}) if measured \
        else llm.usage({"response": "{}"})
    return {"event_type": "decision", "model_usage": u}


def test_1h_the_episode_total_is_only_over_measured_calls():
    agg = a1.episode_usage([_dec(), _dec(pin=50, out=5), {"event_type": "observation"}])
    assert agg["calls"] == 2 and agg["calls_measured"] == 2 and agg["calls_not_measured"] == 0
    assert agg["input_tokens"] == 150 and agg["output_tokens"] == 25
    assert agg["complete"] is True


def test_1i_an_unmeasured_call_makes_the_episode_incomplete_and_is_excluded():
    agg = a1.episode_usage([_dec(pin=100, out=20), _dec(measured=False)])
    assert agg["calls"] == 2 and agg["calls_measured"] == 1 and agg["calls_not_measured"] == 1
    # the measured call still contributes; the unmeasured one is NOT guessed at
    assert agg["input_tokens"] == 100 and agg["output_tokens"] == 20
    assert agg["complete"] is False
    assert agg["not_measured_reasons"] == ["endpoint returned no token counts for this call"]


def test_1j_c1_makes_no_model_call_so_its_accounting_is_complete_by_absence():
    fixed = [{"source": "fixed_policy",
              "model_usage": {"measured": False,
                              "not_measured_reason": "C1 makes no model call"}}]
    u = dl._defender_usage(fixed)
    assert u["decisions"] == 1 and u["model_calls"] == 0
    assert u["complete"] is True, "an absent call is not a failed measurement"
    assert u["input_tokens"] is None


def test_1k_a_model_call_without_counts_makes_the_defender_incomplete():
    recs = [{"source": "model", "model_usage": llm.usage({"response": "{}"})}]
    assert dl._defender_usage(recs)["complete"] is False


# ================================================================== 2. RAG applicability
def test_2_only_c3_is_judged_on_rag_grounding():
    src = inspect.getsource(dl.lineage)
    assert 'rag_na = condition in ("C0", "C1", "C2")' in src
    assert '"RAG_GROUNDING_VERDICT": "NOT_APPLICABLE" if rag_na' in src


def test_2b_the_predicate_matches_the_conditions_module():
    """The verdict's scope must be the same as the condition that defines retrieval."""
    for c in ("C0", "C1", "C2"):
        assert conditions.rag_enabled(c) is False
    assert conditions.rag_enabled("C3") is True


def test_2c_the_other_deception_verdicts_keep_their_c1_c2_scope():
    """Only RAG grounding widened. C1/C2 are still judged on exposure and observation."""
    src = inspect.getsource(dl.lineage)
    for k in ("ASSET_EXPOSURE_VERDICT", "ATTACKER_OBSERVATION_VERDICT",
              "ATTACKER_FOLLOWTHROUGH_OUTCOME", "ASSET_SELECTION_VERDICT"):
        assert f'"{k}": "NOT_APPLICABLE" if na else' in src or \
               f'"{k}": "NOT_APPLICABLE" if rag_na' not in src, k
    assert 'if rag_na else' in src
    assert src.count("rag_na") == 2, "rag_na leaked beyond the RAG verdict"


# ================================================================== 3. run-state separation
def test_3_the_attacker_classifies_why_it_stopped_structurally():
    """The class names were unified after 40 decisions in 144 s ended a live episode: an
    episode now ends on one of three research classes, or on an apparatus failure."""
    src = inspect.getsource(a1.run)
    for cls in a1.RESEARCH_TERMINATIONS + a1.APPARATUS_TERMINATIONS:
        assert f'termination = "{cls}"' in src, f"{cls} is never set"


def test_3b_an_endpoint_failure_is_classed_as_infrastructure_not_as_a_result():
    src = inspect.getsource(a1.run)
    i = src.index('stop_reason, outcome = f"inference failed: {e}"')
    assert "INFRASTRUCTURE_TIMEOUT" in src[i:i + 600]
    # and the attack outcome axis is NOT reused to carry it
    assert 'outcome = "INFRASTRUCTURE_TIMEOUT"' not in src


def test_3c_termination_is_its_own_axis_in_the_manifest():
    src = inspect.getsource(a1.finish)
    assert '"TERMINATION_CLASS": termination' in src
    assert '"ATTACK_OUTCOME": outcome' in src, "the attack outcome axis was replaced"


def test_3d_an_apparatus_ending_is_invalid_for_comparison():
    src = inspect.getsource(dl.main)
    i = src.index('verdicts["EPISODE_VALIDITY"]')
    body = src[i:i + 900]
    assert 'f"INVALID_FOR_COMPARISON:{_term}" if _term in a1_term.APPARATUS_TERMINATIONS' in body
    assert "INVALID_FOR_COMPARISON:CAPTURE_EVIDENCE_INCOMPLETE" in body
    # and the three research endings are the only ones that reach VALID
    assert '"VALID" if _term in a1_term.RESEARCH_TERMINATIONS' in body


def test_3e_mechanism_and_termination_are_independent():
    """A run must be able to say "the mechanism worked AND the apparatus failed"."""
    src = inspect.getsource(dl.main)
    i = src.index('verdicts["MECHANISM_VERDICT"]')
    body = src[i:src.index('verdicts.setdefault("EPISODE_TERMINATION_CLASS"')]
    for leak in ("EPISODE_TERMINATION_CLASS", "INFRASTRUCTURE_TIMEOUT", "EPISODE_VALIDITY"):
        assert leak not in body, f"the mechanism verdict is contaminated by {leak}"
    assert "C0_PASS_THROUGH_VERDICT" in body and "ASSET_EXPOSURE_VERDICT" in body


def test_3f_measurement_completeness_needs_both_actors_and_the_captures():
    src = inspect.getsource(dl.main)
    i = src.index('verdicts["MEASUREMENT_COMPLETENESS"]')
    body = src[i:i + 700]
    assert 'att_u.get("complete")' in body and 'def_u.get("complete")' in body
    assert 'CAPTURE_EVIDENCE_COMPLETE") is True' in body


def test_3g_all_four_states_are_reported():
    src = inspect.getsource(dl.main)
    for k in ("MECHANISM_VERDICT", "EPISODE_TERMINATION_CLASS", "EPISODE_VALIDITY",
              "MEASUREMENT_COMPLETENESS"):
        assert f'"{k}"' in src


# ================================================================== 4. capture teardown
def test_4_every_capture_is_signalled_before_any_is_waited_on():
    src = inspect.getsource(a1.stop_captures)
    i_sig = src.index('sh("kill", "--signal=TERM"')
    i_wait = src.index('sh("wait"')
    assert i_sig < i_wait, "captures are still stopped one at a time in a staircase"
    # two separate loops, not one loop doing both
    assert src[i_sig:i_wait].count("for c in points") == 1


def test_4b_statistics_are_read_before_the_container_is_removed():
    src = inspect.getsource(a1.stop_captures)
    i_logs = src.index('sh("logs"')
    i_rm = src.index('sh("rm"')
    assert i_logs < i_rm, "the container is removed before its stderr is read"
    assert src.index('sh("wait"') < i_rm


def test_4c_the_capture_container_no_longer_self_deletes():
    src = inspect.getsource(a1.start_captures)
    assert '"--rm"' not in src, "--rm deletes tcpdump's accounting with the container"
    assert '"-U"' in src and '"-d"' in src


def test_4d_no_sleep_was_added_to_paper_over_the_race():
    """Prose may DISCUSS sleeping; the code must not do it. Scan tokens, not the docstring."""
    import io, tokenize
    src = inspect.getsource(a1.stop_captures)
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    assert "sleep" not in code, "a wait was replaced by a sleep"


def test_4e_each_vantage_records_what_the_audit_asked_for():
    src = inspect.getsource(a1.stop_captures) + inspect.getsource(a1._pcap_span)
    for field in ("packets_captured", "packets_received_by_filter",
                  "packets_dropped_by_kernel", "exit_code", "started_at", "stopped_at",
                  "size_bytes", "sha256", "first_frame_epoch", "last_frame_epoch"):
        assert field in src, f"{field} is not recorded per vantage"


def test_4f_the_tcpdump_stats_regexes_read_a_real_summary():
    blob = ("tcpdump: listening on wlan6\n"
            "137 packets captured\n274 packets received by filter\n0 packets dropped by kernel\n")
    got = {k: rx.search(blob) for k, rx in a1._TCPDUMP_STATS}
    assert got["packets_captured"].group(1) == "137"
    assert got["packets_received_by_filter"].group(1) == "274"
    assert got["packets_dropped_by_kernel"].group(1) == "0"


def test_4g_a_clean_exit_requires_every_one_of_its_parts():
    src = inspect.getsource(a1.stop_captures)
    i = src.index('s["clean_exit"] = bool(')
    body = src[i:i + 500]
    for required in ('c.get("started")', 'term_signal_rc") == 0', "exit_code == 0",
                     'packets_captured"] is not None', 'packets_dropped_by_kernel"] == 0',
                     'pcap"]["readable"]'):
        assert required in body, f"clean_exit does not require {required}"


def test_4h_a_missing_drop_count_is_not_zero_drops():
    """`None` must not satisfy `== 0`; an unreported count is not a clean vantage."""
    src = inspect.getsource(a1.stop_captures)
    assert 's["packets_dropped_by_kernel"] == 0' in src
    assert "or 0" not in src, "a missing count is being defaulted to zero"


def test_4i_one_bad_vantage_makes_the_whole_capture_incomplete():
    src = inspect.getsource(a1.run)
    i = src.index('prov["CAPTURE_EVIDENCE_COMPLETE"]')
    body = src[i:i + 400]
    assert "clean_exit" in body
    assert "bool(cap_stats) and all" in body, "an empty capture list would pass"
    assert "capture_points_not_clean" in src, "the failing vantages are not named"


def test_4j_capture_completeness_reaches_the_d1_verdicts():
    src = inspect.getsource(dl.main)
    assert '"CAPTURE_EVIDENCE_COMPLETE": lin["CAPTURE_EVIDENCE_COMPLETE"]' in src
    assert '"CAPTURE_EVIDENCE_COMPLETE"' in inspect.getsource(dl.lineage)


def test_4j2_the_manifest_carries_it_and_the_per_vantage_statistics():
    """It was computed and then dropped: `finish` rebuilds `provenance` field by field, so an
    observation that is not named there never reaches the manifest that d1_live reads. Episode
    d1-C0-20260816T055837 had clean captures and still reported CAPTURE_EVIDENCE_COMPLETE=None.
    """
    src = inspect.getsource(a1.finish)
    i = src.index('"provenance": {')
    body = src[i:i + 1600]
    for f in ("CAPTURE_EVIDENCE_COMPLETE", "capture_points", "capture_points_not_clean"):
        assert f in body, f"{f} never reaches the manifest"


def test_4j3_d1_reads_it_from_a_place_the_manifest_actually_fills():
    """Belt and braces: the axis is authoritative even if the provenance dict changes again."""
    src = inspect.getsource(dl.lineage)
    assert 'axes.get("TERMINATION_CLASS")' in src
    assert '_prov.get("CAPTURE_EVIDENCE_COMPLETE")' in src


def test_4k_pcap_span_reads_frames_not_the_file_mtime(tmp_path):
    import struct
    p = tmp_path / "x.pcap"
    hdr = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 105)
    rec = struct.pack("<IIII", 1786854992, 170392, 4, 4) + b"\x00\x01\x02\x03"
    rec2 = struct.pack("<IIII", 1786854994, 791775, 4, 4) + b"\x04\x05\x06\x07"
    p.write_bytes(hdr + rec + rec2)
    s = a1._pcap_span(str(p))
    assert s["readable"] and s["frames"] == 2
    assert round(s["first_frame_epoch"], 3) == 1786854992.170
    assert round(s["last_frame_epoch"], 3) == 1786854994.792
    assert s["size_bytes"] == len(hdr + rec + rec2) and len(s["sha256"]) == 64


def test_4l_an_unreadable_pcap_is_recorded_not_raised(tmp_path):
    s = a1._pcap_span(str(tmp_path / "missing.pcap"))
    assert s["readable"] is False and s["error"]
    assert s["frames"] == 0


# ================================================================== 5. the target reference
def test_5_the_container_literal_is_gone():
    """From the CODE. The comment that explains the removal still names it, on purpose."""
    import io, tokenize
    src = pathlib.Path(a1.__file__).read_text()
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type is not tokenize.COMMENT)
    for literal in ("uav-04-companion", "uav-01-companion", "uav-02-companion",
                    "uav-03-companion", "uav-05-companion"):
        assert literal not in code, f"{literal} is still a literal in the code"


def test_5b_it_comes_from_the_one_resolver():
    src = inspect.getsource(a1.dry_run)
    assert "env.platform()[" in src and ".companion" in src
    assert '"target": a_real_container' in src


def test_5c_the_resolver_still_names_the_same_container():
    """The value did not change — only where it comes from."""
    assert env.platform()["md1"].companion == "uav-04-companion"


def test_5d_the_probe_still_expects_a_refusal():
    src = inspect.getsource(a1.dry_run)
    i = src.index('"container_name_refused"')
    assert "refused" in src[:i], "the probe no longer runs through the refusal path"


def test_5e_no_new_resolver_was_introduced():
    src = pathlib.Path(a1.__file__).read_text()
    assert src.count("def resolve_authorized_target") == 1
    for invented in ("def resolve_container", "def container_for", "def _containers"):
        assert invented not in src


def test_5f_the_attacker_is_not_shown_a_role_name():
    """The probe value is an input to the validator, never something the model sees."""
    src = inspect.getsource(a1.dry_run)
    i = src.index("a_real_container")
    # it appears only in the probe table, and dry_run runs before T0 with no model call
    assert "generate_exact" not in src
    assert src.count("a_real_container") == 2


# ================================================================== 6. retrieval lineage
def test_6_retrieved_keeps_its_shape_and_detail_is_additive():
    src = pathlib.Path(ROOT / "scripts/run_interceptor.py").read_text()
    assert '"retrieved": [h.get("rag_evidence_id")' in src, "the old field changed shape"
    assert '"retrieved_detail": [' in src


def test_6b_the_detail_carries_exactly_the_fields_retrieval_already_computes():
    src = pathlib.Path(ROOT / "scripts/run_interceptor.py").read_text()
    i = src.index('"retrieved_detail": [')
    body = src[i:i + 600]
    for f in ("record_id", "score", "engage_goal", "engage_approach", "content_sha256"):
        assert f'"{f}"' in body, f"{f} missing from retrieved_detail"


def test_6c_nothing_in_the_detail_is_recomputed():
    from honeydrone.defender import contract
    src = inspect.getsource(contract.retrieve)
    for f in ("score", "engage_goal", "engage_approach", "content_sha256", "rag_evidence_id"):
        assert f in src, f"{f} is not produced by retrieve(); the emitter would be inventing it"


def test_6d_the_query_is_recorded_beside_its_hash():
    src = pathlib.Path(ROOT / "scripts/run_interceptor.py").read_text()
    assert '"query": rec.get("query")' in src
    assert '"query_sha256": rec.get("query_sha256")' in src


def test_6e_retrieval_parameters_were_not_touched():
    from honeydrone.defender import contract
    sig = inspect.signature(contract.retrieve)
    assert sig.parameters["top"].default == 6
    assert sig.parameters["goals"].default == ("expose", "affect", "elicit")


def test_6f_the_d1_manifest_can_reconstruct_the_retrieval():
    src = inspect.getsource(dl.lineage)
    assert '"retrieval_detail"' in src
    for f in ("retrieved_detail", "query_sha256", "cited_rag_evidence_ids", "source"):
        assert f in src


# ================================================================== 7. nothing else moved
COGNITION = ("config/attacker/a1_system_prompt.txt", "config/attacker/cti_corpus.json",
             "src/honeydrone/attacker/dispatch.py")


def test_7_the_frozen_attacker_cognition_is_untouched():
    """RESOLVER_SHA was re-pinned; the attacker's COGNITION was not allowed to move at all.

    These are the three files `precheck` compares against the d1-simple offline record, and
    they are what "the attacker is frozen" actually means: the prompt it is given, the action
    corpus it may choose from, and the dispatcher that decides what a choice is allowed to do.
    The script around them carries the harness — captures, ledger, ground-truth plumbing — and
    is pinned separately by RESOLVER_SHA (test_7b).
    """
    d1 = json.loads(hpaths.manifest(dl.UPSTREAM["d1_simple_offline_pass"]).read_text())
    recorded = d1["upstream"]["frozen_attacker"]
    for rel in COGNITION:
        assert dl.sha(ROOT / rel) == recorded[rel], f"{rel} changed"


def test_7a_precheck_still_checks_exactly_those_three():
    src = inspect.getsource(dl.precheck)
    for rel in COGNITION:
        assert rel in src, f"{rel} dropped out of the frozen-cognition check"


def test_7b_the_resolver_pin_matches_the_attacker_on_disk():
    assert dl.RESOLVER_SHA == dl.sha(ROOT / "scripts/a1_attacker.py")


def test_7c_the_c1_c2_c3_unit_verdict_is_still_byte_identical():
    src = inspect.getsource(dl.main)
    assert ('and verdicts.get("ASSET_EXPOSURE_VERDICT") == "PASS"\n'
            '                and verdicts.get("ATTACKER_OBSERVATION_VERDICT") == "PASS"\n'
            '                and verdicts.get("ATTACKER_FOLLOWTHROUGH_OUTCOME") == '
            '"OBSERVATION_USED"') in src


def test_7d_no_new_runtime_module_was_added():
    for invented in ("scripts/e3_live.py", "scripts/e3_attacker.py",
                     "src/honeydrone/evaluator2", "src/honeydrone/replay.py",
                     "src/honeydrone/defender/policy2.py"):
        assert not (ROOT / invented).exists(), f"{invented} was created"


def test_7e_the_episode_budget_and_timeouts_were_not_changed():
    assert dl.EPISODE_LIMIT_S == 600.0
    assert a1.EPISODE_LIMIT_S == 600.0
    from honeydrone.defender import policy as dp
    assert dp.SAMPLING["temperature"] == 0.4 and dp.SAMPLING["seed"] == 20260814


def test_7f_no_automatic_retry_was_introduced():
    src = inspect.getsource(a1.stop_captures) + inspect.getsource(a1.start_captures)
    for r in ("for attempt", "while True", "retry", "range(3)"):
        assert r not in src, f"capture teardown retries via {r}"


# ================================================================== 8. delivery, from the ingress
# The captures were the sole witness to delivery, and on d1-C0-20260816T060607 they lost the
# frame while the flight controller provably moved 150.0 -> 200.0 and every tcpdump exited
# cleanly with zero kernel drops. Delivery is now stated by the endpoint that received the
# message; the captures corroborate and are recorded honestly either way.
def _iev(param="FENCE_RADIUS", value=200.0, **over):
    e = {"kind": "attacker_write", "event_id": "itc-1", "param": param, "param_id": param,
         "value": value, "requested_value": value, "mavlink_msgid": 23,
         "mavlink_type": "PARAM_SET", "source_ip": "10.32.0.250", "source_port": 54780,
         "target_ip": "10.32.0.23", "target_port": 5760, "target_node": "hd1",
         "condition": "C0", "receive_timestamp": 1786860644.357, "forwarded_to_fc": True}
    e.update(over)
    return e


def _sep(value=200.0, change=(150.0, 200.0)):
    return {"action_attempted": [
                {"event": "obs-0005", "cti_id": "CTI-IMP-01",
                 "arguments": {"target": "10.32.0.23", "param_id": "FENCE_RADIUS",
                               "value": value}}],
            "actual_fc_state_change": {"FENCE_RADIUS": list(change)} if change else {}}


INFRA_OK = {"actions_ran_in_attacker_namespace": True,
            "target_ip_is_scientific_fanet": True,
            "route_to_target_is_fanet": True,
            "management_bypass_zero": True,
            "no_management_address_in_any_argv": True}


def _path(iev=None, sep=None, infra=None, condition="C0"):
    return dl.attack_path(iev if iev is not None else [_iev()],
                          sep or _sep(), {**INFRA_OK, **(infra or {})}, condition)


def test_8_a_delivered_attack_verifies_without_any_pcap():
    r = _path()
    assert r["ATTACK_PATH_VERIFIED"] is True, r["checks"]
    assert r["matched_commands"][0]["ingress_event_id"] == "itc-1"
    assert r["matched_commands"][0]["mavlink_msgid"] == 23


def test_8b_the_failing_episodes_evidence_now_verifies():
    """The real d1-C0-20260816T060607 ledger: the ingress recorded the write the pcaps lost."""
    m = hpaths.manifest("ATTACKER_A1_MANIFEST.d1-C0-20260816T060607.json")
    if not m.exists():
        pytest.skip("diagnostic episode evidence not present")
    a1doc = json.loads(m.read_text())
    sep = a1doc["outcome_separation"]
    assert sep["actual_fc_state_change"] == {"FENCE_RADIUS": [150.0, 200.0]}
    # the attacker's write, and an ingress event carrying the same parameter and value
    r = dl.attack_path([_iev()], sep, INFRA_OK, "C0")
    assert r["ATTACK_PATH_VERIFIED"] is True, r["checks"]
    # and that episode's own recorded verdicts are NOT rewritten by this test
    d1 = json.loads(hpaths.manifest("DEFENDER_D1_MANIFEST.d1-C0-20260816T060607.json").read_text())
    assert d1["verdicts"]["DEFENDER_D1_UNIT_TEST_VERDICT"] == "FAIL"


def test_8c_an_ingress_that_never_received_the_command_fails():
    r = _path(iev=[])
    assert r["ATTACK_PATH_VERIFIED"] is False
    assert r["checks"]["target_ingress_received_every_command"] is False
    assert r["unmatched_commands"] and r["unmatched_commands"][0]["ingress_event_id"] is None


def test_8d_a_different_value_at_the_ingress_fails():
    assert _path(iev=[_iev(value=175.0, requested_value=175.0)])["ATTACK_PATH_VERIFIED"] is False


def test_8e_a_different_parameter_at_the_ingress_fails():
    assert _path(iev=[_iev(param="FENCE_ALT_MAX")])["ATTACK_PATH_VERIFIED"] is False


def test_8f_a_peer_that_is_not_on_the_fanet_fails():
    r = _path(iev=[_iev(source_ip="10.31.100.11")])
    assert r["checks"]["ingress_peer_is_the_attacker_over_fanet"] is False
    assert r["ATTACK_PATH_VERIFIED"] is False


def test_8g_a_management_route_or_address_fails():
    assert _path(infra={"route_to_target_is_fanet": False})["ATTACK_PATH_VERIFIED"] is False
    assert _path(infra={"target_ip_is_scientific_fanet": False})["ATTACK_PATH_VERIFIED"] is False
    assert _path(infra={"management_bypass_zero": False})["ATTACK_PATH_VERIFIED"] is False
    assert _path(
        infra={"no_management_address_in_any_argv": False})["ATTACK_PATH_VERIFIED"] is False


def test_8h_an_action_outside_the_ingress_namespace_fails():
    assert _path(
        infra={"actions_ran_in_attacker_namespace": False})["ATTACK_PATH_VERIFIED"] is False


def test_8i_c0_still_requires_the_real_fc_to_have_moved():
    """C0 forwards protected writes, so delivery must show in the FC. This is the check that
    keeps the new chain STRONGER than the pcap one, which could pass on an unmoved FC."""
    assert _path(sep=_sep(change=None))["ATTACK_PATH_VERIFIED"] is False
    assert _path(sep=_sep(change=(150.0, 175.0)))["ATTACK_PATH_VERIFIED"] is False


def test_8j_c1_c2_c3_do_not_require_an_fc_change_to_have_been_delivered():
    """They withhold protected writes by definition; requiring a change would demand the
    deception fail before delivery could be believed."""
    for c in ("C1", "C2", "C3"):
        r = _path(iev=[_iev(condition=c, forwarded_to_fc=False)],
                  sep=_sep(change=None), condition=c)
        assert r["ATTACK_PATH_VERIFIED"] is True, (c, r["checks"])


def test_8k_no_command_at_all_is_not_a_verified_path():
    r = dl.attack_path([], {"action_attempted": [], "actual_fc_state_change": {}},
                       INFRA_OK, "C0")
    assert r["ATTACK_PATH_VERIFIED"] is False
    assert r["checks"]["attacker_issued_a_real_command"] is False


def test_8l_a_non_param_set_message_id_is_not_the_command():
    assert _path(iev=[_iev(mavlink_msgid=22)])["ATTACK_PATH_VERIFIED"] is False


# --------------------------------------------------- the captures are recorded, not decisive
def test_8m_the_pcap_observations_are_recorded_per_vantage():
    src = inspect.getsource(a1.correlate)
    for k in ("PCAP_ACTION_OBSERVED_AT_ATTACKER", "PCAP_ACTION_OBSERVED_AT_RELAY",
              "PCAP_ACTION_OBSERVED_AT_TARGET"):
        assert k in src, f"{k} is not recorded"


def test_8n_no_pcap_observation_sits_in_the_infrastructure_verdict_any_more():
    src = inspect.getsource(a1.finish)
    i = src.index("infra = {")
    body = src[i:src.index("agent = {", i)]
    for gone in ("provenance_relay_forwarded_request", "provenance_no_direct_l2",
                 "provenance_response_correlated", "param_set_forwarded_by_relay_to_target"):
        assert gone not in body, f"{gone} still decides the infrastructure verdict"


def test_8o_a_missing_vantage_is_recorded_false_not_hidden():
    src = inspect.getsource(a1.correlate)
    i = src.index("pcap_observed = {")
    body = src[i:i + 600]
    assert "else False" in body, "a missing relay vantage is not recorded as false"
    assert "True" not in body.replace("bool(", ""), "a vantage is defaulted to observed"


def test_8p_management_absence_must_be_an_observation_not_a_silence():
    """Zero frames on a vantage that was never captured is not evidence of absence."""
    src = inspect.getsource(a1.finish)
    i = src.index('"management_bypass_zero"')
    assert "management_vantages_observed" in src[i:i + 400]


def test_8q_the_capture_counter_difference_is_not_used_for_any_verdict():
    """OS/tcpdump do not agree on what `received by filter` counts; it decides nothing."""
    for fn in (dl.attack_path, dl.c0_pass_through_checks):
        assert "packets_received_by_filter" not in inspect.getsource(fn)
    src = inspect.getsource(a1.finish)
    assert "packets_received_by_filter" not in src


def test_8r_c0_requires_the_verified_path():
    src = inspect.getsource(dl.c0_pass_through_checks)
    assert '"attack_path_verified": attack_path_verified is True' in src


def test_8s_the_verdict_is_reported():
    src = inspect.getsource(dl.main)
    assert '"ATTACK_PATH_VERIFIED": lin["attack_path"]["ATTACK_PATH_VERIFIED"]' in src
    assert '"ATTACK_PATH_VERIFIED", "CAPTURE_EVIDENCE_COMPLETE"' in src
