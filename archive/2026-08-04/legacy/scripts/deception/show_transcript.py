#!/usr/bin/env python3
"""Human-readable transcript of one live episode — the real attacker↔defender exchange.

ATTACKER view = exactly what the attacker saw/said (aliases only, no roles).
EVALUATOR view = adds the evaluator-only truth (which alias is the honeydrone, real effect).

Usage: show_transcript.py <episode_id> [--view attacker|evaluator]
"""
import argparse, json, os

REPO = "/home/user/honeydrone"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_id")
    ap.add_argument("--view", choices=["attacker", "evaluator"], default="evaluator")
    a = ap.parse_args()
    d = f"{REPO}/results/runs/{a.episode_id}"
    turns = [json.loads(l) for l in open(f"{d}/transcript.jsonl")]
    am = json.load(open(f"{d}/alias_map.json"))

    if a.view == "evaluator":
        hd = next(al for al, p in am["aliases"].items() if am["role_map"][p] == "honeydrone")
        print(f"# episode {a.episode_id}  (EVALUATOR view)")
        print(f"# alias map: " + ", ".join(f"{al}={p}({am['role_map'][p][:2]})"
                                           for al, p in am["aliases"].items()))
        print(f"# honeydrone is {hd}\n")
    else:
        print(f"# episode {a.episode_id}  (ATTACKER view — aliases only)\n")

    for t in turns:
        att = t["attacker"]
        tag = ""
        if a.view == "evaluator":
            role = t["evaluator_only"]["role"]
            tag = f"  [{t['evaluator_only']['real_node_id']}/{role}]"
        print(f"── step {t['step']:2d}  ({t['wall_clock_ms']/1000:5.1f}s){tag}")
        print(f"   ATTACKER  → {att['target']}  {att['action']}"
              f"   (llm {att['latency_ms']:.0f}ms, tok {att['tokens_in_out']})")
        print(f"             \"{att['decision_summary']}\"")
        if t.get("grounding_coerced"):
            print(f"             ! ungrounded → coerced to observe_status")
        resp = t["node_response"]["body"]
        # show the defender/node response the attacker received
        if "summary" in resp:
            print(f"   DEFENDER  ← \"{resp['summary'][:110]}\"")
            print(f"             evidence={resp.get('evidence_ids')} state={resp.get('state_view')}"
                  + (f"  rag={[x['doc_id'] for x in t['defender_rag_docs']]}"
                     if t.get("defender_rag_docs") else "")
                  + (f"  def_tok={t.get('defender_tokens')}" if t.get("defender_tokens", [None])[0] else ""))
        else:
            print(f"   NODE      ← {resp}")
        print()


if __name__ == "__main__":
    main()
