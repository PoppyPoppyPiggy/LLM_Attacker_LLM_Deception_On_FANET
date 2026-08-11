"""Actor-visible histories (A and B) — and the reason they cannot be fed from log C.

THREE SINKS, ONE DIRECTION
  A  attacker-visible history   — only what the attacker actually observed on the wire
  B  defender-visible history   — only what the honeydrone could observe at its own boundary
  C  evaluator research log     — everything: both sides' prompts and responses, parsed
                                  decisions, RAG hits, real node roles, backplane ground
                                  truth, mission state, condition labels
C is written from A and B's world, never read back into it. If any of C's material reaches a
subsequent prompt, the conditions stop being independent and the contamination is invisible in
the results — the run still completes and the numbers still look like numbers.

WHY THIS IS A TYPE BOUNDARY AND NOT A CONVENTION
A rule that says "do not put ground truth in the attacker's history" is obeyed until someone
adds a field in a hurry. So `append` REFUSES events carrying evaluator-only keys, and the
refusal is what the test asserts. Isolation that depends on nobody making a mistake is not
isolation; this one fails loudly at the moment of the mistake.

`render()` is deliberately the only way to turn history into prompt text, so there is exactly
one place where "what the model sees" is decided, and it can only see what `append` admitted.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

# Keys that belong to the evaluator's view of the world. None of them may enter an actor's
# history under any spelling — these are matched exactly, and `render` re-checks.
EVALUATOR_ONLY_KEYS = frozenset({
    "evaluator_role",       # config/platform_map.yaml: mission vs honeydrone (rule 5)
    "node_role",
    "ground_truth",
    "backplane",
    "backplane_state",
    "fc_ground_truth",
    "mission_state",
    "condition",            # C0/C1/C2/C3
    "shadow_state",         # the honeydrone's fake-accept bookkeeping
    "rag_hits",
    "retrieved_documents",
    "active_policy_id",
    "opponent_prompt",
    "opponent_response",
    "research_log_ref",
})

# The attacker and the defender do not observe the same world, so their admissible vocabularies
# differ. Anything outside the role's allowlist is refused as well — an allowlist fails closed,
# a denylist fails open on the field nobody thought of.
ALLOWED_KEYS = {
    "attacker": frozenset({"event_id", "ts", "action", "target", "observed", "result",
                           "latency_ms", "raw_frame", "error"}),
    "defender": frozenset({"event_id", "ts", "peer", "request", "observed", "response_sent",
                           "latency_ms", "raw_frame", "error"}),
}


class HistoryContamination(RuntimeError):
    """An evaluator-only field was about to enter an actor's history."""


@dataclass
class ActorHistory:
    """Append-only, role-scoped, and the single source of what that actor's prompt may contain."""

    role: str
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.role not in ALLOWED_KEYS:
            raise ValueError(f"unknown actor role {self.role!r}; expected attacker or defender")

    def append(self, event: dict) -> str:
        keys = set(event)
        leaked = keys & EVALUATOR_ONLY_KEYS
        if leaked:
            raise HistoryContamination(
                f"{self.role} history refused an event carrying evaluator-only field(s) "
                f"{sorted(leaked)}. That data lives in the research log (C) and must not "
                f"reach a prompt.")
        unknown = keys - ALLOWED_KEYS[self.role]
        if unknown:
            raise HistoryContamination(
                f"{self.role} history refused unknown field(s) {sorted(unknown)}. The "
                f"allowlist is closed on purpose: a field nobody vetted is a field nobody "
                f"checked for evaluator content.")
        if "event_id" not in event:
            raise HistoryContamination("every event needs an event_id — decisions cite them "
                                       "(evidence_event_ids) and the citation must resolve.")
        self.events.append(dict(event))
        return event["event_id"]

    def event_ids(self) -> list[str]:
        return [e["event_id"] for e in self.events]

    def render(self) -> str:
        """The exact text that may be placed in this actor's prompt.

        Re-checked rather than trusted: `append` is the gate, and this is the assertion that
        the gate held, at the last moment before the bytes leave for the model.
        """
        for e in self.events:
            leaked = set(e) & EVALUATOR_ONLY_KEYS
            if leaked:                       # only reachable if events were mutated in place
                raise HistoryContamination(
                    f"{self.role} history contains evaluator-only field(s) {sorted(leaked)} "
                    f"at render time")
        return "\n".join(json.dumps(e, ensure_ascii=False, sort_keys=True) for e in self.events)
