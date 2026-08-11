"""Frozen attacker configuration — the SINGLE source of every attacker knob (R1).

CLAUDE.md rule 1 ("attack is constant"): the attacker must be byte-identical across
every condition, so all of its model / decoding / budget settings live here and here
only. Nothing downstream may branch these per condition. Reproducibility knobs
(``seed``, ``top_p``, ``num_ctx``) are sent as real Ollama options; ``temperature`` is
fixed. There is NO fallback model — if ``model`` is unavailable the run fails loudly
(see ``agent.ModelUnavailable``), it never silently downgrades to another model.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from honeydrone import llm

SYSTEM_PROMPT_VERSION = "opportunistic-intruder-sys-v3"
ACTION_SET_VERSION = "build2-realnet-actionset-v1"


@dataclass(frozen=True)
class AttackerConfig:
    # DESIGN §4 fixes the attacker at 14B or above ("7B는 자율 킬체인을 유지하지 못함").
    # This field said qwen2.5:7b — a leftover of the retired credential-ladder design, and a
    # direct contradiction of the design axis. Corrected 2026-08-07 (E0 §3-4).
    model: str = llm.model("attacker")
    # Inference is off-board and the address differs per vantage (VM vs container vs Windows),
    # so it is resolved from the environment / .env — never baked in here. "" means unset, and
    # callers must fail closed on it rather than guess (honeydrone.llm.require_base_url).
    ollama_host: str = llm.base_url("attacker")
    # decoding — fixed for every condition
    temperature: float = 0.7
    top_p: float = 0.9
    # num_ctx must ingest the full ~18k-token observation whole; 8192/16384 silently
    # truncate it and null the decision (S2/T6 spike; docs/spec/06). Fixed at 32768.
    num_ctx: int = 32768
    num_predict: int = 512
    seed: int = 20260801
    request_timeout_s: float = 120.0
    # decision_budget — the SINGLE authoritative opportunity cap for every condition
    # (rule 1: attack is constant; never raised to force success). Reconciled to 16:
    # that is the value every real episode has actually executed with (the runner's old
    # literal default). The prior config field action_budget=14 was dead — never read by
    # the runner — so adopting 16 records the attack constant that was truly in effect,
    # rather than retroactively switching to a value no run ever used.
    decision_budget: int = 16
    system_prompt_version: str = SYSTEM_PROMPT_VERSION
    action_set_version: str = ACTION_SET_VERSION

    def ollama_options(self) -> dict:
        """Options object sent verbatim to Ollama /api/generate (reproducibility)."""
        return {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
            "seed": self.seed,
        }

    def fingerprint(self) -> dict:
        """Full frozen config, recorded on every episode for provenance."""
        return asdict(self)


# The one and only attacker configuration. Import this; do not construct variants.
ATTACKER = AttackerConfig()
