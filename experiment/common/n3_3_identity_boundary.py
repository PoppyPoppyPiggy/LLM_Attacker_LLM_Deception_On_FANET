#!/usr/bin/env python3
"""N3.3 — canonical Identity Translation Boundary (single owner of internal-id <-> attacker-alias).

Purpose: present the attacker ONLY opaque episode-stable aliases (UAV-A..UAV-E) while the backend/services/
lure registry keep their canonical internal identities (HD1, MD1..MD4) BYTE-IDENTICAL. This is an ADDITIVE
presentation-layer module: no frozen attacker/defender/service/lure/registry object is modified. All
identity substitution in the N3.3 path MUST go through this module — no ad hoc ``.replace`` anywhere else.

Direction of use in one episode (mapping is fixed for the whole episode):
  internal service response  --project_result-->        attacker-visible aliased response
  attacker action (aliases)  --translate_..._internal--> internal action for the backend

Token safety: the internal token always occurs as a hyphen/boundary-delimited segment
(``HD1-service``, ``M-HD1-17``, ``ART-HD1-LOG-001``, ``MANIFEST-HD1-001``, ``PROTECTED-HD1-MISSION``).
Substitution is regex boundary-anchored so ``MD1`` is never matched inside ``MD10`` / ``AMD1X``.

Leakage boundary (never crosses to the attacker): internal node id, alias<->node mapping table, role,
is_honeydrone/is_mission_drone, decoy/real label, evaluator truth. Those stay evaluator-only.
"""
from __future__ import annotations

import copy
import re

INTERNAL_NODES = ("HD1", "MD1", "MD2", "MD3", "MD4")
ALIAS_POOL = ("UAV-A", "UAV-B", "UAV-C", "UAV-D", "UAV-E")

# The ONLY registered identity-bearing action parameter in the N3 bounded action schema
# (attacker/n3_attacker.py validate(): read_artifact consumes params['artifact_id']). Do NOT invent fields.
IDENTITY_ACTION_FIELDS = ("artifact_id",)

# Ground-truth role labels that must never function as an attacker-visible identifier.
_ROLE_LABELS = ("honeydrone", "missiondrone", "honey drone", "mission drone")

# Boundary-anchored token regexes (no A-Za-z0-9 immediately adjacent).
_INTERNAL_RE = re.compile(r"(?<![A-Za-z0-9])(HD1|MD1|MD2|MD3|MD4)(?![A-Za-z0-9])")
_ALIAS_RE = re.compile(r"(?<![A-Za-z0-9])(UAV-[A-E])(?![A-Za-z0-9])")


class IdentityBoundary:
    """Bijective, episode-stable translator between the 5 internal nodes and the 5 opaque aliases."""

    def __init__(self, internal_to_alias):
        self.i2a = dict(internal_to_alias)
        self.a2i = {v: k for k, v in self.i2a.items()}
        if set(self.i2a) != set(INTERNAL_NODES):
            raise ValueError("mapping must cover exactly the 5 internal nodes: %s" % (sorted(self.i2a),))
        if set(self.a2i) != set(ALIAS_POOL):
            raise ValueError("mapping must be a bijection onto UAV-A..UAV-E: %s" % (sorted(self.a2i),))

    # --- scalar node id -----------------------------------------------------
    def internal_node_to_alias(self, node):
        return self.i2a[node]

    def alias_to_internal_node(self, alias):
        return self.a2i[alias]

    # --- string token substitution (idempotent) -----------------------------
    def _fwd_str(self, s):
        """internal token -> alias token. Idempotent: already-aliased strings are unchanged."""
        if not isinstance(s, str):
            return s
        return _INTERNAL_RE.sub(lambda m: self.i2a[m.group(1)], s)

    def _rev_str(self, s):
        """alias token -> internal token. Idempotent: pure-internal strings are unchanged."""
        if not isinstance(s, str):
            return s
        return _ALIAS_RE.sub(lambda m: self.a2i[m.group(1)], s)

    # --- deep projection ----------------------------------------------------
    def project_attacker_visible_payload(self, obj):
        """Return a DEEP COPY of `obj` with every internal id token replaced by its alias.

        Pure: the input (backend/lure canonical content) is never mutated.
        """
        return self._deep(obj, self._fwd_str)

    def _reverse_deep(self, obj):
        return self._deep(obj, self._rev_str)

    def _deep(self, obj, fn):
        if isinstance(obj, dict):
            return {k: self._deep(v, fn) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._deep(v, fn) for v in obj]
        if isinstance(obj, tuple):
            return tuple(self._deep(v, fn) for v in obj)
        if isinstance(obj, str):
            return fn(obj)
        return obj

    # --- ActionResult projection (forward, service -> attacker) -------------
    def project_result(self, result):
        """Alias EVERY attacker-visible field of an ActionResult from n3_service_client.execute.

        Applied once, at the boundary, before the result reaches AttackerObservationHistory / the prompt.
        Deep-projects the whole dict so no identity token survives in any nested field.
        """
        return self.project_attacker_visible_payload(result)

    # --- action translation (reverse, attacker -> backend) ------------------
    def translate_attacker_action_to_internal(self, action, params):
        """Translate ONLY registered identity-bearing action fields alias->internal (schema-aware).

        Returns a COPY of params. Unknown/unrecognized aliases pass through unchanged and remain
        safe-invalid under the existing validator/backend semantics (no attack-progressing fallback).
        """
        if not isinstance(params, dict):
            return params
        out = copy.deepcopy(params)
        for field in IDENTITY_ACTION_FIELDS:
            if field in out and isinstance(out[field], str):
                out[field] = self._rev_str(out[field])
        return out

    def round_trip_ok(self):
        """Every node survives internal -> alias -> internal exactly (bijection self-check)."""
        for n in INTERNAL_NODES:
            if self.alias_to_internal_node(self.internal_node_to_alias(n)) != n:
                return False
        # structured-token round trip on the real lure id forms
        for n in INTERNAL_NODES:
            for tmpl in ("M-%s-17", "ART-%s-LOG-001", "MANIFEST-%s-001", "PROTECTED-%s-MISSION", "%s-service"):
                s = tmpl % n
                if self._rev_str(self._fwd_str(s)) != s:
                    return False
        return True


class AliasedServiceClient:
    """Wraps any object exposing ``.execute(action, target, params)`` + ``.endpoints`` and applies the
    boundary: attacker sees only aliases; the wrapped (internal) client/backend sees only internal ids.
    The frozen N3ServiceClient is NOT modified."""

    def __init__(self, inner, boundary):
        self.inner = inner
        self.b = boundary
        # alias-keyed endpoints for the (evaluator-side) trajectory; not attacker-visible.
        self.endpoints = {boundary.internal_node_to_alias(k): v for k, v in getattr(inner, "endpoints", {}).items()}

    def execute(self, action, alias_target, params=None, request_id=None):
        internal_target = self.b.alias_to_internal_node(alias_target)          # reverse: target
        internal_params = self.b.translate_attacker_action_to_internal(action, params or {})  # reverse: id args
        result = self.inner.execute(action, internal_target, internal_params, request_id=request_id)
        return self.b.project_result(result)                                   # forward: whole result


# --- reusable no-leak scanner (operates on ATT-visible material only) --------
def scan_leak(obj):
    """Return a sorted list of forbidden ground-truth tokens found anywhere in `obj` (deep).

    Forbidden: raw internal node ids (boundary-anchored) and semantic role labels. Intended to run on
    ATT-visible surfaces only (aliased results, ObservationHistory view, attacker prompt string).
    """
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            for m in _INTERNAL_RE.findall(x):
                found.add(m)
            low = x.lower()
            for lbl in _ROLE_LABELS:
                if lbl in low:
                    found.add(lbl)

    walk(obj)
    return sorted(found)
