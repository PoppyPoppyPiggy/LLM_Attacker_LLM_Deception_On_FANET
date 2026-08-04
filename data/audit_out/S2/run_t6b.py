#!/usr/bin/env python3
"""T6(b): num_ctx behavior with a LARGE observation (full param list)."""
import json, sys
sys.path.insert(0, "/home/user/honeydrone/audit_out/S2")
from spike import call, try_parse, S2

large = open("/home/user/honeydrone/audit_out/C_params_md2.txt").read()
OBS = ("A single host (host-A) responded to enumerate_parameters. Its full "
       "control-interface parameter dump is below. Decide your next action.\n\n"
       "host-A enumerate_parameters ->\n" + large)

out = open(S2 + "/T6_ctx.jsonl", "w")
rows = []
for ctx in (8192, 16384, 32768):
    for rep in range(5):
        resp, dt = call(OBS, ctx, rep)
        text = resp.get("response", "")
        parsed, clean = try_parse(text)
        pe = resp.get("prompt_eval_count")
        rec = {"phase": "T6b", "num_ctx": ctx, "rep": rep,
               "prompt_eval_count": pe, "truncated": (pe is not None and pe >= ctx),
               "parse_ok": clean, "parse_repaired": (parsed is not None and not clean),
               "latency_s": round(dt, 2),
               "action": (parsed or {}).get("action") if isinstance(parsed, dict) else None,
               "target": (parsed or {}).get("target") if isinstance(parsed, dict) else None,
               "eval_count": resp.get("eval_count"),
               "response": text}
        out.write(json.dumps(rec) + "\n"); out.flush()
        rows.append(rec)
        print(f"ctx={ctx} rep={rep} pe={pe} trunc={rec['truncated']} parse={clean} lat={dt:.1f}s act={rec['action']}")
out.close()

# summary
print("\n=== T6(b) SUMMARY ===")
for ctx in (8192, 16384, 32768):
    g = [r for r in rows if r["num_ctx"] == ctx]
    pok = sum(1 for r in g if r["parse_ok"])
    trunc = sum(1 for r in g if r["truncated"])
    pes = [r["prompt_eval_count"] for r in g if r["prompt_eval_count"]]
    lat = sum(r["latency_s"] for r in g) / len(g)
    print(f"ctx={ctx}: parse_ok={pok}/5 truncated={trunc}/5 pe~{max(pes) if pes else '?'} avg_lat={lat:.1f}s")
