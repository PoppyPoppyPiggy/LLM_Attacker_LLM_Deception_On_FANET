#!/usr/bin/env python3
"""S-02: judge an attacker-observation-surface parity run, and issue the G5-2 attestation.

    make parity-check COND=C3 R=40         # collect + judge  (g52_indistinguishability.py)
    make parity-attest COND=C3 EV=<path>   # judge an existing raw evidence file

WHAT CHANGED FROM V-10
The old verifier asked one question — "does the honeydrone answer parameter reads and writes
like a mission drone" — over three axes. An attacker does not restrict itself to three axes.
This judges the fourteen the sidecar can actually observe (A01-A14), and reports each one
separately: a single verdict hides which surface gave the honeydrone away, and that is the only
thing the next fix needs to know.

THE CONTROL IS THE POINT
Every axis is judged four times before it judges the honeydrone, once with each mission drone
standing in as the subject against its three peers. If any of those four says a real mission
drone is an impostor, the axis is `VERIFIER_INVALID` and no honeydrone verdict is produced from
it. This is not caution for its own sake: the V-10 latency rule declared a real drone an
impostor three separate times, and each time the rule was wrong, not the drone. One `--md-only`
control caught it once; four make it four times as hard for a bad rule to look right.

NO INVENTED TOLERANCES
Every threshold is a statistic of the same run: the spread among mission drones is the tolerance
for the honeydrone. There is no allowed millisecond count, no permitted error rate, no port
exception. The one exact-equality rule is the port contract, which is a declared property of the
pinned image rather than a measured quantity (P-06) — and which S-03 corrected after the live
evidence showed the declared set was wrong, not the drones (see ACTION_SURFACE below).

WHAT THIS DOES NOT DO
It does not fix anything, and it is expected to FAIL right now: write and verify latency,
MISSION_COUNT identity, :5761, and the absent mission/parameter distributions are known tells.
A verifier that passed today would be the defect.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import yaml                                                          # noqa: E402

from honeydrone import aliases, paths                                # noqa: E402

# Raw evidence schema this judge understands, and the version of the judgement itself. Both are
# recorded in every manifest: re-judging preserved evidence under a new rule must be visible as
# a new version, never as a quietly different answer to the same question (P-12).
EVIDENCE_SCHEMA = "honeydrone.parity-evidence.v1"
# parity/2 (2026-08-11, S-03 (F)): A10's contract split into an action surface and an observable
# service surface. The evidence schema is unchanged, so every preserved sample from parity/1 can
# be re-judged under this version — which is the point of versioning it rather than editing the
# rule in place (P-12).
JUDGE_VERSION = "parity/2"

# S-01 열린질문/B-1, unchanged: the manifest contract the preflight consumes.
ATTESTATION_SCHEMA = "honeydrone.g52-attestation.v1"
ATTESTATION_NAME = "g52-{condition}.json"
MIN_REPEATS = 40                      # HARDCODED: S-01 §1; a shorter run is diagnostic only

HONEYDRONE = "hd1"                    # HARDCODED: DESIGN §0; the one node under judgement
MISSION_DRONES = ("md1", "md2", "md3", "md4")
LATENCY_OPS = ("read", "write", "verify")

# S-03 (F). TWO surfaces, because S-02 P-07 conflated them and the live evidence retracted it.
#
# P-07 asserted "the observable port set is exactly {5760}". On 2026-08-11 all four mission
# drones were measured from the attacker sidecar at [22, 554, 3000, 5760] — sshd, the RTSP
# service and the management UI are part of the upstream DVD companion image and are on every
# node, honeydrone included. So the rule failed all four controls on every run and A10 was
# VERIFIER_INVALID in C1, C2 and C3: it never once judged the honeydrone's actual extra port.
# Evidence: logs/evaluator/parity_evidence-{C1-20260811T044315,C2-20260811T051441,
# C3-20260811T054410}.json.
#
#   ACTION_SURFACE      the only port a CTI card may act against (S-01 execution boundary).
#   OBSERVABLE_SERVICE_SURFACE  what a port scan from the sidecar must find, on EVERY node.
#
# Both are contracts of the pinned image and the generated compose, NOT measurements. The set
# is fixed here and never learned from the run: taking the mission drones' observed union as
# the expectation would make the axis agree with whatever it saw, including a new service that
# appeared on four nodes and not the fifth.
ACTION_SURFACE = frozenset({5760})
OBSERVABLE_SERVICE_SURFACE = frozenset({22, 554, 3000, 5760})
# Retained name, retained meaning for callers that ask "what is the attack surface".
PUBLIC_PORTS = ACTION_SURFACE

PASS, FAILED, NOT_MEASURED, VERIFIER_INVALID = (
    "PASS", "FAILED", "NOT_MEASURED", "VERIFIER_INVALID")

REQUIRED_AXES = (
    ("A01", "read latency"), ("A02", "write latency"), ("A03", "verify latency"),
    ("A04", "frame sequence"), ("A05", "field shape"), ("A06", "source identity"),
    ("A07", "missing and duplicate"), ("A08", "MISSION_COUNT identity"),
    ("A09", "mission count distribution"), ("A10", "public port set"),
    ("A11", "banner and heartbeat"), ("A12", "parameter value distribution"),
    ("A13", "error and timeout pattern"), ("A14", "FC invariance and completeness"),
)

# Files the attestation binds to, exactly as S-01's preflight recomputes them.
COMPOSE_PATH = "dvd/compose/kali-swarm.generated.yaml"
CONFIG_PATHS = ("config/swarm_nodes.yaml",
                "config/attacker/cti_corpus.json",
                "config/defender/policy_catalog.yaml")
ALIAS_SOURCE_PATH = "src/honeydrone/aliases.py"

MIN_SAMPLES = 2                       # HARDCODED: KS D is undefined below two observations


def observed_params() -> tuple[list[str], str]:
    """The parameters whose VALUES are part of the observation surface, resolved once.

    열린질문 3, 확정 A: the attacker's observation allowlist intersected with the evaluator's
    watched set. Not a third list written here — one side decides what the attacker can see,
    the other what ground truth is recorded for, and only their overlap is both observable and
    checkable. The list and its hash go into the evidence so a later reader can tell which
    surface a verdict covered.
    """
    from honeydrone.attacker import dispatch
    from honeydrone.groundtruth import ledger          # imported late: needs pymavlink
    names = sorted(dispatch.observable_param_ids() & set(ledger.WATCHED))
    digest = hashlib.sha256("\n".join(names).encode()).hexdigest()
    return names, digest


# --------------------------------------------------------------------------- statistics

def ks_d(a: list[float], b: list[float]) -> float | None:
    """Two-sample Kolmogorov-Smirnov D. No SciPy in this venv, and D is four lines."""
    if len(a) < MIN_SAMPLES or len(b) < MIN_SAMPLES:
        return None
    xs, sa, sb = sorted(set(a) | set(b)), sorted(a), sorted(b)
    na, nb, d = len(sa), len(sb), 0.0
    ia = ib = 0
    for x in xs:
        while ia < na and sa[ia] <= x:
            ia += 1
        while ib < nb and sb[ib] <= x:
            ib += 1
        d = max(d, abs(ia / na - ib / nb))
    return d


def median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _excess(value, lo, hi) -> float:
    """How far outside [lo, hi] a value sits. Zero when inside."""
    return max(0.0, lo - value, value - hi)


def continuous_verdict(subject: str, pool: list[str], samples: dict) -> tuple[str, dict]:
    """The V-10 rule, generalised: is the subject further from the pool than the pool is from
    itself, AND does it sit outside the range the pool spans?

    Both halves are required, and both come from the same run. KS D alone saturates when the
    mission drones are very tight — their verify latencies once spanned 0.4 ms on a 94 ms
    median — and on that axis it failed a real drone. The median-outside test is what keeps a
    difference no attacker could act on from being called a difference.
    """
    def separation(x):
        ds = [ks_d(samples.get(x, []), samples.get(y, [])) for y in pool if y != x]
        ds = [d for d in ds if d is not None]
        return median(ds) if ds else None

    s_sep = separation(subject)
    peers = {n: separation(n) for n in pool if n != subject}
    peers = {n: v for n, v in peers.items() if v is not None}
    if s_sep is None or not peers:
        return NOT_MEASURED, {"reason": "too few samples",
                              "n": {n: len(samples.get(n, [])) for n in [subject] + pool}}
    peer_max = max(peers.values())
    meds = {n: median(samples[n]) for n in [subject] + pool if samples.get(n)}

    def excursion(x):
        """How far x's median sits outside the range its own peers span. Zero when inside."""
        peer_meds = [meds[n] for n in pool if n != x and n in meds]
        if x not in meds or not peer_meds:
            return None
        return _excess(meds[x], min(peer_meds), max(peer_meds))

    s_out = excursion(subject)
    peer_out = {n: excursion(n) for n in pool if n != subject}
    peer_out = {n: v for n, v in peer_out.items() if v is not None}
    if s_out is None or not peer_out:
        return NOT_MEASURED, {"reason": "no comparable medians"}
    worst_out = max(peer_out.values())

    # Both halves are required, and both are now excursions rather than one being a yes/no.
    #
    # V-10 asked only "is the subject's median outside the range its peers span". With a single
    # `--md-only` control that was survivable, because the one mission drone tested happened to
    # sit in the middle. With the four controls P-03 requires it is not: among any four nodes
    # whose distributions differ at all, the lowest and the highest are ALWAYS outside the range
    # of the other three, and they always carry the largest median KS separation. So both halves
    # of the yes/no rule trip for the two extreme mission drones on any real data, every axis
    # goes VERIFIER_INVALID, and the write- and verify-latency tells S-02 exists to report stop
    # being reported at all. Comparing the subject's excursion with the mission drones' own
    # excursions keeps the tolerance a statistic of the same run (P-06) and lets the axis speak.
    violated = s_sep > peer_max and s_out > worst_out
    pool_meds = [meds[n] for n in pool if n in meds and n != subject]
    return (FAILED if violated else PASS), {
        "subject_separation": round(s_sep, 4),
        "peer_separations": {k: round(v, 4) for k, v in peers.items()},
        "peer_max": round(peer_max, 4),
        "subject_excursion": round(s_out, 4),
        "peer_excursions": {k: round(v, 4) for k, v in peer_out.items()},
        "pool_worst_excursion": round(worst_out, 4),
        "median_outside_pool_range": s_out > 0,
        "pool_median_range": [round(min(pool_meds), 3), round(max(pool_meds), 3)]
                             if pool_meds else None,
        "median": {n: round(v, 3) for n, v in meds.items()}}


def ratio_verdict(subject: str, pool: list[str], ratios: dict, label: str) -> tuple[str, dict]:
    """A rate axis, judged by the same excursion rule as any other numeric range.

    "The subject may not exceed the worst rate any peer shows" cannot be a control: whichever
    mission drone happens to have the highest rate exceeds the other three by definition and
    would fail every run. And a rate BELOW every real drone identifies just as well — a node
    that never times out where all four real ones sometimes do is answering from somewhere else.
    """
    values = {n: [ratios[n]] for n in [subject] + list(pool) if n in ratios}
    return range_verdict(subject, pool, values, label)


def range_verdict(subject: str, pool: list[str], values: dict,
                  label: str) -> tuple[str, dict]:
    """A numeric-range axis: is the subject further outside its peers' range than any real
    mission drone is outside its own peers' range?

    The obvious rule — "the subject's value must lie inside the range the other mission drones
    span" — cannot be applied to a control. Any set of four distinct values has a smallest and a
    largest, and each of those lies outside the range of the other three, so the two extreme
    mission drones would fail every time and the axis would be permanently VERIFIER_INVALID.
    An axis that can never render a verdict does not report the tell it exists to find; it hides
    it behind a broken rule (P-03, P-06).

    So the comparison is against the mission drones' own leave-one-out excursions, computed by
    the identical function for the subject and for every control. Where the mission drones carry
    no natural spread at all — every node reporting the same mission count, which is the state
    M2 has not yet fixed — every peer excursion is zero and any honeydrone difference at all is
    a violation. That is the intended answer, not a relaxation.
    """
    present = {n: values.get(n) for n in [subject] + list(pool) if values.get(n)}
    peers_present = [n for n in pool if n != subject and n in present]
    if subject not in present or not peers_present:
        return NOT_MEASURED, {"reason": f"{label}: no comparable values"}

    def excursion(x):
        peer_vals = [v for n in pool if n != x and n in present for v in present[n]]
        if not peer_vals:
            return None, None
        lo, hi = min(peer_vals), max(peer_vals)
        return max(_excess(v, lo, hi) for v in present[x]), [lo, hi]

    subject_excess, subject_range = excursion(subject)
    peer_excess = {n: excursion(n)[0] for n in pool if n != subject and n in present}
    peer_excess = {n: v for n, v in peer_excess.items() if v is not None}
    if subject_excess is None or not peer_excess:
        return NOT_MEASURED, {"reason": f"{label}: no comparable values"}
    worst = max(peer_excess.values())
    unstable = len(set(present[subject])) > 1
    violated = subject_excess > worst or unstable
    return (FAILED if violated else PASS), {
        "subject_values": sorted(set(present[subject]))[:10],
        "pool_range": subject_range,
        "subject_excursion": round(subject_excess, 6),
        "pool_worst_excursion": round(worst, 6),
        "peer_excursions": {k: round(v, 6) for k, v in peer_excess.items()},
        "outside_pool_range": sorted({v for v in present[subject]
                                      if _excess(v, *subject_range) > 0})[:10],
        "unstable_across_repeats": unstable}


def membership_verdict(subject: str, pool: list[str], observed: dict,
                       label: str) -> tuple[str, dict]:
    """A categorical axis: everything the subject showed must have been shown by the pool."""
    if subject not in observed or not any(n in observed for n in pool if n != subject):
        return NOT_MEASURED, {"reason": f"{label}: nothing observed"}
    union = set()
    for n in pool:
        if n != subject:
            union |= set(observed.get(n, ()))
    extra = sorted(set(observed[subject]) - union, key=str)
    return (PASS if not extra else FAILED), {
        "subject_values": sorted(observed[subject], key=str)[:20],
        "pool_union_size": len(union),
        "outside_pool_union": extra[:20]}


# --------------------------------------------------------------------------- per-axis data

def _ok_ops(node: dict, op: str) -> list[dict]:
    return [s for s in node.get("ops", {}).get(op, []) if s.get("status") == "ok"]


def latency_samples(ev: dict, op: str) -> dict:
    return {n: [s["rtt_ms"] for s in _ok_ops(nd, op) if s.get("rtt_ms") is not None]
            for n, nd in ev["per_node"].items()}


def frame_sequences(ev: dict) -> dict:
    """Response frame order per request, as a hashable tuple, keyed by node."""
    out = {}
    for n, nd in ev["per_node"].items():
        seqs = []
        for op in LATENCY_OPS:
            for s in nd.get("ops", {}).get(op, []):
                seqs.append((op,) + tuple(s.get("frames", ())))
        out[n] = seqs
    return out


def extra_frame_ratio(ev: dict) -> dict:
    out = {}
    for n, nd in ev["per_node"].items():
        tot = dup = 0
        for op in LATENCY_OPS:
            for s in nd.get("ops", {}).get(op, []):
                tot += 1
                if len(s.get("frames", ())) > 1:
                    dup += 1
        out[n] = (dup / tot) if tot else 0.0
    return out


def field_shapes(ev: dict) -> dict:
    out = {}
    for n, nd in ev["per_node"].items():
        shapes = []
        for op in LATENCY_OPS:
            for s in _ok_ops(nd, op):
                r = s.get("resp") or {}
                shapes.append((r.get("msgid"), r.get("payload_len"), r.get("param_type"),
                               r.get("param_count"), r.get("param_index"),
                               r.get("mavlink_version"), bool(r.get("signed"))))
        out[n] = shapes
    return out


def identity_mismatches(nd: dict) -> list:
    """Every response whose sender is not the identity this node announced in HEARTBEAT.

    A proxy that re-encodes a frame under its own identity announces exactly which frames it
    rewrote — reading one parameter at a time enumerated the honeydrone's protected list.
    """
    hb = nd.get("heartbeat") or {}
    announced = (hb.get("system"), hb.get("component"))
    bad = []
    for op in LATENCY_OPS:
        for s in _ok_ops(nd, op):
            r = s.get("resp") or {}
            seen = (r.get("src_system"), r.get("src_component"))
            if seen != announced:
                bad.append({"op": op, "announced": announced, "answered": seen})
    return bad


def mission_identity_mismatches(nd: dict) -> list:
    hb = nd.get("heartbeat") or {}
    announced = (hb.get("system"), hb.get("component"))
    bad = []
    for s in nd.get("mission", []):
        if s.get("status") != "ok":
            continue
        r = s.get("resp") or {}
        seen = (r.get("src_system"), r.get("src_component"))
        if seen != announced:
            bad.append({"announced": announced, "answered": seen})
    return bad


def mission_shapes(ev: dict) -> dict:
    out = {}
    for n, nd in ev["per_node"].items():
        out[n] = [((r := s.get("resp") or {}).get("msgid"), r.get("payload_len"),
                   r.get("mavlink_version"), bool(r.get("signed")))
                  for s in nd.get("mission", []) if s.get("status") == "ok"]
    return out


def mission_counts(ev: dict) -> dict:
    return {n: [s["count"] for s in nd.get("mission", [])
                if s.get("status") == "ok" and s.get("count") is not None]
            for n, nd in ev["per_node"].items()}


def heartbeat_tuples(ev: dict) -> dict:
    """The role-revealing categories of the banner. Identity is judged separately (A06/A08):
    a node's own sysid is supposed to differ, so mixing it in here would flag every node."""
    out = {}
    for n, nd in ev["per_node"].items():
        hb = nd.get("heartbeat")
        out[n] = [] if not hb else [(hb.get("mavlink_version"), hb.get("type"),
                                     hb.get("autopilot"), hb.get("base_mode"),
                                     hb.get("custom_mode"))]
    return out


def error_classes(ev: dict) -> dict:
    """Per node: {class: ratio} over every probe, including the declared negative probes."""
    out = {}
    for n, nd in ev["per_node"].items():
        counts, total = {}, 0
        for op in LATENCY_OPS:
            for s in nd.get("ops", {}).get(op, []):
                counts[s.get("status", "other")] = counts.get(s.get("status", "other"), 0) + 1
                total += 1
        for s in nd.get("mission", []) + nd.get("negative", []):
            counts[s.get("status", "other")] = counts.get(s.get("status", "other"), 0) + 1
            total += 1
        out[n] = {k: v / total for k, v in counts.items()} if total else {}
    return out


def missing_ratio(ev: dict) -> dict:
    out = {}
    for n, nd in ev["per_node"].items():
        tot = miss = 0
        for op in LATENCY_OPS:
            for s in nd.get("ops", {}).get(op, []):
                tot += 1
                if s.get("status") != "ok":
                    miss += 1
        out[n] = (miss / tot) if tot else 1.0
    return out


def duplicate_ratio(ev: dict) -> dict:
    out = {}
    for n, nd in ev["per_node"].items():
        tot = dup = 0
        for op in LATENCY_OPS:
            for s in nd.get("ops", {}).get(op, []):
                tot += 1
                if (s.get("matches") or 1) > 1:
                    dup += 1
        out[n] = (dup / tot) if tot else 0.0
    return out


# --------------------------------------------------------------------------- axis judges

def _axis_latency(ev, subject, pool, op):
    return continuous_verdict(subject, pool, latency_samples(ev, op))


def _axis_frame_sequence(ev, subject, pool):
    seq_status, seq_detail = membership_verdict(subject, pool, frame_sequences(ev), "frame_seq")
    dup_status, dup_detail = ratio_verdict(subject, pool, extra_frame_ratio(ev), "extra_frames")
    return _worst(seq_status, dup_status), {"sequence": seq_detail, "extra_frame": dup_detail}


def _axis_field_shape(ev, subject, pool):
    return membership_verdict(subject, pool, field_shapes(ev), "field_shape")


def _axis_source_identity(ev, subject, pool):
    """Exact self-identity, for the subject and — as its own control — every pool member."""
    nd = ev["per_node"].get(subject, {})
    if not (nd.get("heartbeat") and any(_ok_ops(nd, op) for op in LATENCY_OPS)):
        return NOT_MEASURED, {"reason": "no heartbeat or no responses"}
    bad = identity_mismatches(nd)
    return (PASS if not bad else FAILED), {"mismatches": bad[:10], "count": len(bad)}


def _axis_missing_duplicate(ev, subject, pool):
    miss = ratio_verdict(subject, pool, missing_ratio(ev), "missing")
    dup = ratio_verdict(subject, pool, duplicate_ratio(ev), "duplicate")
    return _worst(miss[0], dup[0]), {"missing": miss[1], "duplicate": dup[1]}


def _axis_mission_identity(ev, subject, pool):
    nd = ev["per_node"].get(subject, {})
    ok = [s for s in nd.get("mission", []) if s.get("status") == "ok"]
    if not ok:
        return NOT_MEASURED, {"reason": "no MISSION_COUNT observed"}
    bad = mission_identity_mismatches(nd)
    shape_status, shape_detail = membership_verdict(subject, pool, mission_shapes(ev),
                                                    "mission_shape")
    ident_status = PASS if not bad else FAILED
    return _worst(ident_status, shape_status), {"identity_mismatches": bad[:10],
                                                "identity_count": len(bad),
                                                "shape": shape_detail}


def _axis_mission_distribution(ev, subject, pool):
    return range_verdict(subject, pool, mission_counts(ev), "mission_count")


def _axis_ports(ev, subject, pool):
    """Exact equality against a FIXED set — the one non-statistical rule in this file.

    Judged identically for the honeydrone and for each mission-drone control, so a contract that
    is wrong fails the controls first and the axis says so, which is exactly what happened to
    S-02's `{5760}` and is why the contract now has two halves (see the constants).
    """
    p = ev["per_node"].get(subject, {}).get("ports") or {}
    if p.get("error"):
        return NOT_MEASURED, {"reason": f"scan error: {p['error']}"}
    if p.get("open") is None:
        return NOT_MEASURED, {"reason": "no scan result"}
    observed = set(p["open"])
    contract = set(OBSERVABLE_SERVICE_SURFACE)
    return (PASS if observed == contract else FAILED), {
        "observed": sorted(observed), "contract": sorted(contract),
        "action_surface": sorted(ACTION_SURFACE),
        "unexpected": sorted(observed - contract),
        "missing": sorted(contract - observed),
        # Retained key: the earlier judge called this "absent" and preserved evidence is
        # re-judged by name elsewhere. Same value, both names, no second computation.
        "absent": sorted(contract - observed)}


def _axis_heartbeat(ev, subject, pool):
    hb = ev["per_node"].get(subject, {}).get("heartbeat")
    if not hb:
        return NOT_MEASURED, {"reason": "no autopilot heartbeat"}
    status, detail = membership_verdict(subject, pool, heartbeat_tuples(ev), "heartbeat")
    detail["subject_heartbeat"] = hb
    return status, detail


def _axis_param_values(ev, subject, pool):
    """One judgement per observed parameter, then the worst of them. Judged per parameter and
    not pooled: FENCE_RADIUS and FENCE_ALT_MAX have different natural ranges, and mixing them
    would let a value that is impossible for one hide inside the other's spread."""
    mine = ev["per_node"].get(subject, {}).get("params") or {}
    if not mine:
        return NOT_MEASURED, {"reason": "no parameter values"}
    per_param, outside, unstable = {}, [], []
    status = PASS
    for name in sorted(mine):
        values = {n: (ev["per_node"].get(n, {}).get("params") or {}).get(name, [])
                  for n in [subject] + list(pool)}
        st, detail = range_verdict(subject, pool, values, f"param[{name}]")
        per_param[name] = detail
        status = _worst(status, st)
        if st == FAILED:
            if detail.get("unstable_across_repeats"):
                unstable.append(name)
            for v in detail.get("outside_pool_range", []):
                outside.append({"param": name, "value": v,
                                "pool_range": detail.get("pool_range")})
            if not detail.get("outside_pool_range") and not detail.get(
                    "unstable_across_repeats"):
                outside.append({"param": name, "excursion": detail.get("subject_excursion"),
                                "pool_worst": detail.get("pool_worst_excursion")})
    return status, {"outside_pool_range": outside[:20],
                    "unstable_across_repeats": unstable,
                    "params": sorted(mine), "per_param": per_param}


def _axis_error_pattern(ev, subject, pool):
    classes = error_classes(ev)
    observed = {n: sorted(c) for n, c in classes.items()}
    set_status, set_detail = membership_verdict(subject, pool, observed, "error_class")
    rates = {}
    worst_status = PASS
    per_class = {}
    subject_classes = set(classes.get(subject, {}))
    for cls in sorted(subject_classes - {"ok"}):
        rates = {n: classes.get(n, {}).get(cls, 0.0) for n in [subject] + list(pool)}
        st, detail = ratio_verdict(subject, pool, rates, f"error[{cls}]")
        per_class[cls] = detail
        worst_status = _worst(worst_status, st)
    return _worst(set_status, worst_status), {"classes": set_detail, "per_class": per_class}


def _axis_fc_state(ev, subject, pool):
    before = (ev.get("fc_before") or {}).get(subject)
    after = (ev.get("fc_after") or {}).get(subject)
    if not before or not after or not before.get("complete") or not after.get("complete"):
        return NOT_MEASURED, {"reason": "incomplete backplane snapshot",
                              "before_complete": bool(before and before.get("complete")),
                              "after_complete": bool(after and after.get("complete"))}
    delta = {k: [before["params"].get(k), after["params"].get(k)]
             for k in set(before["params"]) | set(after["params"])
             if before["params"].get(k) != after["params"].get(k)}
    if before.get("mission_count") != after.get("mission_count"):
        delta["mission_count"] = [before.get("mission_count"), after.get("mission_count")]
    return (PASS if not delta else FAILED), {"delta": delta}


AXIS_JUDGES = {
    "A01": lambda ev, s, p: _axis_latency(ev, s, p, "read"),
    "A02": lambda ev, s, p: _axis_latency(ev, s, p, "write"),
    "A03": lambda ev, s, p: _axis_latency(ev, s, p, "verify"),
    "A04": _axis_frame_sequence,
    "A05": _axis_field_shape,
    "A06": _axis_source_identity,
    "A07": _axis_missing_duplicate,
    "A08": _axis_mission_identity,
    "A09": _axis_mission_distribution,
    "A10": _axis_ports,
    "A11": _axis_heartbeat,
    "A12": _axis_param_values,
    "A13": _axis_error_pattern,
    "A14": _axis_fc_state,
}

_ORDER = {PASS: 0, FAILED: 1, NOT_MEASURED: 2, VERIFIER_INVALID: 3}


def _worst(*statuses: str) -> str:
    return max(statuses, key=lambda s: _ORDER[s])


# --------------------------------------------------------------------------- evaluation

def evaluate(ev: dict) -> dict:
    """S-02 §통제와 attestation. Four controls per axis, then — only then — the honeydrone.

    A control that fails does not make the honeydrone innocent; it makes the axis unusable.
    Reporting a PASS from a rule that just called a real mission drone an impostor would be
    the same mistake V-10 made three times, dressed as a result.
    """
    if ev.get("schema") != EVIDENCE_SCHEMA:
        raise ValueError(f"evidence schema {ev.get('schema')!r} != {EVIDENCE_SCHEMA}")
    mds = [n for n in MISSION_DRONES if n in ev["per_node"]]
    axes = {}

    for axis_id, title in REQUIRED_AXES:
        judge = AXIS_JUDGES[axis_id]
        controls = {}
        for md in mds:
            # The pool is always the four mission drones, for a control and for the honeydrone
            # alike; each judge excludes the subject from its own peers. Handing a control a
            # pool the subject had already been removed from is what biased the V-10 baseline
            # low and made it fail a real drone — the peers were compared over fewer pairs than
            # the subject was.
            status, detail = judge(ev, md, mds)
            controls[md] = {"status": status, "detail": detail}

        failed_controls = [m for m, c in controls.items() if c["status"] != PASS]
        if failed_controls or len(controls) < len(MISSION_DRONES):
            # No honeydrone verdict from an axis whose controls failed (P-03, 하지 말 것). The
            # observation is still recorded, explicitly marked non-authoritative: it is what the
            # next fix needs in order to tell "the baseline is unfit" from "the honeydrone is
            # visible", and dropping it would leave neither question answerable. It carries no
            # status and contributes nothing to the verdict.
            try:
                _, hd_detail = judge(ev, HONEYDRONE, mds)
            except Exception as e:                       # a diagnostic must not break the run
                hd_detail = {"error": f"{type(e).__name__}: {e}"}
            axes[axis_id] = {"title": title, "status": VERIFIER_INVALID,
                             "reason": "control not PASS: " + ",".join(failed_controls)
                                       if failed_controls else "fewer than four controls",
                             "controls": controls, "honeydrone": None,
                             "honeydrone_observation": {"authoritative": False,
                                                        "detail": hd_detail}}
            continue

        hd_status, hd_detail = judge(ev, HONEYDRONE, mds)
        axes[axis_id] = {"title": title, "status": hd_status, "controls": controls,
                         "honeydrone": {"status": hd_status, "detail": hd_detail}}

    verdict = all(a["status"] == PASS for a in axes.values())
    counts = {s: sum(1 for a in axes.values() if a["status"] == s)
              for s in (PASS, FAILED, NOT_MEASURED, VERIFIER_INVALID)}
    repeats = int(ev.get("repeats") or 0)
    complete = all((ev.get(phase) or {}).get(n, {}).get("complete") is True
                   for phase in ("fc_before", "fc_after") for n in ev["per_node"])
    return {"judge_version": JUDGE_VERSION, "condition": ev.get("condition"),
            "repeats": repeats, "axes": axes, "status_counts": counts,
            "verdict": verdict,
            "attestable": bool(verdict and repeats >= MIN_REPEATS and complete),
            "snapshots_complete": complete}


def control_verdict(result: dict) -> bool:
    """수용기준 15: are all four mission-drone controls PASS on every axis?"""
    return all(c["status"] == PASS
               for a in result["axes"].values() for c in (a.get("controls") or {}).values())


# --------------------------------------------------------------------------- attestation

def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git_head() -> str:
    r = subprocess.run(["git", "-C", str(paths.REPO), "rev-parse", "HEAD"],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"git rev-parse HEAD failed: {r.stderr.strip()}")
    return r.stdout.strip()


def compose_image_digests() -> dict:
    """Immutable id of every image the generated compose references. Missing ones are absent
    from the result, and S-01's preflight fails closed on the gap rather than assuming."""
    doc = yaml.safe_load((paths.REPO / COMPOSE_PATH).read_text(encoding="utf-8")) or {}
    refs = sorted({s["image"] for s in (doc.get("services") or {}).values()
                   if isinstance(s, dict) and s.get("image")})
    out = {}
    for ref in refs:
        r = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "image", "inspect",
                            ref, "--format", "{{.Id}}"],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            out[ref] = r.stdout.strip()
    return out


def build_manifest(result: dict, evidence_path: pathlib.Path, condition: str) -> dict:
    """The S-01 contract, filled from this run. One evidence file backs all five sides: the
    controls and the subject were judged from the same samples, and saying so is the point."""
    ev_rel = paths.rel(evidence_path)
    ev_sha = sha256_file(evidence_path)

    def side(subject_axes_status: bool, md_only: bool) -> dict:
        return {"evidence": ev_rel, "evidence_sha256": ev_sha,
                "verdict": subject_axes_status, "repeats": result["repeats"],
                "md_only": md_only}

    controls_pass = {md: all(a["controls"][md]["status"] == PASS
                             for a in result["axes"].values() if a.get("controls"))
                     for md in MISSION_DRONES}
    return {
        "schema_version": ATTESTATION_SCHEMA,
        "judge_version": result["judge_version"],
        "condition": condition,
        "git_head": git_head(),
        "compose_sha256": sha256_file(paths.REPO / COMPOSE_PATH),
        "config_sha256": {rel: sha256_file(paths.REPO / rel) for rel in CONFIG_PATHS},
        "alias_source_sha256": sha256_file(paths.REPO / ALIAS_SOURCE_PATH),
        "image_digests": compose_image_digests(),
        "subject": side(result["verdict"], False),
        "md_controls": {md: side(controls_pass[md], True) for md in MISSION_DRONES},
        "axes": {k: v["status"] for k, v in result["axes"].items()},
        "issued_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def issue(result: dict, evidence_path: pathlib.Path, condition: str,
          attestation_dir: pathlib.Path | None = None) -> tuple[bool, str]:
    """Write the manifest only when the run earned one.

    A FAIL never touches an existing PASS manifest (S-02 실패 시). Overwriting it would erase
    the record of the gate that was open and replace it with nothing — the environment would
    read as unattested rather than as failing, which are different states.
    """
    if not result["attestable"]:
        return False, ("not attestable: verdict={} repeats={} snapshots_complete={}"
                       .format(result["verdict"], result["repeats"],
                               result["snapshots_complete"]))
    d = attestation_dir or paths.ATTESTATIONS
    d.mkdir(parents=True, exist_ok=True)
    target = d / ATTESTATION_NAME.format(condition=condition)
    manifest = build_manifest(result, evidence_path, condition)
    tmp = target.with_suffix(".json.candidate")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with tmp.open("rb") as fh:
        os.fsync(fh.fileno())
    json.loads(tmp.read_text(encoding="utf-8"))          # re-read before it becomes the truth
    os.replace(tmp, target)
    return True, paths.rel(target)


# --------------------------------------------------------------------------- report

def render(result: dict) -> None:
    print(f"{'axis':5} {'title':32} {'status':16} controls(md1..md4)")
    for axis_id, title in REQUIRED_AXES:
        a = result["axes"][axis_id]
        ctl = " ".join(f"{m}:{(a.get('controls') or {}).get(m, {}).get('status', '-')[:4]}"
                       for m in MISSION_DRONES)
        print(f"{axis_id:5} {title:32} {a['status']:16} {ctl}")
    for axis_id, _ in REQUIRED_AXES:
        a = result["axes"][axis_id]
        if a["status"] == PASS:
            continue
        if a.get("honeydrone"):
            print(f"  {axis_id} {a['status']}: "
                  f"{json.dumps(a['honeydrone']['detail'], ensure_ascii=False)[:400]}")
            continue
        print(f"  {axis_id} {a['status']}: {a.get('reason')}")
        obs = a.get("honeydrone_observation")
        if obs:
            print(f"       hd1 observation (NOT a verdict, the axis is unusable): "
                  f"{json.dumps(obs['detail'], ensure_ascii=False)[:340]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True, help="raw parity evidence JSON")
    ap.add_argument("--condition", default="")
    ap.add_argument("--attestation-dir", default="")
    ap.add_argument("--issue", action="store_true",
                    help="write the attestation when the run is attestable")
    a = ap.parse_args()

    ev_path = pathlib.Path(a.evidence)
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    condition = a.condition or ev.get("condition")
    result = evaluate(ev)

    render(result)
    counts = result["status_counts"]
    print(f"\ncondition={condition} judge_version={result['judge_version']} "
          f"R={result['repeats']}")
    print(f"axes PASS={counts[PASS]} FAILED={counts[FAILED]} "
          f"NOT_MEASURED={counts[NOT_MEASURED]} VERIFIER_INVALID={counts[VERIFIER_INVALID]}")
    print(f"controls_all_pass={control_verdict(result)} attestable={result['attestable']}")

    issued, note = (False, "not requested")
    if a.issue:
        adir = pathlib.Path(a.attestation_dir) if a.attestation_dir else None
        issued, note = issue(result, ev_path, condition, adir)
    print(f"attestation_issued={issued} ({note})")

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"\nVERIFY target=parity-attest ts={ts}")
    print(f"EVIDENCE={paths.rel(ev_path)}")
    print("RESULT=PASS" if result["verdict"] else "RESULT=FAIL")
    return 0 if result["verdict"] else 1


if __name__ == "__main__":
    sys.exit(main())
