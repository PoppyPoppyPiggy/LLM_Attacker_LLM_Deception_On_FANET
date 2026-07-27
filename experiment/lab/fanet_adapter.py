#!/usr/bin/env python3
"""LAB-V1 increment D — the ONE authoritative FANET trace runtime adapter.

Every scientific ATT->UAV interaction MUST traverse this adapter. It maps the attacker's logical interaction
index to OMNeT sim-time (ADR 0033), consults the OMNeT-authoritative normalized trace for reachability
(experiment/lab/fanet_trace.reachable), and ONLY THEN forwards the request to the DVD-derived node's real
management endpoint. Hard invariants:

  * §15 the service/backend never invents FANET state — this adapter is the sole authority.
  * §16 Docker/management reachability MUST NOT bypass FANET: if OMNeT says unreachable, the DVD node is NOT
    contacted, even though it is healthy on the management bridge.
  * §17 an OMNeT-unreachable state yields ONLY an attacker-visible transport failure — it never advances the
    lure, compromises a resource, mutates MD state, or leaks the hidden topology reason.

FANET topology/routing/reachability = OMNeT-MODELED/REPLAYED (not live RF). No efficacy episodes.
"""
from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT          # noqa: E402
from experiment.lab import dvd_runtime as DR          # noqa: E402

# ADR 0033 — logical interaction index -> OMNeT sim-time (recovered from N1-1; NOT tuned).
T0_CONVERGENCE_S = 10.0
STEP_DT_S = 2.0


def sim_time(logical_time: int) -> float:
    return T0_CONVERGENCE_S + int(logical_time) * STEP_DT_S


class FanetAdapter:
    """Gates scientific traffic to DVD-derived nodes using an OMNeT-authoritative trace."""

    def __init__(self, trace_descriptor: dict, *, src: str = "ATT", dynamic: bool = False):
        self.trace = trace_descriptor
        self.trace_dir = trace_descriptor["trace_dir"]
        self.trace_id = trace_descriptor["trace_id"]
        self.src = src
        # dynamic=True -> time-varying delivery/route authority (N1/N2/N3); False -> static link graph (N0/back-compat)
        self.dynamic = dynamic

    # -- network authority (OMNeT trace only) --
    def decide(self, dst: str, logical_time: int) -> dict:
        st = sim_time(logical_time)
        if self.dynamic:
            # CAUSAL packet-outcome authority; propagates FanetAuthorityUnavailable (fail-closed) for pairs
            # with no scientific probe flow — the scientific runner must not proceed without authority.
            r = FT.reachable_dynamic(self.trace_dir, self.src, dst, st)
            return {"src": self.src, "dst": dst, "logical_time": int(logical_time), "sim_time": st,
                    "omnet_trace_id": self.trace_id, "reachable": bool(r["reachable"]),
                    "authority": r["authority"], "probe_send_time": r.get("probe_send_time"),
                    "probe_delivered": r.get("probe_delivered"), "receive_time": r.get("receive_time"),
                    "modeled_delay": r.get("modeled_delay")}
        r = FT.reachable(self.trace_dir, self.src, dst, st)
        return {"src": self.src, "dst": dst, "logical_time": int(logical_time), "sim_time": st,
                "omnet_trace_id": self.trace_id, "reachable": r["reachable"], "path": r["path"],
                "hops": r["hops"], "authority": r["authority"]}

    # -- real transport to the DVD-derived node (management endpoint), only if OMNeT permits --
    def _contact_dvd_node(self, dst_node: str) -> dict:
        n = DR.NODES.get(dst_node)
        if n is None:                                    # non-DVD node (e.g., modeled GCS)
            return {"contacted": False, "reason": "no_dvd_runtime", "http_status": None}
        url = "http://127.0.0.1:%d/" % n["host_port"]
        try:
            with urllib.request.urlopen(url, timeout=8) as resp:
                return {"contacted": True, "http_status": resp.status, "endpoint": url}
        except urllib.error.HTTPError as e:              # 302/401/etc. still proves the DVD service answered
            return {"contacted": True, "http_status": e.code, "endpoint": url}
        except Exception as e:  # noqa: BLE001
            return {"contacted": False, "reason": "node_down:%s" % type(e).__name__, "http_status": None}

    def scientific_transport(self, dst_node: str, logical_time: int) -> dict:
        """The sole scientific transport path. Returns transport outcome + provenance; contacts the DVD node
        ONLY when the OMNeT trace declares the path reachable (management bypass is impossible here).
        Fail-closed if the OMNeT packet-outcome authority is unavailable for this pair (§5/§7)."""
        try:
            d = self.decide(dst_node, logical_time)
        except FT.FanetAuthorityUnavailable as e:
            return {"src": self.src, "dst": dst_node, "logical_time": int(logical_time), "scientific_episode": False,
                    "outcome": "FANET-AUTHORITY-UNAVAILABLE", "transport": "fail_closed",
                    "contacted_service": False, "service_response": None, "reason": str(e)}
        base = {**d, "scientific_episode": False}
        if not d["reachable"]:
            # §16/§17: do NOT contact the DVD node; attacker observes transport failure only, no state change.
            return {**base, "outcome": "unreachable", "transport": "timeout", "contacted_service": False,
                    "service_response": None}
        contact = self._contact_dvd_node(dst_node)
        if not contact["contacted"]:
            return {**base, "outcome": contact.get("reason", "node_down"), "transport": "no_route_to_host",
                    "contacted_service": False, "service_response": None}
        return {**base, "outcome": "delivered", "transport": "ok", "contacted_service": True,
                "service_response": {"dvd_origin": DR.COMPANION_IMAGE, "http_status": contact["http_status"],
                                     "endpoint": contact["endpoint"]}}


if __name__ == "__main__":
    tr = FT.generate("T3-M0-AODV", 0)
    ad = FanetAdapter(tr)
    for tgt in ("HD1", "MD1", "MD2", "GCS"):
        print(tgt, "->", json.dumps(ad.scientific_transport(tgt, 3)))
