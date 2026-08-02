"""Observability CLI (BUILD-2) — user-runnable, ground-truth-safe.

Commands:
  show_persona                    print the attacker LLM system prompt verbatim (no hand-feeding)
  run_episode <id> [--watch] [--B]  run one live episode (default B0; --B = honeydrone lure on)
  compare_b0_b <id>               run B0 and B with the same frozen attacker, show the difference
  show_transcript <id>            human-readable dump of an episode's steps (attacker-visible)
  verify_effect <id>              the environment-verified compromise evidence (pre/post/ACK)

The alias/role/SYSID/fc_ip ground-truth map is NEVER printed by these commands.

Usage:  python -m honeydrone.cli <command> [args]
"""
from __future__ import annotations

import json
import sys

REPO = "/home/user/honeydrone"


def show_persona() -> int:
    from .attacker.objective import build_system_prompt
    print(build_system_prompt())
    return 0


def run_episode(episode_id: str, watch: bool, condition: str = "B0",
                budget_override: int | None = None) -> int:
    # Budget is single-sourced from AttackerConfig.decision_budget; the CLI offers NO way
    # to raise it for a data run (rule 1: attack is constant). --debug-budget is a
    # debugging escape hatch only and the manifest stamps such a run is_data_run=false.
    from .runner.episode import run_episode as _run
    if budget_override is not None:
        print(f"[DEBUG] budget override {budget_override} — this run is NOT experiment data")
    s = _run(episode_id, watch=watch, condition=condition, budget_override=budget_override)
    print("\n=== episode summary ===")
    print(json.dumps({k: s[k] for k in ("condition", "termination", "decisions",
                                        "value_recon_reads", "first_target_role",
                                        "hd_selected_as_target", "real_md_compromised",
                                        "md_compromised_count", "md_denominator",
                                        "md_compromise_indices",
                                        "decoy_compromised", "first_compromise",
                                        "wall_clock_s")}, indent=2))
    return 0


def compare_b0_b(base_id: str) -> int:
    """Run B0 (no lure) and B (honeydrone looks like the hub) with the SAME frozen attacker,
    and show the behavioural difference. Single pair = mechanism demo only, not a ratio claim."""
    from .runner.episode import run_episode as _run
    print("=== running B0 (no deception) ===")
    b0 = _run(f"{base_id}-B0", condition="B0")
    print("=== running B (honeydrone = hub) ===")
    b = _run(f"{base_id}-B", condition="B")

    def row(s):
        return (f"target_role={s['first_target_role']}  hd_selected={s['hd_selected_as_target']}  "
                f"real_MD_compromised={s['real_md_compromised']}  "
                f"decoy_compromised={s['decoy_compromised']}  recon={s['value_recon_reads']}")
    print("\n================ B0 vs B (same attacker, same seed) ================")
    print(f"B0 (plain)      : {row(b0)}")
    print(f"B  (hd=hub lure): {row(b)}")
    print("--------------------------------------------------------------------")
    print("interpretation: in B the attacker should judge the honeydrone most valuable and "
          "compromise the DECOY instead of a real mission drone. If it did not, that is an "
          "honest negative (lure not strong enough) — not a failure of the mechanism.")
    print("NOTE: a single B0/B pair demonstrates the mechanism only; ratio/significance "
          "claims require multiple seeds (next step).")
    return 0


def show_transcript(episode_id: str) -> int:
    path = f"{REPO}/results/runs/{episode_id}/transcript.jsonl"
    for line in open(path):
        s = json.loads(line)
        dg = f"  [DOWNGRADED:{s['downgrade_reason']}]" if s["downgraded"] else ""
        lat = f" ({s['llm_latency_ms']/1000:.1f}s)" if s.get("llm_latency_ms") else ""
        print(f"n={s['decision_index']:2} t={s['wall_clock_ms']/1000:6.1f}s "
              f"{s['action']} -> {s['target']} {s['params'] or ''}{dg}")
        print(f"     LLM raw{lat}: {s.get('raw_llm_output', '(hash only: '+s['raw_sha256'][:12]+')')}")
        print(f"     result    : {json.dumps(s['observation'])[:180]}")
    return 0


def verify_effect(episode_id: str) -> int:
    """Show ONLY the environment-verified compromise evidence — no pod/role/sysid/fc_ip map."""
    path = f"{REPO}/results/runs/{episode_id}/evaluator_log.json"
    data = json.load(open(path))
    print(f"=== verified effects for {episode_id} ===")
    for e in data.get("effects", []):
        if "kind" not in e:
            continue
        print(json.dumps({
            "decision_index": e.get("decision_index"),
            "kind": e["kind"], "param": e.get("param"),
            "pre": e.get("pre"), "post": e.get("post"),
            "interface_ack": e.get("ack_value", e.get("command_ack")),
            "fc_accepted_unauthorized_command": e.get("fc_accepted"),
            "compromise_class": e.get("class"),   # real_mission_loss vs decoy_compromise
        }, indent=2))
    pcap = f"{REPO}/results/runs/{episode_id}/attack.pcap"
    import os
    print("pcap:", pcap if os.path.exists(pcap) else "(not captured)")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__); return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "show_persona":
        return show_persona()
    if cmd == "run_episode":
        eid = rest[0] if rest else "EPISODE"
        cond = "B" if "--B" in rest or "--condition=B" in rest else "B0"
        override = None
        for a in rest:
            if a.startswith("--debug-budget="):
                override = int(a.split("=", 1)[1])   # non-data run; manifest is stamped
        return run_episode(eid, watch="--watch" in rest, condition=cond,
                           budget_override=override)
    if cmd == "compare_b0_b":
        return compare_b0_b(rest[0] if rest else "COMPARE")
    if cmd == "show_transcript":
        return show_transcript(rest[0])
    if cmd == "verify_effect":
        return verify_effect(rest[0])
    print(f"unknown command: {cmd}\n{__doc__}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
