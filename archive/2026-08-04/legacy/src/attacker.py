"""AttackerAgent — INTERFACE SKELETON ONLY.

The real decision policy (prompt design, target selection, evidence history) is
OUT OF SCOPE for this phase (spec §12). Only the interface is fixed: given an
observation, emit a_n = (target, action, parameters) over the registered action
set. The agent selects only registered atomic actions — never free-form commands.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import Action, AttackerObservation


@dataclass(frozen=True)
class AttackerDecision:
    """a_n = (target_n, action_n, parameters_n)."""

    target: str
    action: Action
    parameters: dict[str, Any]


class AttackerAgent:
    """Skeleton off-board attacker (Ollama-backed once implemented)."""

    def __init__(self, model: str = "qwen2.5:14b") -> None:
        self.model = model

    def decide(self, observation: AttackerObservation) -> AttackerDecision:
        raise NotImplementedError("Attacker decision policy not implemented in skeleton.")
