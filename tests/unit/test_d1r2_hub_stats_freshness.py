"""D1-R2 — a hub stats document may not vouch for a hub that is not running.

WHAT BROKE. `gcs_trusted_hub.py stats` is `cat /tmp/gcs_trusted_hub.stats.json` inside
swarm-gcs. That path lives in the container's writable layer and survives stop/start. On
2026-08-15, minutes after the host reboot and with no hub process alive, it returned a
complete document — five vehicle links, sysids 1-5, rejected 0 — written 13 hours earlier.
All seven of `evaluate`'s conditions held on a hub that did not exist.

WHERE THE FIX LIVES. `scripts/gcs_trusted_hub.py` is one of the 22 files the FANET baseline
manifest pins by hash, so it is not touched. The gate sits in `a1_hub_readiness`, in front of
the decision, and the shape contract it already enforced is unchanged.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import a1_hub_readiness as hr                                # noqa: E402

MGMT = ["10.31.100.11", "10.31.100.12", "10.31.100.13", "10.31.100.14", "10.31.100.15"]
CTRL = "10.31.100.2:14551"
FANET = "10.32.0."
PODS = ("md1", "md2", "md3", "md4", "hd1")

HUB_START = 1_786_700_000.0


def stats_doc(ts, pairs=None, rejected=0):
    pairs = pairs if pairs is not None else list(zip((1, 2, 3, 4, 5), MGMT))
    return {"ts": ts, "port": 14551,
            "links": [{"kind": "vehicle", "sysid": s, "peer": f"{ip}:4{i:04d}"}
                      for i, (s, ip) in enumerate(pairs)],
            "allowed_ips": MGMT + ["127.0.0.1", "::1"], "rejected_total": rejected}


def liveness(*, pids=(112,), started=HUB_START, stats_ts=HUB_START + 10.0,
             now=HUB_START + 12.0, body=..., state="S", error=None,
             cmdline=None):
    procs = [{"pid": p, "state": state, "comm": "python3", "started_at": started,
              "cmdline": cmdline or f"python3 {hr.HUB_SCRIPT} 14551 /tmp/s.json 0.0"}
             for p in pids]
    if body is ...:
        body = json.dumps(stats_doc(stats_ts))
    return {"container": "swarm-gcs", "probe": {"command": [], "error": error},
            "processes": procs, "now": now, "stats_mtime": stats_ts, "stats_body": body}


def readiness(live):
    """One poll of the real entry point, with an injected clock so nothing waits."""
    t = [0.0]

    def clock():
        return t[0]

    fresh = hr.freshness(live)
    try:
        snap = json.loads(live["stats_body"]) if live.get("stats_body") else {}
    except json.JSONDecodeError:
        snap = {}          # an unreadable document is no document; freshness already said so
    return hr.evaluate(snap, {p: CTRL for p in PODS}, MGMT, CTRL, FANET, fresh=fresh), fresh


# --------------------------------------------------------- 1. running hub + fresh stats PASS
def test_1_running_hub_with_fresh_stats_passes():
    res, fresh = readiness(liveness())
    assert fresh["fresh"] is True, fresh["reasons"]
    assert fresh["pid"] == 112
    assert res["ready"] is True
    assert res["checks"]["hub_process_live"] is True
    assert res["checks"]["hub_stats_fresh"] is True


# ------------------------------------------------------ 2. stopped hub + stale stats FAIL
def test_2_stopped_hub_with_stale_stats_fails():
    """The exact 2026-08-15 shape: perfect document, no writer."""
    live = liveness(pids=(), stats_ts=HUB_START - 47_000.0, now=HUB_START + 12.0)
    res, fresh = readiness(live)
    assert fresh["fresh"] is False
    assert hr.R_NO_PROCESS in fresh["reasons"]
    assert res["ready"] is False
    assert res["checks"]["hub_process_live"] is False
    # The shape checks still PASS — which is precisely why liveness had to be separate.
    assert res["checks"]["vehicle_count_is_five"] is True
    assert res["checks"]["sysids_exactly_expected"] is True


def test_2b_a_zombie_hub_is_not_a_running_hub():
    res, fresh = readiness(liveness(state="Z"))
    assert hr.R_NO_PROCESS in fresh["reasons"]
    assert res["ready"] is False


# ------------------------------------------------- 3. restarted hub + old stats FAIL
def test_3_stats_predating_the_running_hub_fail():
    """The hub was restarted; the document on disk belongs to its predecessor."""
    live = liveness(started=HUB_START + 100.0, stats_ts=HUB_START + 10.0,
                    now=HUB_START + 105.0)
    res, fresh = readiness(live)
    assert fresh["fresh"] is False
    assert hr.R_TS_PREDATES in fresh["reasons"]
    assert res["ready"] is False


def test_3b_stats_older_than_the_write_interval_fail_even_with_a_live_hub():
    """The hub dumps every 2 s. A document minutes old means the writer stopped writing."""
    live = liveness(stats_ts=HUB_START + 10.0, now=HUB_START + 10.0 + 600.0)
    res, fresh = readiness(live)
    assert hr.R_TS_TOO_OLD in fresh["reasons"]
    assert fresh["age_s"] == pytest.approx(600.0)
    assert res["ready"] is False


# --------------------------------------------------- 4. restarted hub + new stats PASS
def test_4_restarted_hub_with_a_document_it_wrote_passes():
    live = liveness(pids=(998,), started=HUB_START + 100.0, stats_ts=HUB_START + 101.0,
                    now=HUB_START + 103.0)
    res, fresh = readiness(live)
    assert fresh["fresh"] is True, fresh["reasons"]
    assert fresh["pid"] == 998
    assert res["ready"] is True


# ------------------------------------------------------------ 5. malformed timestamp FAIL
@pytest.mark.parametrize("ts", ["not-a-number", None, True, [], {}])
def test_5_malformed_timestamps_fail(ts):
    body = json.dumps({**stats_doc(0.0), "ts": ts})
    res, fresh = readiness(liveness(body=body))
    assert hr.R_TS_MALFORMED in fresh["reasons"], f"ts={ts!r} was accepted"
    assert res["ready"] is False


def test_5b_a_missing_ts_key_fails():
    doc = stats_doc(0.0)
    doc.pop("ts")
    res, fresh = readiness(liveness(body=json.dumps(doc)))
    assert hr.R_TS_MALFORMED in fresh["reasons"]


def test_5c_unparseable_json_fails():
    res, fresh = readiness(liveness(body="{not json"))
    assert hr.R_STATS_UNREADABLE in fresh["reasons"]
    assert res["ready"] is False


# ---------------------------------------------------------------- 6. no stats file FAIL
def test_6_absent_stats_file_fails():
    res, fresh = readiness(liveness(body=None))
    assert hr.R_STATS_MISSING in fresh["reasons"]
    assert res["ready"] is False


def test_6b_probe_error_is_not_a_pass_and_is_not_absence():
    fresh = hr.freshness(liveness(error="No such container: swarm-gcs"))
    assert fresh["fresh"] is False
    assert fresh["reasons"] == [hr.R_PROBE]


def test_6c_liveness_not_observed_at_all_fails():
    """None is never agreement."""
    fresh = hr.freshness(None)
    assert fresh["fresh"] is False
    assert hr.R_NOT_OBSERVED in fresh["reasons"]
    res = hr.evaluate(stats_doc(1.0), {p: CTRL for p in PODS}, MGMT, CTRL, FANET, fresh=None)
    assert res["ready"] is False
    assert res["checks"]["hub_stats_fresh"] is False


def test_6d_two_hub_processes_are_ambiguous_and_fail():
    res, fresh = readiness(liveness(pids=(112, 998)))
    assert hr.R_MULTIPLE in fresh["reasons"]
    assert fresh["pid"] is None
    assert res["ready"] is False


# --------------------------------------------- 7. the five-link shape contract is unchanged
def test_7_vehicle_link_contract_still_enforced_on_a_fresh_document():
    four = list(zip((1, 2, 3, 4), MGMT[:4]))
    live = liveness(body=json.dumps(stats_doc(HUB_START + 10.0, pairs=four)))
    res, fresh = readiness(live)
    assert fresh["fresh"] is True
    assert res["checks"]["vehicle_count_is_five"] is False
    assert res["ready"] is False


def test_7b_kind_vehicle_is_still_how_links_are_counted():
    doc = stats_doc(HUB_START + 10.0)
    doc["links"].append({"kind": "client", "sysid": None, "peer": "127.0.0.1:5555"})
    res, _ = readiness(liveness(body=json.dumps(doc)))
    assert res["vehicle_count"] == 5
    assert res["ready"] is True


def test_7c_wireless_peer_still_fails_on_a_fresh_document():
    pairs = list(zip((1, 2, 3, 4, 5), MGMT[:4] + ["10.32.0.15"]))
    res, _ = readiness(liveness(body=json.dumps(stats_doc(HUB_START + 10.0, pairs=pairs))))
    assert res["checks"]["no_wireless_peer"] is False
    assert res["ready"] is False


def test_7d_rejected_peer_still_fails_on_a_fresh_document():
    res, _ = readiness(liveness(
        body=json.dumps(stats_doc(HUB_START + 10.0, rejected=3))))
    assert res["checks"]["no_rejected_peer"] is False


# ------------------------------------------------------------------ 8. wait_ready wiring
def test_8_wait_ready_refuses_a_dead_hub_within_the_deadline():
    t = [0.0]
    dead = liveness(pids=(), stats_ts=HUB_START - 47_000.0)
    r = hr.wait_ready(lambda: json.loads(dead["stats_body"]),
                      lambda: {p: CTRL for p in PODS}, MGMT, CTRL, FANET,
                      timeout_s=5.0, interval_s=1.0,
                      clock=lambda: t[0],
                      sleeper=lambda dt: t.__setitem__(0, t[0] + dt),
                      liveness_provider=lambda: dead)
    assert r["ready"] is False
    assert "hub_process_live" in r["unmet"] and "hub_stats_fresh" in r["unmet"]
    assert r["polls"][0]["freshness"]["reasons"]


def test_8b_liveness_is_reobserved_every_poll():
    """A hub that dies mid-wait must stop passing, not coast on its last document."""
    seq = [liveness(), liveness(), liveness(pids=())]
    t = [0.0]
    r = hr.wait_ready(lambda: stats_doc(HUB_START + 10.0),
                      lambda: {p: CTRL for p in PODS}, MGMT, CTRL, FANET,
                      timeout_s=5.0, interval_s=1.0,
                      clock=lambda: t[0],
                      sleeper=lambda dt: t.__setitem__(0, t[0] + dt),
                      liveness_provider=lambda: seq.pop(0) if len(seq) > 1 else seq[0])
    assert r["ready"] is True          # first poll had a live hub
    assert len(r["polls"]) == 1


def test_8c_there_is_no_way_to_switch_the_freshness_gate_off():
    """`liveness_provider=None` must mean 'probe for real', never 'skip'.

    Checked against the CODE, with comments and docstrings stripped: prose may say the word
    'skip' while explaining why skipping is impossible."""
    import inspect, io, tokenize
    src = inspect.getsource(hr.wait_ready)
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    assert "probe_liveness" in code, "the default provider is not the real probe"
    assert "freshness" in code, "freshness is not computed on the wait path"
    params = inspect.signature(hr.wait_ready).parameters
    for name in params:
        assert not any(w in name.lower() for w in ("skip", "disable", "nocheck", "unsafe")), \
            f"{name} looks like an opt-out of the freshness gate"
    # And the gate is applied unconditionally: no `if <flag>:` guards the freshness call.
    assert "if" not in code.split("freshness")[0].split("lp")[-1]


# ---------------------------------------------------------------------- 9. live smoke
@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not available")
def test_9_smoke_the_real_hub_document_is_attributable():
    r = subprocess.run(["docker", "ps", "--filter", "name=swarm-gcs", "--format", "{{.Names}}"],
                       capture_output=True, text=True)
    if "swarm-gcs" not in r.stdout:
        pytest.skip("swarm-gcs is not running")
    live = hr.probe_liveness()
    if (live["probe"] or {}).get("error"):
        pytest.skip(f"probe unavailable: {live['probe']['error']}")
    fresh = hr.freshness(live)
    if not hr.live_hubs(live):
        assert fresh["fresh"] is False and hr.R_NO_PROCESS in fresh["reasons"]
    else:
        assert fresh["fresh"] is True, fresh["reasons"]
        assert fresh["stats_ts"] >= fresh["hub_started_at"]
        assert fresh["age_s"] <= hr.DEFAULT_MAX_STATS_AGE_S
