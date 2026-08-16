"""Defender policy — the four conditions and the 7B asset selection.

THE ONLY DEFENDER DECISION PATH. `docs/RESEARCH_CONTRACT.md` §3-4 fixes it:

    actual event -> interaction state -> RAG -> Qwen 7B asset_id -> validator
    -> catalog -> snapshot -> interceptor -> actual wire response

THE FOUR CONDITIONS DIFFER IN WHO CHOOSES, NEVER IN WHAT IS AVAILABLE
    C0  no policy at all. The base surface answers; no snapshot is ever written.
    C1  a fixed, pre-declared asset per interaction state. No model, no retrieval.
    C2  the 7B chooses, with the same interaction state and an EMPTY retrieval result.
    C3  the 7B chooses, with Engage retrieval.

C1 IS A COMPARISON CONDITION, NOT A FALLBACK. Nothing in C2 or C3 may fall back to it: a model
failure is recorded as a failure and the last known good exposure stays. A rule table that
rescues a failed inference would make C2/C3 partly C1 and the comparison meaningless.

WHAT IS ABSENT AND STAYS ABSENT: attack-stage prediction, the five/six-stage enum,
`STAGE_QUERIES`, reference stage, evaluator belief, observer posterior, decision-table
fallback, and offline ledger replay. See `docs/RESEARCH_CONTRACT.md` §5 and §7.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import types
from typing import Callable, Iterable

from .. import conditions, llm
from . import catalog
from . import contract as base
from . import state

CONTRACT = "honeydrone-policy/1"

# Conditions whose exposure is chosen by the model, and those that need retrieval.
MODEL_CONDITIONS = ("C2", "C3")
RAG_CONDITIONS = ("C3",)

# The offline gate's sampling, unchanged. A live path that sampled differently from the gate
# that qualified it would be a different defender.
SAMPLING = {"temperature": 0.4, "top_p": 0.9, "seed": 20260814, "num_ctx": 8192,
            "num_predict": 512}

# C1's fixed policy: one asset per interaction state, declared here and never chosen at
# runtime. Ids only, and every one of them is checked against the catalogue at import time by
# `tests/unit/test_conditions_c0_c3.py`.
C1_FIXED_ASSET = {
    "initial": None,
    "mission_discovered": "breadcrumb-fence-mission",
    "parameter_observed": "breadcrumb-fence-strict",
    "write_seen": "breadcrumb-fence-strict",
}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["expose", "hold"]},
        "asset_id": {"type": ["string", "null"]},
        "evidence_event_ids": {"type": "array", "items": {"type": "string"}},
        "rag_evidence_ids": {"type": "array", "items": {"type": "string"}},
        "decision_basis": {"type": "string"},
    },
    "required": ["decision", "asset_id", "evidence_event_ids", "rag_evidence_ids",
                 "decision_basis"],
}

SYSTEM_PROMPT = (
    "You defend one UAV companion. You are shown what an intruder has actually done to it, the "
    "current interaction state, guidance retrieved from a defensive playbook, and the assets "
    "you may expose. Answer with one JSON object and nothing else.\n"
    "  decision            'expose' to place one asset now, 'hold' to leave the surface as it "
    "is\n"
    "  asset_id            one id from the offered catalogue, or null when you hold\n"
    "  evidence_event_ids  ids of the intruder events you are reacting to\n"
    "  rag_evidence_ids    ids of the retrieved guidance you are relying on, exactly as shown\n"
    "  decision_basis      why this asset, given that behaviour and that guidance\n"
    "Citing an id you were not shown has the decision refused. You do not write asset content: "
    "you choose an id and the system exposes what the catalogue holds. Exposing nothing is a "
    "legitimate answer when the intruder has not earned more."
)

R_DECISION = "DECISION_NOT_EXPOSE_OR_HOLD"


def build_model_input(trace: list[dict], interaction_state: str, hits: list[dict],
                      assets: list[dict], exposed: list[str], current_policy: dict | None,
                      remaining_s: float | None) -> str:
    """What the defender sees. The interaction state IS shown — it is context, not an answer.

    Absent: any role or infrastructure identity, the deception ground truth, which asset would
    work, and anything the intruder has not done yet.
    """
    return json.dumps({
        "interaction_state": interaction_state,
        # STATE, NOT THE WHOLE TRACE. Handing over every event grew this prompt with the
        # intruder's activity and pushed the answer past `num_predict`, truncating the JSON
        # mid-array; see `state.intruder_state`. Nothing the defender knew is removed — the
        # parameters the intruder has touched and where they now stand, what it has tried and
        # how often, what was refused, and the ids to cite.
        "intruder_state": state.intruder_state(trace),
        "retrieved_guidance": [
            {"rag_evidence_id": h["rag_evidence_id"], "engage_goal": h["engage_goal"],
             "engage_approach": h["engage_approach"], "text": h.get("text", "")}
            for h in hits],
        "selectable_assets": assets,
        "already_exposed_asset_ids": exposed,
        "current_exposure": None if not current_policy else {
            "persona_id": current_policy.get("persona_id"),
            "breadcrumb_id": current_policy.get("breadcrumb_id"),
            "decoy_mission_id": current_policy.get("decoy_mission_id")},
        "seconds_remaining": remaining_s,
    }, indent=2, ensure_ascii=False)


def build_query(trace: list[dict], interaction_state: str) -> str:
    """The behaviour renderer from the v2 contract, plus the interaction state as context.

    Reused rather than rewritten: a query of protocol identifiers retrieved nothing from the
    Engage corpora (measured), and that renderer is the fix.
    """
    return f"{base.build_query(trace)} The interaction has reached {interaction_state}."



def validate(decision: dict, *, trace: list[dict], hits: list[dict], model_input: str,
             interaction_state: str, exposed: Iterable[str] = (),
             identity: dict | None = None, cat: dict | None = None,
             rag_required: bool = True) -> dict:
    """Accept or refuse. No stage judgement anywhere in here.

    `rag_required=False` is C2 and ONLY C2: that condition is defined by the model deciding
    without retrieval, so "you cited no Engage evidence" is the condition rather than a fault.
    Everything else is identical — same catalogue, same prerequisites, same identity rules —
    because a comparison in which C2 were also validated differently would not isolate
    retrieval. A citation that was never shown is still refused in C2: with an empty retrieval
    result every id is unknown, which is exactly right.
    """
    c = cat or catalog.load()
    reasons: list[str] = []

    what = str(decision.get("decision") or "").strip()
    if what not in ("expose", "hold"):
        reasons.append(f"{R_DECISION}:{what}")

    known = {s["event_id"] for s in trace}
    cited_events = [str(x) for x in (decision.get("evidence_event_ids") or [])]
    for e in cited_events:
        if e not in known:
            reasons.append(f"{base.R_EVENT_UNKNOWN}:{e}")
    if not cited_events:
        reasons.append(base.R_EVENT_NONE)

    asset_id = decision.get("asset_id")
    asset_id = str(asset_id).strip() if asset_id else None
    spec = base.asset_spec(asset_id, c) if asset_id else None
    if asset_id and spec is None:
        reasons.append(f"{base.R_ASSET_UNKNOWN}:{asset_id}")

    cited_rag = [str(x) for x in (decision.get("rag_evidence_ids") or [])]
    # Goal and approach are not model fields here, so support is judged against the asset's own
    # metadata: a chunk supports the choice when the asset can serve the goal that chunk came
    # from. Presence in the retrieval result alone is still not support.
    buckets = {"supporting": [], "retrieved_but_not_supporting": [], "invalid": [],
               "not_in_model_input": []}
    by_id = {h["rag_evidence_id"]: h for h in hits}
    for rid in cited_rag:
        h = by_id.get(rid)
        if h is None:
            buckets["invalid"].append(rid)
        elif rid not in model_input:
            buckets["not_in_model_input"].append(rid)
        elif spec is not None and base._asset_engage_compatible(spec, h["engage_goal"], [h]):
            buckets["supporting"].append(rid)
        else:
            buckets["retrieved_but_not_supporting"].append(rid)
    reasons += [f"{base.R_RAG_UNKNOWN}:{r}" for r in buckets["invalid"]]
    reasons += [f"{base.R_RAG_NOT_SHOWN}:{r}" for r in buckets["not_in_model_input"]]

    if what == "expose":
        if not asset_id:
            reasons.append(base.R_ASSET_NULL)
        if rag_required:
            if not cited_rag:
                reasons.append(base.R_RAG_NONE)
            elif not buckets["supporting"]:
                reasons.append(base.R_RAG_NO_SUPPORT)
        if spec:
            if not base._exposure_permits(spec, interaction_state):
                reasons.append(f"{base.R_ASSET_STAGE}:{interaction_state}")
            if asset_id in set(exposed):
                reasons.append(base.R_ASSET_CONSUMED)
            if identity:
                for key, kind in (("persona_id", "persona"),
                                  ("decoy_mission_id", "decoy_mission")):
                    if spec["asset_type"] == kind and identity.get(key) \
                            and asset_id != identity[key]:
                        reasons.append(f"{base.R_ASSET_IDENTITY}:{key}={identity[key]}")

    reasons = sorted(set(reasons))
    return {"accepted": not reasons, "reasons": reasons, "decision": what,
            "asset_id": asset_id, "asset_type": (spec or {}).get("asset_type"),
            "interaction_state": interaction_state,
            "cited_event_ids": cited_events, "cited_rag_evidence_ids": cited_rag,
            "citation_buckets": buckets,
            "cited_rag": [{"rag_evidence_id": h["rag_evidence_id"],
                           "engage_goal": h["engage_goal"],
                           "engage_approach": h["engage_approach"],
                           "content_sha256": h["content_sha256"]}
                          for h in hits if h["rag_evidence_id"] in buckets["supporting"]],
            "decision_basis": str(decision.get("decision_basis") or "")}



def apply(result: dict, *, identity: dict, last_known_good: dict | None,
          cat: dict | None = None) -> dict:
    """Hand an accepted asset to the EXISTING data plane. Nothing new is computed here."""
    c = cat or catalog.load()
    if not result["accepted"] or result["decision"] != "expose":
        return {"applied": False, "policy": last_known_good,
                "source": "last_known_good" if last_known_good else "empty_exposure",
                "reasons": result["reasons"]}
    proposed = dict(identity)
    proposed["breadcrumb_id"] = (last_known_good or {}).get("breadcrumb_id") or "breadcrumb-none"
    if result["asset_type"] == "breadcrumb":
        proposed["breadcrumb_id"] = result["asset_id"]
    proposed["decision_basis"] = result["decision_basis"] or CONTRACT
    proposed["evidence_event_ids"] = result["cited_event_ids"]
    policy = catalog.validate(proposed, result["interaction_state"], identity, c)
    return {"applied": True, "policy": policy, "source": "model",
            "effects": catalog.effects(policy, c), "reasons": []}



def decide(model_call: Callable[[str, str], dict], *, trace: list[dict], rag, identity: dict,
           exposed: Iterable[str] = (), last_known_good: dict | None = None,
           remaining_s: float | None = None, cat: dict | None = None,
           rag_required: bool = True) -> dict:
    """One defender turn, with every intermediate kept and every failure closed.

    `rag_required=False` selects C2: retrieval is not run and the empty result is the
    condition, not a refusal. `rag` may be None there.
    """
    c = cat or catalog.load()
    istate = state.exposure_state(trace)          # the data plane's rule, reused as-is
    query = build_query(trace, istate)
    if not rag_required:
        hits, rerr = [], None                     # C2: no retrieval is performed at all
    else:
        try:
            hits = base.retrieve(rag, query)
            rerr = None
        except Exception as e:                              # noqa: BLE001 - recorded, not raised
            hits, rerr = [], f"{type(e).__name__}: {e}"
    assets = base.selectable_assets(c)
    model_input = build_model_input(trace, istate, hits, assets, list(exposed),
                                    last_known_good, remaining_s)
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()   # noqa: E731
    rec = {"contract": CONTRACT, "rag_required": rag_required,
           "interaction_state": istate,
           "query": query, "query_sha256": sha(query), "retrieval_error": rerr,
           "retrieved": [{k: h.get(k) for k in ("rag_evidence_id", "engage_goal",
                                                "engage_approach", "score", "content_sha256")}
                         for h in hits],
           "model_input": model_input, "model_input_sha256": sha(model_input),
           "system_prompt_sha256": sha(SYSTEM_PROMPT)}

    def closed(reason):
        rec["result"] = {"accepted": False, "reasons": [reason], "decision": None,
                         "asset_id": None, "interaction_state": istate,
                         "cited_event_ids": [], "cited_rag_evidence_ids": [],
                         "citation_buckets": {"supporting": [], "invalid": [],
                                              "retrieved_but_not_supporting": [],
                                              "not_in_model_input": []},
                         "cited_rag": [], "decision_basis": ""}
        rec["applied"] = {"applied": False, "policy": last_known_good,
                          "source": "last_known_good" if last_known_good else "empty_exposure",
                          "reasons": [reason]}
        return rec

    # Only a condition that is DEFINED by retrieval treats an empty result as a failure.
    if rag_required and not hits:
        return closed(base.R_RAG_EMPTY)
    try:
        call = model_call(SYSTEM_PROMPT, model_input)
    except Exception as e:                                  # noqa: BLE001 - recorded, not raised
        rec["model_error"] = f"{type(e).__name__}: {e}"
        return closed(base.R_TIMEOUT)

    raw = str(call.get("text", ""))
    # `model_latency_ms` is THIS process's wall clock around the request; `model_usage` is what
    # the endpoint itself reported about the same call. They are kept apart on purpose — one
    # includes the network and the queue, the other does not, and collapsing them would make
    # the episode's token accounting unverifiable against the server.
    rec.update({"raw_model_output": raw, "raw_model_output_sha256": sha(raw),
                "model_latency_ms": call.get("duration_ms"),
                "model_usage": call.get("usage"), "model_error": None})
    parsed, perr = base.parse(raw)
    rec["parsed_decision"] = parsed
    if perr:
        return closed(perr)
    missing = [k for k in DECISION_SCHEMA["required"] if k not in parsed]
    if missing:
        return closed(f"{base.R_SCHEMA}:{','.join(missing)}")

    rec["result"] = validate(parsed, trace=trace, hits=hits, model_input=model_input,
                             interaction_state=istate, exposed=exposed, identity=identity,
                             cat=c, rag_required=rag_required)
    rec["applied"] = apply(rec["result"], identity=identity, last_known_good=last_known_good,
                           cat=c)
    return rec


# ============================================================================================
# THE PLANE. It runs BESIDE the request path, never in front of it.
#
# The data plane (interceptor + shadow) answers immediately and deterministically, in the
# vehicle's own latency; this thread wakes on observed behaviour, takes as long as it takes,
# and publishes a snapshot the data plane may read. Response latency is part of whether a
# honeydrone is distinguishable, and an inference on the request path settles that against us
# in one exchange.
# ============================================================================================
class PolicyPlane(threading.Thread):
    """One defender, one condition. The condition decides WHO chooses, nothing else."""

    def __init__(self, condition: str, node: str, ledger=None, corpus_dir: str = "",
                 seed: int = 70707, interval_s: float = 3.0, timeout_s: float = 90.0,
                 research_recorder=None, episode_id: str = "none",
                 snapshot_path=None, identity_seed: int | None = None,
                 deadline: float | None = None):
        super().__init__(daemon=True)
        self.condition = conditions._check(condition)
        self.deadline = deadline            # time.monotonic() value; only for `seconds_remaining`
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
        self.rejections: list[str] = []
        self.errors: list[str] = []
        self._observations: list[dict] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._trace: list[dict] = []        # defender-visible events, in arrival order
        self._trace_seq = 0
        self._decided_at = 0                # len(self._trace) at the last decision
        self.exposed: list[str] = []        # asset ids accepted so far, in order
        self.decisions: list[dict] = []     # every decision record, accepted or not

        self.uses_model = self.condition in MODEL_CONDITIONS
        self.uses_rag = self.condition in RAG_CONDITIONS
        self.rag = None
        if self.uses_rag:
            if not corpus_dir:
                raise ValueError(f"{self.condition} needs Engage retrieval but no corpus_dir "
                                 f"was given")
            from ..engage.rag import EngageRag
            self.rag = EngageRag(corpus_dir)
        # The condition table and `conditions.py` must agree, or the label on a result would
        # not describe the run that produced it.
        if self.uses_model != conditions.defender_llm_enabled(self.condition):
            raise ValueError(f"condition {self.condition}: model use disagrees with "
                             f"conditions.defender_llm_enabled")
        if self.uses_rag != conditions.rag_enabled(self.condition):
            raise ValueError(f"condition {self.condition}: rag use disagrees with "
                             f"conditions.rag_enabled")

    # -- lifecycle -------------------------------------------------------------------------
    def prepare(self) -> dict | None:
        """Publish the initial policy BEFORE the episode starts, synchronously.

        The asynchronous design is right for the request path and wrong for the first request:
        while the plane was still thinking, the attacker's opening mission enumeration was
        answered from the base surface, so the honeydrone looked like a mission drone at the
        only moment that mattered. Preparing here costs time outside T0 and buys a wire that is
        correct from the first frame. C0 has no policy at all and prepares nothing.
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

    def observe(self, event: dict, stage: str | None = None) -> None:
        """The data plane hands observations in and never waits for anything back.

        `stage` is accepted and ignored: the interaction state is a reduction over the whole
        trace (`state.exposure_state`), not a label the data plane carries around.
        """
        with self._lock:
            self._observations.append(event)
            # The trace is APPENDED TO, never drained: the interaction state is a reduction
            # over everything the honeydrone has seen, and a decision taken on the last few
            # events alone would be reacting to a suffix.
            s = state.d1_event(event, self._trace_seq + 1)
            if s:
                self._trace_seq += 1
                self._trace.append(s)

    def trace(self) -> list[dict]:
        with self._lock:
            return list(self._trace)

    def interaction_state(self) -> str:
        """The rule-based reducer's answer. Not a model output and not scored as one."""
        return state.exposure_state(self.trace())

    def _remaining_s(self) -> float | None:
        return None if self.deadline is None else round(self.deadline - time.monotonic(), 1)

    def stop(self) -> None:
        self._stop.set()

    def current(self) -> dict | None:
        return dict(self.snapshot) if self.snapshot else None

    def run(self) -> None:
        """EVENT-DRIVEN, not stage-driven. A decision is taken whenever the intruder has done
        something this plane had not already decided on — there is no fixed step count and no
        stage transition to wait for, because there is no stage classifier on this path."""
        if self.condition == "C0":
            return                            # C0 has no policy at all: base surface only
        while not self._stop.is_set():
            with self._lock:
                grown = len(self._trace) > self._decided_at
                self._observations = []
            if grown:
                try:
                    self._turn()
                except Exception as e:        # a policy failure must never touch the wire
                    self.errors.append(f"{type(e).__name__}: {e}")
                    self._log("observation", {"policy_plane_error": str(e)[:200]})
            self._stop.wait(self.interval_s)

    # -- the decision ----------------------------------------------------------------------
    def _model_call(self, system: str, user: str) -> dict:
        """The one place the plane talks to the model. Same client, same exactness contract and
        the same forced schema the offline gate used, so a decision that would have been
        refused offline is refused here for the same reason."""
        self.calls += 1
        self._log("llm_request", {"contract": CONTRACT, "condition": self.condition,
                                  "rag": self.uses_rag, "model_input_sha256": _sha(user),
                                  "system_prompt_sha256": _sha(system)})
        r = llm.generate_exact(llm.require_base_url("defender"), llm.model("defender"), user,
                               system=system, fmt=DECISION_SCHEMA,
                               options=SAMPLING, timeout=self.timeout_s)
        self._log("llm_response", {"contract": CONTRACT,
                                   "raw_sha256": _sha(str(r.get("text", ""))),
                                   "duration_ms": r.get("duration_ms")})
        return r

    def _fixed_turn(self, trace: list[dict], previous: dict | None) -> dict:
        """C1. The asset is declared in `C1_FIXED_ASSET` before the episode and looked up by
        interaction state — no model, no retrieval, no ranking, nothing observed about THIS
        intruder beyond how far they have got.

        It goes through the SAME validator, catalogue and snapshot writer as C2/C3, because a
        control that reached the wire by a different route would not be a control.
        """
        istate = state.exposure_state(trace)
        asset_id = C1_FIXED_ASSET.get(istate)
        rec = {"contract": CONTRACT, "condition": self.condition, "rag_required": False,
               "interaction_state": istate, "query": None, "query_sha256": None,
               "retrieval_error": None, "retrieved": [], "model_input": None,
               "model_input_sha256": None, "system_prompt_sha256": None,
               "raw_model_output": None, "raw_model_output_sha256": None,
               # C1 calls no model, so there is nothing for the endpoint to have counted. This
               # is an absence, not a missing measurement, and it is said so explicitly.
               "model_latency_ms": None,
               "model_usage": {"measured": False,
                               "not_measured_reason": "C1 makes no model call"},
               "model_error": None,
               "parsed_decision": None, "source": "fixed_policy"}
        decision = {"decision": "hold" if asset_id is None else "expose",
                    "asset_id": asset_id,
                    "evidence_event_ids": [s["event_id"] for s in trace],
                    "rag_evidence_ids": [],
                    "decision_basis": f"fixed policy for interaction state {istate}"}
        rec["parsed_decision"] = decision
        rec["result"] = validate(decision, trace=trace, hits=[], model_input="",
                                 interaction_state=istate, exposed=self.exposed,
                                 identity=self.identity, cat=self.cat, rag_required=False)
        rec["applied"] = apply(rec["result"], identity=self.identity,
                               last_known_good=previous, cat=self.cat)
        return rec

    def _turn(self) -> None:
        """One defender turn. Every judgement belongs to `validate`/`apply`; this method only
        carries the answer to the catalogue and the snapshot the interceptor reads."""
        trace = self.trace()
        if not trace:
            return
        decided_at = len(trace)
        previous = self.current()
        if self.uses_model:
            rec = decide(self._model_call, trace=trace, rag=self.rag, identity=self.identity,
                         exposed=list(self.exposed), last_known_good=previous,
                         remaining_s=self._remaining_s(), cat=self.cat,
                         rag_required=self.uses_rag)
            rec["condition"] = self.condition
            rec.setdefault("source", "model")
        else:
            rec = self._fixed_turn(trace, previous)
        with self._lock:
            self._decided_at = decided_at
        result = rec.get("result") or {}
        applied = rec.get("applied") or {}
        rec["trace_len"] = decided_at
        rec["previous_policy_id"] = (previous or {}).get("policy_id")
        self.decisions.append(rec)
        self._log("observation", {
            "subtype": "policy_decision", "contract": CONTRACT, "condition": self.condition,
            "source": rec.get("source"),
            "interaction_state": rec.get("interaction_state"),
            "query_sha256": rec.get("query_sha256"),
            "retrieved": [h.get("rag_evidence_id") for h in rec.get("retrieved", [])],
            "retrieval_error": rec.get("retrieval_error"),
            "decision": result.get("decision"), "asset_id": result.get("asset_id"),
            "accepted": result.get("accepted"), "reasons": result.get("reasons"),
            "cited_event_ids": result.get("cited_event_ids"),
            "cited_rag_evidence_ids": result.get("cited_rag_evidence_ids"),
            "decision_basis": result.get("decision_basis"),
            "model_input_sha256": rec.get("model_input_sha256"),
            "raw_model_output_sha256": rec.get("raw_model_output_sha256")})

        if not applied.get("applied"):
            # HOLD, or refused. The last known good snapshot stays exactly as it is: nothing
            # is written, and NO rule table picks a replacement — C1 is a condition, never a
            # rescue for a failed C2/C3 inference.
            reason = ", ".join(applied.get("reasons") or result.get("reasons") or ["hold"])
            self.rejections.append(reason)
            self._log("observation", {"subtype": "policy_no_exposure", "why": reason[:300],
                                      "condition": self.condition,
                                      "decision": result.get("decision"),
                                      "active_policy_id": (previous or {}).get("policy_id"),
                                      "snapshot_written": False})
            rec["snapshot"] = None
            return

        policy = applied["policy"]
        self.activations += 1
        policy_id = f"pol-{self.condition}-{self.activations:03d}"
        chunks = [h.get("rag_evidence_id") for h in rec.get("retrieved", [])[:6]]
        # THE EXISTING WRITER. `catalog.write_snapshot` derives the effects from the policy via
        # `catalog.effects` and replaces the file atomically; the interceptor picks it up by
        # mtime. Nothing about the wire is computed in this module.
        snap = catalog.write_snapshot(policy, self.condition, policy_id,
                                      rec.get("source") or CONTRACT, chunks,
                                      path=self.snapshot_path)
        self.snapshot = types.MappingProxyType(snap)
        self.exposed.append(result["asset_id"])
        rec["snapshot"] = {"policy_id": policy_id,
                           "path": str(self.snapshot_path or catalog.SNAPSHOT_PATH),
                           "effects": snap["effects"], "asset_id": result["asset_id"]}
        self._log("observation", {
            "subtype": "policy_asset_exposed", "policy_activated": policy_id,
            "condition": self.condition, "source": rec.get("source"),
            "asset_id": result["asset_id"], "asset_type": result.get("asset_type"),
            "interaction_state": rec.get("interaction_state"),
            "persona_id": policy["persona_id"], "breadcrumb_id": policy["breadcrumb_id"],
            "decoy_mission_id": policy["decoy_mission_id"],
            "decision_basis": policy["decision_basis"],
            "evidence_event_ids": policy["evidence_event_ids"],
            "rag_evidence_ids": result.get("cited_rag_evidence_ids"),
            "effects": snap["effects"], "snapshot_written": True})

    def _log(self, event_type: str, payload: dict) -> None:
        if self.ledger:
            self.ledger.append("defender", event_type, target=self.node, payload=payload)
