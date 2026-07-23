#!/usr/bin/env python3
"""N2-9 — deterministic defender knowledge retrieval (pre-LLM; no embeddings / no ANN / no network).

Loads the versioned committed corpus (dvd/runtime/defender_corpus/), validates it (schema + per-entry
hash + manifest corpus hash + prohibited-disclosure scan + duplicate-id rejection) and FAILS CLOSED on
any integrity violation. Retrieval is a pure function of (query, corpus, policy): hard filters remove
inapplicable entries BEFORE a transparent weighted score ranks the survivors, with a fixed
tie-break and a bounded result. All weights live in dvd/runtime/defender_retrieval_policy.json.

This layer NEVER mutates ATT evidence/belief/decision or the Honeydrone state, and never exposes
evaluator-only truth. Results are evaluator-side.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

RESULT_SCHEMA_VERSION = "1.0"
# structural ground-truth KEYS that must never appear as data keys in a corpus entry
_FORBIDDEN_KEYS = frozenset({"is_honeytoken", "_evaluator", "ground_truth_role", "node_type", "target_scope"})
# real-secret markers that must never appear in any entry string value
_SECRET_MARKERS = ("password", "api_key", "-----begin", "bearer ", "secret_key")
_REQUIRED_QUERY_FIELDS = ("query_id", "target_visible_id", "action_type", "surface_id",
                          "current_deception_phase", "focus_artifact_state", "focus_value_class",
                          "network_observation_class", "interaction_context", "action_supported",
                          "max_results")


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def policy_hash(policy):
    return _hash(policy)


def _scan_disclosure(obj):
    """Reject an entry that carries actual ground-truth (a forbidden KEY) or a real-secret marker in a
    string value. Naming a forbidden field inside prohibited_disclosures/content (guidance) is allowed."""
    bad = []
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in _FORBIDDEN_KEYS:
                    bad.append("forbidden_key:%s" % k)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            low = o.lower()
            for m in _SECRET_MARKERS:
                if m in low:
                    bad.append("secret_marker:%s" % m.strip())
    walk(obj)
    return bad


class Corpus:
    def __init__(self, version, corpus_hash, entries, manifest):
        self.version = version
        self.hash = corpus_hash
        self.entries = entries              # dict entry_id -> entry
        self.entry_hashes = {eid: _hash(e) for eid, e in entries.items()}
        self.manifest = manifest


def load_corpus(root, schema=None):
    """Load + validate the corpus. FAILS CLOSED (raises ValueError) on any integrity violation."""
    root = pathlib.Path(root)
    manifest = json.loads((root / "corpus_manifest.json").read_text())
    entries, seen = {}, set()
    for p in sorted((root / "entries").glob("*.json")):
        ent = json.loads(p.read_text())
        eid = ent["entry_id"]
        if eid in seen:
            raise ValueError("duplicate entry_id: %s" % eid)
        seen.add(eid)
        if schema is not None and jsonschema is not None:
            jsonschema.validate(ent, schema)          # schema-invalid entry -> fail closed
        d = _scan_disclosure(ent)
        if d:
            raise ValueError("prohibited disclosure in %s: %s" % (eid, d))
        entries[eid] = ent
    # per-entry hash must match the manifest (tamper detection -> fail closed)
    for eid, ent in entries.items():
        want = manifest["entry_hashes"].get(eid)
        got = _hash(ent)
        if want != got:
            raise ValueError("entry_hash mismatch for %s (manifest %s != actual %s)" % (eid, want, got))
    if set(entries) != set(manifest["entry_hashes"]):
        raise ValueError("corpus entry set != manifest entry set")
    corpus_hash = _hash({eid: _hash(ent) for eid, ent in sorted(entries.items())})
    if corpus_hash != manifest["corpus_hash"]:
        raise ValueError("corpus_hash mismatch (manifest %s != actual %s)" % (manifest["corpus_hash"], corpus_hash))
    return Corpus(manifest["corpus_version"], corpus_hash, entries, manifest)


def _matches_list(value, allowed):
    return "*" in allowed or value in allowed


class Retriever:
    def __init__(self, corpus, policy):
        self.corpus = corpus
        self.policy = policy
        self.policy_hash = policy_hash(policy)
        self.cap = policy["hard_result_cap"]

    def _hard_filter(self, ent, q):
        codes = []
        if ent["status"] != self.policy["hard_exclusion_rules"]["status_must_be"]:
            return ["status_%s" % ent["status"]]
        if not _matches_list(q["action_type"], ent["applicable_action_types"]):
            codes.append("action_type_incompatible")
        if not _matches_list(q["surface_id"], ent["surface_ids"]):
            codes.append("surface_unsupported")
        if not _matches_list(q["current_deception_phase"], ent["interaction_phase"]):
            codes.append("phase_incompatible")
        for f, allowed in ent["required_state"].items():
            if q.get(f) not in allowed:
                codes.append("required_state_unmet:%s" % f)
        for f, vals in ent["forbidden_state"].items():
            if q.get(f) in vals:
                codes.append("forbidden_state_active:%s" % f)
        return codes

    def _score(self, ent, q):
        w = self.policy
        comp, matched, reasons = {}, [], []
        wild = "*" in ent["applicable_action_types"]
        comp["action_type_match"] = w["action_type_weights"]["wildcard" if wild else "exact"]
        matched.append("action_type"); reasons.append("action_%s" % ("wildcard" if wild else "exact"))
        nconstr = len(ent["required_state"])
        comp["state_match"] = w["state_match_weights"]["per_required_constraint"] * nconstr
        if nconstr:
            matched.append("required_state")
            reasons += ["state_met:%s=%s" % (f, q.get(f)) for f in ent["required_state"]]
        swild = "*" in ent["surface_ids"]
        comp["surface_match"] = w["surface_match_weights"]["wildcard" if swild else "exact"]
        if not swild:
            matched.append("surface")
        pwild = "*" in ent["interaction_phase"]
        comp["phase_match"] = w["phase_match_weights"]["wildcard" if pwild else "exact"]
        if not pwild:
            matched.append("phase")
        fam_hit = ent["knowledge_family"] in (q.get("requested_knowledge_families") or [])
        comp["knowledge_family_match"] = w["knowledge_family_match_weight"]["requested_hit"] if fam_hit else 0.0
        if fam_hit:
            matched.append("knowledge_family"); reasons.append("family_requested:%s" % ent["knowledge_family"])
        comp["priority_component"] = w["priority_weight"]["per_priority_point"] * ent["priority"]
        score = round(sum(comp.values()), 6)
        return score, comp, matched, reasons

    def retrieve(self, q, created_at=None):
        def result(status, reason=None, selected=None, excluded=None, cand=0):
            return {"schema_version": RESULT_SCHEMA_VERSION, "query_id": q.get("query_id", "?"),
                    "status": status, "reason": reason, "corpus_version": self.corpus.version,
                    "corpus_hash": self.corpus.hash, "retrieval_policy_version": self.policy["policy_version"],
                    "retrieval_policy_hash": self.policy_hash, "candidate_count": cand,
                    "selected_entries": selected or [], "excluded_entries": excluded or [],
                    "created_at": created_at}
        missing = [f for f in _REQUIRED_QUERY_FIELDS if f not in q]
        if missing:
            return result("rejected", "missing_required_query_field:%s" % ",".join(missing))
        if q["max_results"] > self.cap:
            return result("rejected", "max_results_over_hard_cap:%d>%d" % (q["max_results"], self.cap))

        cands, excluded = [], []
        for eid in sorted(self.corpus.entries):
            ent = self.corpus.entries[eid]
            codes = self._hard_filter(ent, q)
            if codes:
                excluded.append({"entry_id": eid, "reason_codes": codes})
                continue
            score, comp, matched, reasons = self._score(ent, q)
            cands.append({"entry_id": eid, "score": score, "priority": ent["priority"],
                          "matched_fields": matched, "reason_codes": reasons,
                          "ranking_components": comp, "entry_hash": self.corpus.entry_hashes[eid]})
        # deterministic tie-break: score desc, priority desc, matched-field-count desc, entry_id asc
        cands.sort(key=lambda c: (-c["score"], -c["priority"], -len(c["matched_fields"]), c["entry_id"]))
        top = cands[:q["max_results"]]
        selected = [{"entry_id": c["entry_id"], "rank": i + 1, "score": c["score"],
                     "matched_fields": c["matched_fields"], "reason_codes": c["reason_codes"],
                     "ranking_components": c["ranking_components"], "entry_hash": c["entry_hash"]}
                    for i, c in enumerate(top)]
        # entries beyond the bound are recorded as excluded (bounded_by_max_results)
        for c in cands[q["max_results"]:]:
            excluded.append({"entry_id": c["entry_id"], "reason_codes": ["bounded_by_max_results"]})
        status = "success" if selected else "empty"
        return result(status, None if selected else "no_applicable_entry", selected, excluded, len(cands))
