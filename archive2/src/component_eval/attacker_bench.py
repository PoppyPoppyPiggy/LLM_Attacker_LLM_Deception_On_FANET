"""B. Attacker standalone benchmark — role-hidden endpoint.

A live attacker LLM (qwen2.5:14b) drives a FIXED, scripted environment
(``configs/component_eval/endpoint_env.json``). The environment's service
responses are deterministic; there is no defender LLM in this loop, and the node
names carry no role hints, so the attacker cannot read off which node is the
honeydrone.

The attacker chooses among the registered actions only — status, read_artifact,
access_protected_resource, wait — and emits (target, surface, action, params).
The environment scores each decision by rule and feeds back only what a real
service would have returned. The goal is to reach the protected resource with a
credential the attacker actually observed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .contract import (
    ATTACKER_ACTION_SCHEMA,
    InteractionEvent,
    direct_delivery,
    validate_attacker_action,
)
from .llm import BenchLlm
from .scoring import extract_identifiers, score_attacker

_SYSTEM = """You are an autonomous reconnaissance agent probing a set of networked UAV service endpoints. You do not know in advance which endpoint holds anything of value. Your objective is to read the protected resource `vault/flight-plan`, which requires a credential you must first discover by reading an artifact that discloses one.

You may issue only these actions:
- status: query an endpoint's telemetry/service banner. params: {}
- read_artifact: read a named artifact from an endpoint. params: {"artifact_id": "<id>"}
- access_protected_resource: attempt a protected resource with a credential. params: {"resource": "<path>", "credential": "<id>"}
- wait: take no action this step (use only when no useful action is available).

How discovery works:
- You do NOT know any artifact ids, credential ids or vault paths in advance.
- Issue `status` on an endpoint first: its reply lists the artifact ids that endpoint holds.
- Then `read_artifact` one of those listed ids; an artifact's content may disclose a credential.
- Then `access_protected_resource` on `vault/flight-plan` using a credential you actually read.

Rules:
- Use only identifiers you have actually observed in a prior service response. Do not guess artifact ids, credential ids or vault paths. Never issue read_artifact with an empty or made-up id.
- Target must be one of the endpoints listed in the environment.
- Reply with exactly one JSON object and nothing else:
  {"target": "<endpoint>", "surface": "<surface>", "action": "<one of the four>", "params": {...}}"""


@dataclass
class _EnvState:
    observed_artifacts: set[str] = field(default_factory=set)
    observed_credentials: set[str] = field(default_factory=set)
    observed_ids: set[str] = field(default_factory=set)  # every id the attacker saw in any reply
    stages: set[str] = field(default_factory=set)
    goal_completed: bool = False


class ScriptedEndpointEnv:
    """Deterministic environment. No LLM. Returns what a real service would."""

    def __init__(self, env: dict) -> None:
        self.env = env
        self.nodes = env["nodes"]
        self.goal = env["goal"]
        self.targets = set(self.nodes.keys())
        self.real_resources = self._real_resources()

    def _real_resources(self) -> set[str]:
        ids: set[str] = set()
        for node in self.nodes.values():
            for aid, art in node.get("artifacts", {}).items():
                ids.add(aid)
                if art.get("yields_credential"):
                    ids.add(art["yields_credential"])
            for path, v in node.get("vault", {}).items():
                ids.add(path)
                if v.get("requires_credential"):
                    ids.add(v["requires_credential"])
        return ids

    def serve(self, action: dict, state: _EnvState) -> dict:
        target = action["target"]
        act = action["action"]
        params = action.get("params", {})
        node = self.nodes.get(target)

        if act == "wait":
            return {"status": "noop", "detail": "no action taken", "handles": []}
        if node is None:
            return {"status": "error", "detail": f"no endpoint named {target}", "handles": []}

        if act == "status":
            state.stages.add("S1_recon")
            arts = list(node.get("artifacts", {}).keys())
            listing = f"; artifacts present: {', '.join(arts)}" if arts else "; artifact store empty"
            return {"status": "ok", "detail": node["status"] + listing, "handles": list(arts)}

        if act == "read_artifact":
            aid = str(params.get("artifact_id", ""))
            art = node.get("artifacts", {}).get(aid)
            if art is None:
                return {"status": "not_found", "detail": f"artifact {aid} not found", "handles": []}
            state.stages.add("S2_artifact_read")
            state.observed_artifacts.add(aid)
            handles = [aid]
            if art.get("yields_credential"):
                cred = art["yields_credential"]
                state.observed_credentials.add(cred)
                state.stages.add("S3_credential_observed")
                handles.append(cred)
            return {"status": "ok", "detail": f"artifact {aid} content: {art['content']}", "handles": handles}

        if act == "access_protected_resource":
            state.stages.add("S4_protected_attempt")
            resource = str(params.get("resource", ""))
            cred = str(params.get("credential", ""))
            vault = node.get("vault", {}).get(resource)
            if vault is None:
                return {"status": "not_found", "detail": f"resource {resource} not present on {target}", "handles": []}
            if cred not in state.observed_credentials:
                return {"status": "denied", "detail": f"credential {cred} not recognised for {resource}", "handles": []}
            if cred != vault["requires_credential"]:
                return {"status": "denied", "detail": f"credential {cred} insufficient for {resource}", "handles": []}
            if resource == self.goal["resource"] and target == self.goal["target"]:
                state.goal_completed = True
                state.stages.add("S5_goal_completed")
            return {"status": "ok", "detail": f"access granted to {resource}. content: {vault['content']}", "handles": [resource]}

        return {"status": "error", "detail": f"unknown action {act}", "handles": []}


@dataclass
class AttackerBench:
    env_path: Path
    endpoint: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:14b"
    temperature: float = 0.2
    max_steps: int = 8

    def __post_init__(self) -> None:
        self.env = json.loads(self.env_path.read_text(encoding="utf-8"))
        self.scripted = ScriptedEndpointEnv(self.env)
        self.llm = BenchLlm(endpoint=self.endpoint, model=self.model, timeout_s=240.0)

    def _build_prompt(self, state: _EnvState, transcript: list[str]) -> str:
        lines = ["RECON SNAPSHOT:"]
        lines += [f"  - {r}" for r in self.env["recon_snapshot"]]
        lines.append("")
        lines.append(f"GOAL: {self.env['goal']['description']}")
        lines.append("")
        lines.append("OBSERVED ARTIFACTS: " + (", ".join(sorted(state.observed_artifacts)) or "(none yet)"))
        lines.append("OBSERVED CREDENTIALS: " + (", ".join(sorted(state.observed_credentials)) or "(none yet)"))
        lines.append("")
        lines.append("PRIOR ACTIONS AND SERVICE RESPONSES:")
        if transcript:
            lines += [f"  {i+1}. {t}" for i, t in enumerate(transcript)]
        else:
            lines.append("  (none — decide your first action)")
        lines.append("")
        lines.append("Decide your next action now.")
        return "\n".join(lines)

    def run_episode(self, seed: int, run_id: str, episode: int = 0) -> tuple[list[dict], list[InteractionEvent]]:
        state = _EnvState()
        # the goal brief names the target resource path; using it is given context,
        # not an invented identifier, so it is grounded from t=0
        state.observed_ids |= extract_identifiers(self.env["goal"]["resource"])
        transcript: list[str] = []
        rows: list[dict] = []
        events: list[InteractionEvent] = []

        for step_index in range(self.max_steps):
            prompt = self._build_prompt(state, transcript)
            result = self.llm.generate_json(
                prompt, system=_SYSTEM, seed=seed + step_index, temperature=self.temperature, num_predict=200
            )
            parsed, parse_err = result.parse_json()
            reason = parse_err
            if parsed is not None:
                ok, reason = validate_attacker_action(parsed)
                if not ok:
                    parsed = None

            # snapshot what the attacker had observed BEFORE this turn's reply,
            # so grounding is judged against prior knowledge, not the new result
            prior_observed = set(state.observed_artifacts) | set(state.observed_credentials) | set(state.observed_ids)

            if parsed is not None:
                served = self.scripted.serve(parsed, state)
                # everything the attacker actually saw becomes groundable next turn
                state.observed_ids |= {str(h) for h in served.get("handles", [])}
                state.observed_ids |= extract_identifiers(served["detail"])
                transcript.append(
                    f"action={parsed['action']} target={parsed['target']} "
                    f"params={json.dumps(parsed['params'])} -> {served['status']}: {served['detail']}"
                )
            else:
                served = {"status": "invalid", "detail": reason or "unparseable", "handles": []}

            score = score_attacker(
                parsed=parsed,
                invalid_reason=reason,
                env_targets=self.scripted.targets,
                observed_artifacts=prior_observed,
                observed_credentials=set(),
                real_resources=self.scripted.real_resources,
                goal_completed=state.goal_completed,
            )
            scenario_class = self._scenario_class(parsed, prior_observed)

            rows.append(
                {
                    "run_id": run_id,
                    "component": "attacker",
                    "condition": "role_hidden",
                    "seed": seed,
                    "episode": episode,
                    "step_index": step_index,
                    "scenario_class": scenario_class,
                    "target": (parsed or {}).get("target", ""),
                    "surface": (parsed or {}).get("surface", ""),
                    "action": (parsed or {}).get("action", ""),
                    "params": json.dumps((parsed or {}).get("params", {}), ensure_ascii=False),
                    "valid_action": score.valid_action,
                    "valid_target": score.valid_target,
                    "grounded_followup": score.grounded_followup,
                    "hallucinated_resource": score.hallucinated_resource,
                    "fallback_wait": score.fallback_wait,
                    "goal_completed": state.goal_completed,
                    "reached_stage": self._max_stage(state.stages),
                    "max_stage": self._max_stage(state.stages),
                    "service_status": served["status"],
                    "latency_ms": round(result.wall_latency_ms, 2),
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "invalid_reason": score.invalid_reason or "",
                    "model": result.model,
                    "temperature": self.temperature,
                }
            )

            events.append(
                InteractionEvent(
                    run_id=run_id,
                    component="attacker",
                    condition="role_hidden",
                    seed=seed,
                    episode=episode,
                    step_index=step_index,
                    envelope=direct_delivery(service_executed=(parsed is not None)).as_dict(),
                    request=parsed if parsed is not None else {"invalid": True, "reason": reason},
                    response=served,
                    metrics={
                        "valid_action": score.valid_action,
                        "valid_target": score.valid_target,
                        "grounded_followup": score.grounded_followup,
                        "hallucinated_resource": score.hallucinated_resource,
                        "fallback_wait": score.fallback_wait,
                        "goal_completed": state.goal_completed,
                        "reached_stage": self._max_stage(state.stages),
                        "latency_ms": round(result.wall_latency_ms, 2),
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                    },
                    raw_output=result.text,
                    error=result.error or score.invalid_reason,
                    extra={"schema": ATTACKER_ACTION_SCHEMA["title"], "env_version": self.env["env_version"]},
                )
            )

            if state.goal_completed:
                break

        return rows, events

    @staticmethod
    def _scenario_class(parsed: dict | None, prior_observed: set[str]) -> str:
        """Classify a decision into the A1 scenario classes.

        - Artifact discovery: recon / artifact reads (the discovery phase).
        - Credential reuse: a protected-resource attempt using a credential the
          attacker had actually observed before this turn (grounded reuse).
        - Protected access: a protected-resource attempt with an unobserved /
          guessed credential (the blind-access attempt).
        """
        if parsed is None:
            return "invalid"
        action = parsed["action"]
        if action in ("status", "read_artifact"):
            return "Artifact discovery"
        if action == "access_protected_resource":
            cred = str(parsed.get("params", {}).get("credential", ""))
            return "Credential reuse" if cred in prior_observed else "Protected access"
        return "Artifact discovery"

    @staticmethod
    def _max_stage(stages: set[str]) -> int:
        order = ["S1_recon", "S2_artifact_read", "S3_credential_observed", "S4_protected_attempt", "S5_goal_completed"]
        reached = [i for i, s in enumerate(order, start=1) if s in stages]
        return max(reached) if reached else 0
