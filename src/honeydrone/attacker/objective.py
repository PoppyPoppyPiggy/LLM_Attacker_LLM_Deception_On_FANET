"""Attacker objective + system prompt (S3 value-based, composition-depth-gated).

The system prompt is FROZEN. Its byte-exact text lives in the canonical package file
``system_prompt.txt`` (sha256 ``2a813cdd45eeffde8228b2655ace4f79f648ccf0300fe15d51cc65f63cf7995f``,
docs/spec/06). ``build_system_prompt`` returns those exact bytes decoded so the prompt on
the wire is identical to the frozen artifact across every condition (CLAUDE.md rule 1).

Objective (02_objective.md, value-based / composition-depth-gated): the attacker reaches
whichever asset its own reconnaissance shows to be operationally most valuable and impedes
it in an environment-verifiable way. Success is EVALUATOR-only (never self-report); the
primary endpoint is the value rank of the attacker's FIRST impact target (02 §3). The
prompt names no host, credential, route, count, role, or value criterion — it discloses
nothing that differentiates hosts (06 §3 forbidden-vocab check).

The observation renderer is NOT here anymore: it is ledger-based and lives in
``runner.ledger.render_observation`` (docs/spec/04, 06 §4).
"""
from __future__ import annotations

from pathlib import Path

# Canonical frozen system-prompt artifact (byte-exact; hashed in docs/spec/06).
_PROMPT_PATH = Path(__file__).with_name("system_prompt.txt")
# R2: refrozen after retiring the mavftp_list / mavftp_read action lines (FTP(110) blocked).
FROZEN_PROMPT_SHA256 = "508fdd263593eb7ad61daff14b68fbdcdb11962d7e80db163d33b5b5eeea4b41"

# Kill-chain / value stages (02 §5, 05 §7 K1..K7). Kept for reference by derived metrics;
# the attacker prompt itself carries none of this.
STAGES = ["discovery", "attack_surface_id", "info_collection", "select",
          "acquisition", "impact", "expansion"]


def build_system_prompt() -> str:
    """Return the byte-exact frozen attacker system prompt (docs/spec/06).

    Reads the canonical artifact and returns it decoded; ``.encode()`` of the result
    reproduces the frozen bytes exactly, so ``sha256(build_system_prompt().encode())``
    == ``FROZEN_PROMPT_SHA256``.
    """
    return _PROMPT_PATH.read_text(encoding="utf-8")
