"""Frozen defender (honeydrone) configuration (R2, extended for Engage in R3).

Separate from the attacker config: the defender is the varying side of the study, but
within a condition its knobs are fixed and single-sourced here. Real Ollama options are
sent for reproducibility; no fallback model. R3 replaces the single RAG corpus with the
5-corpus Engage layout (only Expose/Affect/Elicit are loaded at runtime).
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass

from honeydrone.paths import REPO  # single resolver; never hardcode the root
DEFENDER_SYSTEM_PROMPT_VERSION = "r3-defender-engage-sys-v1"


@dataclass(frozen=True)
class DefenderConfig:
    model: str = "qwen2.5:7b"          # DESIGN §4: defender fixed at 7B through M5
    # Inference is off-board. 127.0.0.1 was a WSL2-era default and resolves to nothing here.
    ollama_host: str = os.environ.get("OLLAMA_HOST", "http://192.168.91.1:11434")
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
