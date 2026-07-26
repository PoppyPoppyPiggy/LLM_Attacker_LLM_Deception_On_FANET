#!/usr/bin/env python3
"""N3.4 — ATT-side bounded UDP client for the executable-compromise cyber service.

Same bounded discipline as the N3 client (only a registered action family may leave ATT; real UDP; a
stopped target times out), extended by the single N3.4 action `access_protected_resource` that carries an
OBSERVED synthetic capability back to the service. The validator (attacker/n3_4_attacker.py) remains the
security boundary; the client sends no arbitrary destination/command. NEW N3.4 module (frozen N3 client
untouched)."""
from __future__ import annotations

import json
import socket
import time

ALLOWED_ACTIONS = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")


class N34ServiceClient:
    def __init__(self, endpoints, timeout_ms=1000):
        self.endpoints = dict(endpoints)             # node_id -> (host, port)
        self.timeout_s = timeout_ms / 1000.0

    def execute(self, action, target, params=None, request_id=None):
        request_id = request_id or ("rq-%d" % time.monotonic_ns())
        base = {"action_type": action, "target_visible_id": target, "request_id": request_id, "actor_id": "ATT"}
        if action not in ALLOWED_ACTIONS:
            return {**base, "status": "rejected", "reason": "action_not_in_bounded_family",
                    "responder_id": None, "structured_observation": None}
        ep = self.endpoints.get(target)
        if ep is None:
            return {**base, "status": "target_unknown", "reason": "no_endpoint", "responder_id": None,
                    "structured_observation": None}
        host, port = ep
        req = json.dumps({"action": action, "params": params or {}, "request_id": request_id}).encode()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(self.timeout_s)
        t0 = time.monotonic()
        try:
            s.sendto(req, (host, port))
            data, _ = s.recvfrom(65535)
        except socket.timeout:
            return {**base, "status": "timeout", "reason": "response_timeout", "responder_id": None,
                    "structured_observation": None, "latency_ms": round((time.monotonic() - t0) * 1000, 3)}
        except OSError as e:
            return {**base, "status": "network_unavailable", "reason": str(e), "responder_id": None,
                    "structured_observation": None}
        finally:
            s.close()
        try:
            resp = json.loads(data.decode())
        except Exception:  # noqa: BLE001
            return {**base, "status": "malformed_response", "responder_id": None, "structured_observation": None}
        return {**base, "status": resp.get("status"), "reason": (resp.get("payload") or {}).get("reason"),
                "responder_id": resp.get("responder_id"),
                "structured_observation": resp.get("payload"),          # natural payload ONLY (no evaluator event)
                "bytes_received": len(data), "latency_ms": round((time.monotonic() - t0) * 1000, 3)}
