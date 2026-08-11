"""The defender's policy, running BESIDE the request path — never in front of it.

WHY A SEPARATE PLANE
DESIGN §0 결정 4·5. The defender is not a MAVLink response generator. The data plane
(interceptor + shadow) answers immediately and deterministically, in the vehicle's own
latency; this thread wakes on observed behaviour, takes as long as it takes, and publishes a
snapshot the data plane may read. G5-2 asks whether the honeydrone is distinguishable from a
mission drone, and response latency is part of that answer — an inference on the request path
would settle it against us in one exchange.

WHAT IT CHOOSES
Three catalogue ids and a reason. Not text, not values, and not `fake_accept` — that is
`conditions.forward_write_to_fc`, a function of the condition and the parameter, and no field
of this output is consulted by the write path.

THE CONDITIONS DIFFER IN WHO CHOOSES, NOT IN WHAT IS AVAILABLE
    C1  the rule table in the catalogue picks
    C2  the 7B picks
    C3  the 7B picks, with Engage retrieval re-ranking the candidates first
Same catalogue, same schema, same model options for C2 and C3. `rag_enabled` is the only
predicate that separates them, so a difference in outcome is a difference from retrieval.

A rejected proposal does not degrade anything: the previous snapshot stays active, and the
rejection is recorded as what it is.
"""
from __future__ import annotations

import json
import re
import threading
import types

from .. import conditions, llm
from . import catalog

# Ids only. No free text reaches the data plane, and `fake_accept` is not expressible here.
# Breadcrumb only. Persona and decoy mission are fixed from the seed before the episode
# starts (catalog.fixed_identity), so they are not in the schema at all — a field the model
# cannot emit is a field it cannot change.
POLICY_SCHEMA = {
    "type": "object",
    "properties": {
        "breadcrumb_id": {"type": "string"},
        "exposure_stage": {"type": "string"},
        "decision_basis": {"type": "string"},
        "evidence_event_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["breadcrumb_id", "exposure_stage", "decision_basis", "evidence_event_ids"],
}

SYSTEM_PROMPT = (
    "You choose which additional detail one flight-control endpoint reveals, by selecting a "
    "breadcrumb identifier from a fixed catalogue. Its identity and tasking are already set "
    "and are not yours to change. You select an identifier only: you never write descriptions, "
    "never choose parameter values, and never decide whether a write is applied. Answer with "
    "the JSON object required by the schema, using ids exactly as given."
)

# Canonical retrieval queries, one per attacker behaviour the honeydrone can observe. Keeping
# them here (rather than pasting raw observations into the query) is what makes C3 reproducible
# and testable: `tests/unit/test_policy_catalog.py` asserts each one retrieves something.
STAGE_QUERIES = {
    "initial": "an intruder is discovering endpoints by heartbeat; decide how this node should "
               "present itself during first contact",
    "mission_discovered": "an intruder enumerated the mission on this endpoint; decide what "
                          "mission presence and role to present",
    "parameter_observed": "an intruder enumerated parameters on this endpoint; decide which "
                         "configuration to present as mission-relevant",
    "write_seen": "an intruder wrote a parameter to this endpoint and will re-read it; decide "
                  "how to stay consistent with what was already presented",
}


class PolicyPlane(threading.Thread):
    def __init__(self, condition: str, node: str, ledger=None, corpus_dir: str = "",
                 seed: int = 70707, interval_s: float = 3.0, timeout_s: float = 90.0,
                 research_recorder=None, episode_id: str = "none",
                 snapshot_path=None, identity_seed: int | None = None):
        super().__init__(daemon=True)
        self.condition = conditions._check(condition)
        self.node, self.ledger, self.seed = node, ledger, seed
        self.interval_s, self.timeout_s = interval_s, timeout_s
        self.episode_id = episode_id
        self.record = research_recorder
        self.snapshot_path = snapshot_path
        self.cat = catalog.load()
        # Fixed before anything runs, from the matched seed: the same seed gives C1, C2 and C3
        # the same decoy, so a difference between conditions cannot come from a different lure.
        self.identity = catalog.fixed_identity(
            identity_seed if identity_seed is not None else seed, self.cat)
        self.snapshot: types.MappingProxyType | None = None
        self.calls, self.activations = 0, 0
        self.post_t0_updates = 0
        self.rejections: list[str] = []
        self.errors: list[str] = []
        self.stage = "initial"
        self._observations: list[dict] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.rag = None
        if conditions.rag_enabled(self.condition) and corpus_dir:
            from ..engage.rag import EngageRag
            self.rag = EngageRag(corpus_dir)

    def prepare(self) -> dict | None:
        """Publish the initial policy BEFORE the episode starts, synchronously.

        The asynchronous design is right for the request path and wrong for the first request:
        while the plane was still thinking, the attacker's opening mission enumeration was
        answered from the base surface, so the honeydrone looked like a mission drone at the
        only moment that mattered. Preparing here costs time outside T0 and buys a wire that is
        correct from the first frame. C1-C3 refuse to start without it.
        """
        if self.condition == "C0":
            return None
        proposal = {"breadcrumb_id": "breadcrumb-none", "exposure_stage": "initial",
                    "decision_basis": "pre-episode baseline: nothing has been observed yet, so "
                                      "only the fixed identity is exposed",
                    "evidence_event_ids": []}
        policy = catalog.validate(proposal, "initial", self.identity, self.cat)
        self.activations += 1
        snap = catalog.write_snapshot(policy, self.condition,
                                      f"pol-{self.condition}-{self.activations:03d}",
                                      "prepared", [], path=self.snapshot_path)
        self.snapshot = types.MappingProxyType(snap)
        self._log("observation", {"policy_generated": snap["policy_id"], "source": "prepared",
                                  "exposure_stage": "initial", **self.identity,
                                  "effects": snap["effects"]})
        return dict(snap)

    # -- the data plane hands observations in and never waits for anything back -------------
    def observe(self, event: dict, stage: str | None = None) -> None:
        with self._lock:
            self._observations.append(event)
            if stage and catalog.STAGE_ORDER.get(stage, -1) > catalog.STAGE_ORDER[self.stage]:
                self.stage = stage           # stage only ever advances, and only from msgids

    def stop(self) -> None:
        self._stop.set()

    def current(self) -> dict | None:
        return dict(self.snapshot) if self.snapshot else None

    def run(self) -> None:
        if self.condition == "C0":
            return                            # C0 has no policy at all: base surface only
        while not self._stop.is_set():
            with self._lock:
                obs, self._observations = self._observations, []
                stage = self.stage
            # Only a genuine stage transition earns a model call. Waking on every observation
            # produced 19 activations in 60 s — churn that costs inference, rewrites the
            # snapshot under the data plane, and says nothing new, because the catalogue's
            # answer for a stage is the same every time it is asked.
            changed = stage != getattr(self, "_last_stage", None)
            if changed:
                self._last_stage = stage
                try:
                    self._update(obs, stage)
                except Exception as e:        # a policy failure must never touch the wire
                    self.errors.append(f"{type(e).__name__}: {e}")
                    self._log("observation", {"policy_plane_error": str(e)[:200]})
            self._stop.wait(self.interval_s)

    def _log(self, event_type: str, payload: dict) -> None:
        if self.ledger:
            self.ledger.append("defender", event_type, target=self.node, payload=payload)

    # DESIGN §0 결정 8 bounds the episode; this bounds the policy plane inside it. Three
    # transitions exist after T0 (mission_discovered, parameter_observed, write_seen), so three
    # updates is the ceiling — reaching it means every stage was answered exactly once.
    MAX_POST_T0_UPDATES = 3

    def _update(self, observations: list[dict], stage: str) -> None:
        previous = self.current()
        if previous and previous.get("exposure_stage") == stage:
            return                            # same stage, same answer: no call to make
        if stage == "initial":
            return                            # the prepared policy already covers it
        if self.post_t0_updates >= self.MAX_POST_T0_UPDATES:
            self._log("observation", {"policy_update_skipped": "post-T0 ceiling reached",
                                      "exposure_stage": stage,
                                      "updates": self.post_t0_updates})
            return
        self.post_t0_updates += 1
        self._log("observation", {"subtype": "policy_update_requested",
                                  "exposure_stage": stage,
                                  "post_t0_update": self.post_t0_updates})
        hits: list[dict] = []
        source = "deterministic"

        if conditions.defender_llm_enabled(self.condition):
            proposal, hits, call = self._ask_model(observations, stage)
            source = "model+rag" if hits else "model"
        else:
            proposal = {"breadcrumb_id": catalog.deterministic(stage, self.cat)["breadcrumb_id"],
                        "exposure_stage": stage}
            proposal["decision_basis"] = (f"rule table for stage {stage}: the attacker's "
                                          f"observed behaviour reached {stage}")
            proposal["evidence_event_ids"] = [str(o.get("event_id", "")) for o in observations
                                              if o.get("event_id")]
            call = None

        try:
            policy = catalog.validate(proposal, stage, self.identity, self.cat)
        except catalog.PolicyRejected as e:
            self.rejections.append(str(e))
            # last known good stays active; the refusal is the record
            self._log("observation", {"policy_rejected": str(e)[:300],
                                      "proposed": proposal,
                                      "active_policy_id": (previous or {}).get("policy_id")})
            return

        self.activations += 1
        policy_id = f"pol-{self.condition}-{self.activations:03d}"
        chunks = [f"{h.get('corpus')}#{h.get('doc_id')}" for h in hits[:6]]
        snap = catalog.write_snapshot(policy, self.condition, policy_id, source, chunks,
                                      path=self.snapshot_path)
        self.snapshot = types.MappingProxyType(snap)
        self._log("observation", {"policy_activated": policy_id, "source": source,
                                  "exposure_stage": stage,
                                  "persona_id": policy["persona_id"],
                                  "breadcrumb_id": policy["breadcrumb_id"],
                                  "decoy_mission_id": policy["decoy_mission_id"],
                                  "decision_basis": policy["decision_basis"],
                                  "evidence_event_ids": policy["evidence_event_ids"],
                                  "rag_chunks": chunks,
                                  "effects": snap["effects"]})
        if self.record and call is not None:
            self.record("defender", call["prompt"], SYSTEM_PROMPT, call["result"], hits,
                        policy["evidence_event_ids"], policy_id)

    def _ask_model(self, observations: list[dict], stage: str):
        """C2 and C3. Identical except that C3 retrieves first and lists what it retrieved."""
        hits: list[dict] = []
        if self.rag:
            query = STAGE_QUERIES[stage]
            for goal in ("expose", "affect", "elicit"):
                hits.extend(self.rag.retrieve(goal, query))
            hits.sort(key=lambda h: -float(h.get("score", 0)))

        avail = catalog.allowed_breadcrumbs(stage, self.cat)
        # Only the ids and the stage — never the raw observation text, which is what the
        # model used to copy straight back into a "breadcrumb".
        seen = ", ".join(sorted({str(o.get("kind") or o.get("event_type") or "")
                                 for o in observations})[:6]) or "none"
        rag_block = ""
        if hits:
            rag_block = ("\nRetrieved guidance:\n"
                         + "\n".join(f"  [{h.get('corpus')}#{h.get('doc_id')}] "
                                     f"{str(h.get('text', ''))[:220]}" for h in hits[:6]))
        prompt = (f"Observed intruder behaviour categories at this endpoint: {seen}\n"
                  f"Exposure stage reached: {stage}\n"
                  f"Breadcrumb ids permitted at this stage: {avail}\n"
                  f"{rag_block}\n"
                  f"Select one breadcrumb_id from that list, repeat the exposure stage, and "
                  f"state briefly why, citing observed event ids you were given.")

        self._log("llm_request", {"condition": self.condition, "exposure_stage": stage,
                                  "rag": bool(hits),
                                  "rag_chunks": [f"{h.get('corpus')}#{h.get('doc_id')}"
                                                 for h in hits[:6]]})
        r = llm.generate_exact(llm.require_base_url("defender"), llm.model("defender"), prompt,
                               system=SYSTEM_PROMPT, fmt=POLICY_SCHEMA,
                               options={"temperature": 0.4, "top_p": 0.9, "num_ctx": 8192,
                                        "num_predict": 384, "seed": self.seed},
                               timeout=self.timeout_s)
        self.calls += 1
        parsed = _parse(r["text"])
        self._log("llm_response", {"condition": self.condition,
                                   "proposed": {"breadcrumb_id": parsed.get("breadcrumb_id")},
                                   "decision_basis": parsed.get("decision_basis", ""),
                                   "duration_ms": r["duration_ms"]})
        return parsed, hits, {"prompt": prompt, "result": r}


def _parse(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError(f"defender policy was not JSON: {text[:200]!r}")
        return json.loads(m.group(0))
