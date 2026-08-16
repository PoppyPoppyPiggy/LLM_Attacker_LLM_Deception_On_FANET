"""Hub readiness judging, without Docker, a hub or a network.

The nine cases §3 asks for. Every one of them injects its snapshots and its clock, so the
timeout case costs no wall time and the convergence case is deterministic rather than lucky.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import a1_hub_readiness as hr           # noqa: E402

MGMT = ["10.31.100.11", "10.31.100.12", "10.31.100.13", "10.31.100.14", "10.31.100.15"]
CTRL = "10.31.100.2:14551"
FANET = "10.32.0."
PODS = ("md1", "md2", "md3", "md4", "hd1")


def routers(endpoint: str = CTRL, n: int = 5) -> dict[str, str]:
    return {p: endpoint for p in PODS[:n]}


def snap(pairs, rejected: int = 0) -> dict:
    """A hub stats document in the shape `gcs_trusted_hub.py stats` really emits."""
    return {"links": [{"kind": "vehicle", "sysid": s, "peer": f"{ip}:4{i:04d}"}
                      for i, (s, ip) in enumerate(pairs)],
            "allowed_ips": MGMT + ["127.0.0.1", "::1"], "rejected_total": rejected}


def five():
    return list(zip((1, 2, 3, 4, 5), MGMT))


class Clock:
    """Monotonic, advanced only by the sleeper — no real time passes in these tests."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


def healthy_liveness(snapshot_ts: float = 2000.0) -> dict:
    """A running hub whose stats document it plainly wrote. D1-R2 made liveness part of
    readiness, so these SHAPE tests supply a healthy writer and keep testing the shape."""
    return {"container": "swarm-gcs", "probe": {"command": [], "error": None},
            "processes": [{"pid": 112, "state": "S", "comm": "python3",
                           "started_at": snapshot_ts - 60.0,
                           "cmdline": f"python3 {hr.HUB_SCRIPT} 14551"}],
            "now": snapshot_ts + 1.0, "stats_mtime": snapshot_ts,
            "stats_body": '{"ts": %f}' % snapshot_ts}


def wait(sequence, routers_fn=None, timeout_s=10.0, interval_s=1.0, liveness=None):
    seq = list(sequence)
    clock = Clock()

    def provider():
        return seq.pop(0) if len(seq) > 1 else seq[0]

    return hr.wait_ready(provider, routers_fn or routers, MGMT, CTRL, FANET,
                         timeout_s=timeout_s, interval_s=interval_s,
                         clock=clock, sleeper=clock.sleep,
                         liveness_provider=liveness or healthy_liveness)


# ---- 1. ready on the first snapshot ---------------------------------------------------------

def test_first_snapshot_already_five_passes_immediately():
    r = wait([snap(five())])
    assert r["ready"] is True
    assert len(r["polls"]) == 1
    assert r["elapsed_s"] == 0.0
    assert all(r["final"]["checks"].values())


# ---- 2. 0 -> 2 -> 5 converges ---------------------------------------------------------------

def test_delayed_convergence_zero_two_five_passes():
    r = wait([snap([]), snap(five()[:2]), snap(five())])
    assert r["ready"] is True
    assert [p["vehicle_count"] for p in r["polls"]] == [0, 2, 5]
    # The intermediate states were observed and kept, not smoothed away.
    assert r["polls"][0]["ready"] is False and r["polls"][1]["ready"] is False
    assert r["polls"][-1]["sysids"] == [1, 2, 3, 4, 5]
    assert r["elapsed_s"] == pytest.approx(2.0)


# ---- 3. five vehicles but a duplicated sysid ------------------------------------------------

def test_duplicate_sysid_fails():
    pairs = [(1, MGMT[0]), (1, MGMT[1]), (3, MGMT[2]), (4, MGMT[3]), (5, MGMT[4])]
    r = wait([snap(pairs)], timeout_s=2.0)
    assert r["ready"] is False
    assert "sysids_exactly_expected" in r["unmet"]
    assert "no_duplicate_connection" in r["unmet"]


# ---- 4. a wireless peer is present ----------------------------------------------------------

def test_wireless_peer_fails():
    pairs = list(zip((1, 2, 3, 4, 5), MGMT[:4] + ["10.32.0.23"]))
    r = wait([snap(pairs)], timeout_s=2.0)
    assert r["ready"] is False
    assert "no_wireless_peer" in r["unmet"]
    assert "peers_all_management" in r["unmet"]


# ---- 5. an address outside the management allowlist ------------------------------------------

def test_peer_outside_management_allowlist_fails():
    pairs = list(zip((1, 2, 3, 4, 5), MGMT[:4] + ["10.31.100.99"]))
    r = wait([snap(pairs)], timeout_s=2.0)
    assert r["ready"] is False
    assert "peers_all_management" in r["unmet"]
    # Not on the allowlist, but not wireless either: the two are reported apart.
    assert "no_wireless_peer" not in r["unmet"]


# ---- 6. stuck at four until the deadline ------------------------------------------------------

def test_four_vehicles_times_out():
    r = wait([snap(five()[:4])], timeout_s=5.0, interval_s=1.0)
    assert r["ready"] is False
    assert "vehicle_count_is_five" in r["unmet"]
    assert r["elapsed_s"] >= 5.0
    assert len(r["polls"]) == 6          # t=0..5, then the deadline is reached


# ---- 7. a rejected peer -----------------------------------------------------------------------

def test_rejected_peer_fails():
    r = wait([snap(five(), rejected=3)], timeout_s=2.0)
    assert r["ready"] is False
    assert "no_rejected_peer" in r["unmet"]


# ---- 8. the same companion connected twice -----------------------------------------------------

def test_duplicate_connection_fails():
    pairs = [(1, MGMT[0]), (2, MGMT[0]), (3, MGMT[2]), (4, MGMT[3]), (5, MGMT[4])]
    r = wait([snap(pairs)], timeout_s=2.0)
    assert r["ready"] is False
    assert "no_duplicate_connection" in r["unmet"]


# ---- 9. the timeline itself is recorded ---------------------------------------------------------

def test_timeline_records_monotonic_elapsed_and_every_snapshot():
    r = wait([snap([]), snap(five()[:3]), snap(five()[:4])], timeout_s=4.0, interval_s=1.0)
    assert r["ready"] is False
    el = [p["elapsed_s"] for p in r["polls"]]
    assert el == sorted(el) and el[0] == 0.0            # monotonic, starts at zero
    assert len(r["polls"]) == 5
    assert [p["vehicle_count"] for p in r["polls"]] == [0, 3, 4, 4, 4]
    for p in r["polls"]:
        assert set(p) >= {"poll", "wall", "elapsed_s", "vehicle_count", "sysids",
                          "peer_ips", "rejected_total", "checks", "ready"}


# ---- the shape bug that started this ------------------------------------------------------------

def test_links_shape_is_read_not_a_missing_vehicles_key():
    """The regression itself: a real stats document has `links`, never `vehicles`."""
    s = snap(five())
    assert "vehicles" not in s
    assert len(hr.vehicles(s)) == 5
    # and a pre-filtered list is still understood
    assert len(hr.vehicles({"vehicles": s["links"]})) == 5


def test_client_links_are_not_counted_as_vehicles():
    s = snap(five())
    s["links"].append({"kind": "client", "sysid": None, "peer": "127.0.0.1:50000"})
    assert len(hr.vehicles(s)) == 5


def test_router_endpoint_contract_is_enforced():
    r = wait([snap(five())], routers_fn=lambda: routers("10.32.0.10:14551"), timeout_s=2.0)
    assert r["ready"] is False
    assert "routers_on_control_endpoint" in r["unmet"]
    r2 = wait([snap(five())], routers_fn=lambda: routers(CTRL, n=4), timeout_s=2.0)
    assert r2["ready"] is False
    assert "routers_on_control_endpoint" in r2["unmet"]
