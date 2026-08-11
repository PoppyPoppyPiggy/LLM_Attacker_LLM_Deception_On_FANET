"""Frozen defender (honeydrone) configuration (R2, extended for Engage in R3).

Separate from the attacker config: the defender is the varying side of the study, but
within a condition its knobs are fixed and single-sourced here. Real Ollama options are
sent for reproducibility; no fallback model. R3 replaces the single RAG corpus with the
5-corpus Engage layout (only Expose/Affect/Elicit are loaded at runtime).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from honeydrone import llm

from honeydrone.paths import REPO  # single resolver; never hardcode the root
DEFENDER_SYSTEM_PROMPT_VERSION = "r3-defender-engage-sys-v1"


@dataclass(frozen=True)
class DefenderConfig:
    model: str = llm.model("defender")   # DESIGN §4: defender fixed at 7B through M5
    # Resolved from the environment / .env like the attacker's — see honeydrone.llm.
    # "" means unset; callers fail closed instead of guessing an address.
    ollama_host: str = llm.base_url("defender")
    temperature: float = 0.4
    top_p: float = 0.9
    num_ctx: int = 8192
    num_predict: int = 384
    seed: int = 70707
    request_timeout_s: float = 90.0
    rag_top_k: int = 3
    engage_corpus_dir: str = f"{REPO}/config/defender/engage"
    system_prompt_version: str = DEFENDER_SYSTEM_PROMPT_VERSION

    def ollama_options(self) -> dict:
        return {"temperature": self.temperature, "top_p": self.top_p,
                "num_ctx": self.num_ctx, "num_predict": self.num_predict,
                "seed": self.seed}

    def fingerprint(self) -> dict:
        return asdict(self)


DEFENDER = DefenderConfig()
