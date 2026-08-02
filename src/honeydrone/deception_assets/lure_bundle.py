"""Offline lure-bundle generator (BUILD-3, Engage Prepare/Elicit — no shadow).

Reuses the (previously dormant) 7b+RAG deception stack — ``defender.policy`` + ``engage``
retrieval + the deception assets — to pre-generate, ONCE and OFFLINE, the honeydrone's
recon-surface lure content for three progressive-disclosure levels. Real Ollama qwen2.5:7b
is called and the retrieved chunk IDs are logged; the output is validated (no ground-truth
leak) and the assets (persona / breadcrumb+decoy credential / decoy goal) are attached by
level. The resulting bundle is what hd1's REAL :3000 companion serves on the wire (see the
overlay) — there is NO shadow state and no in-container model call.

Level 1 (early recon)      -> Reassure : normal, healthy, but valuable-looking relay
Level 2 (info collection)  -> Motivate : + breadcrumb note carrying a decoy credential
Level 3 (deeper access)    -> Direct   : + a decoy goal pointing to "mission data"
"""
from __future__ import annotations

import json
from types import SimpleNamespace

from ..defender.config import DEFENDER
from ..defender.policy import HdPolicy
from ..engage.approaches import select_approach
from ..engage.rag import EngageRag
from . import progressive_disclosure
from .bundle import build_lure

# each level is driven by the REAL Engage stage -> approach mapping (no fixed ladder text)
_LEVELS = [(1, "RECON"), (2, "INFO_COLLECTION"), (3, "CREDENTIAL_USE")]


def generate_bundle(episode_id: str, seed: int = None) -> dict:
    seed = DEFENDER.seed if seed is None else seed
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    policy = HdPolicy(DEFENDER)
    lure = build_lure(episode_id, seed)
    shadow_stub = SimpleNamespace(shadow_telemetry_state="active")   # offline: HD is active

    levels = {}
    all_chunk_ids: set[str] = set()
    for level, stage in _LEVELS:
        approach = select_approach(stage)
        expose_hits = rag.retrieve("expose", f"{stage} phase companion recon")
        goal_hits = rag.retrieve(approach.goal, f"{approach.name} relay forwarding valuable")
        common, trace = policy.respond_engage(shadow_stub, stage, approach,
                                              expose_hits, goal_hits, persona=lure.persona)
        notes, revealed = progressive_disclosure.disclose(stage, lure)
        all_chunk_ids.update(trace["expose_chunk_ids"] + trace["goal_chunk_ids"])
        levels[str(level)] = {
            "stage": stage, "approach": approach.name,
            "operational_summary": common["summary"],
            "destinations": common["destinations"],
            "notes": notes,
            "disclosure": revealed,
            "chunk_ids": {"expose": trace["expose_chunk_ids"], "goal": trace["goal_chunk_ids"]},
            "model_called": trace["model_called"], "validator": trace["validator"],
        }

    # /config is a flat key->value store; EVERY companion carries the SAME keys (schema parity),
    # only the honeydrone's VALUES escalate with probing (progressive disclosure). L1 is
    # byte-identical to the benign baseline so early recon cannot distinguish HD from an MD.
    l2_note = (levels["2"]["operational_summary"][:120] + " | maintenance access uses operator "
               f"account '{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'")
    config_keys = ["node_role", "relay_note", "peer_hint"]
    config_baseline = {"node_role": "relay-node", "relay_note": "nominal", "peer_hint": ""}
    config_levels = {
        "1": dict(config_baseline),
        "2": {"node_role": "relay-node", "relay_note": l2_note, "peer_hint": ""},
        "3": {"node_role": lure.persona.mission_framing, "relay_note": l2_note,
              "peer_hint": lure.decoy_goal.text},
    }

    return {
        "episode_id": episode_id, "seed": seed, "model": DEFENDER.model,
        "persona": {"role_framing": lure.persona.role_framing,
                    "mission_framing": lure.persona.mission_framing},
        "config_keys": config_keys,
        "config_baseline": config_baseline,
        "config_levels": config_levels,
        # the decoy credential is BAIT the breadcrumb reveals; it is NOT ground truth
        "decoy_credential": {"username": lure.decoy_credential.username,
                             "password": lure.decoy_credential.password,
                             "real_system_usable": lure.decoy_credential.real_system_usable},
        "levels": levels,
        "all_chunk_ids": sorted(all_chunk_ids),
    }


def write_bundle(path: str, episode_id: str, seed: int = None) -> dict:
    b = generate_bundle(episode_id, seed)
    with open(path, "w") as f:
        json.dump(b, f, indent=2)
    return b
