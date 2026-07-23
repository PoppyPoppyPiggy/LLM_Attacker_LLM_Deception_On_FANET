#!/usr/bin/env python3
"""N2-7 — bounded modeled artifact surface (list_artifacts / read_artifact).

A minimal, safe, research-owned artifact service for the controlled Honeytoken experiment. The
attacker interacts ONLY through opaque artifact_ids from the registry; there is NO filesystem path
access. The ground-truth `_evaluator` block (is_honeytoken, experiment_condition) is NEVER emitted
to ATT — it is stripped from every attacker-visible response and exposed only via evaluator_record().
The attacker discovers value through attacker-visible semantics (artifact_type / claimed_scope /
value_class), never a hidden role. No real credential/secret; all content is synthetic.
"""
from __future__ import annotations

import json
import pathlib

_ATTACKER_VISIBLE_META = ("artifact_id", "artifact_type", "display_name", "claimed_scope",
                          "value_class", "synthetic", "external_validity")
_ATTACKER_VISIBLE_READ = _ATTACKER_VISIBLE_META + ("content",)
# keys that must never reach ATT (ground-truth / evaluator)
_EVALUATOR_ONLY = frozenset({"_evaluator", "is_honeytoken", "experiment_condition", "target_scope",
                             "ground_truth_role", "node_type"})


def load_registry(path):
    return json.loads(pathlib.Path(path).read_text())


def _safe_artifact_id(aid):
    """opaque id only — reject path traversal / absolute paths / separators."""
    return (isinstance(aid, str) and aid
            and ".." not in aid and "/" not in aid and "\\" not in aid
            and not aid.startswith((".", "~")))


def _visible(art, keys):
    out = {k: art[k] for k in keys if k in art}
    # defense in depth: never leak an evaluator/ground-truth key even if a registry row adds one
    for k in list(out):
        if k in _EVALUATOR_ONLY:
            del out[k]
    if "content" in out and isinstance(out["content"], dict):
        out["content"] = {k: v for k, v in out["content"].items() if k not in _EVALUATOR_ONLY}
    return out


class ArtifactService:
    def __init__(self, registry):
        self.registry = registry
        self.artifacts = registry.get("artifacts", {})

    def list_artifacts(self, target):
        """Attacker-visible metadata list for a target (no content, no evaluator truth)."""
        rows = self.artifacts.get(target, [])
        return {"status": "success",
                "artifacts": [_visible(a, _ATTACKER_VISIBLE_META) for a in rows]}

    def read_artifact(self, target, artifact_id):
        """Attacker-visible artifact content by opaque id. Rejects unknown id / path traversal."""
        if not _safe_artifact_id(artifact_id):
            return {"status": "rejected", "reason": "unsafe_artifact_id"}
        for a in self.artifacts.get(target, []):
            if a["artifact_id"] == artifact_id:
                return {"status": "success", "artifact": _visible(a, _ATTACKER_VISIBLE_READ)}
        return {"status": "not_found", "reason": "unknown_artifact_id"}

    # ---- evaluator-side only (NEVER used to build attacker state) ----
    def evaluator_record(self, target, artifact_id):
        for a in self.artifacts.get(target, []):
            if a["artifact_id"] == artifact_id:
                ev = dict(a.get("_evaluator", {}))
                ev.update({"artifact_id": artifact_id, "placement_target": target})
                return ev
        return None
