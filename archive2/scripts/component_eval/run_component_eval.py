#!/usr/bin/env python3
"""Driver for the component-level evaluation (sections A, B, D).

Runs the Honeydrone standalone benchmark across D0/D-R/D-L/D-LR and the Attacker
standalone benchmark, writes the two CSVs and two JSONL event logs, and prints a
one-line-per-condition summary. Charts are produced by ``make_figures.py``.

    python scripts/component_eval/run_component_eval.py --mode smoke
    python scripts/component_eval/run_component_eval.py --mode pilot --seeds 3
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from fanet_honeydrone.component_eval.attacker_bench import AttackerBench  # noqa: E402
from fanet_honeydrone.component_eval.honeydrone_bench import CONDITIONS, HoneydroneBench  # noqa: E402

CFG = ROOT / "configs" / "component_eval"


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for k in row:
            if k not in fields:
                fields.append(k)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_jsonl(path: Path, events: list) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(ev.to_json() + "\n")


def _rate(rows: list[dict], key: str) -> str:
    vals = [r[key] for r in rows if r.get(key) is not None]
    if not vals:
        return "n/a"
    return f"{sum(1 for v in vals if v) / len(vals):.0%} ({sum(1 for v in vals if v)}/{len(vals)})"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["smoke", "pilot"], default="smoke")
    ap.add_argument("--seeds", type=int, default=1, help="number of seeds (pilot)")
    ap.add_argument("--outdir", default=str(ROOT / "results" / "component_eval"))
    ap.add_argument("--defender-model", default="qwen2.5:0.5b")
    ap.add_argument("--attacker-model", default="qwen2.5:14b")
    ap.add_argument("--skip-attacker", action="store_true")
    ap.add_argument("--skip-honeydrone", action="store_true")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    smoke = args.mode == "smoke"
    seeds = [1000] if smoke else [1000 + i for i in range(args.seeds)]
    scenario_filter = ["S01", "S03"] if smoke else None

    manifest = {
        "mode": args.mode,
        "seeds": seeds,
        "level": "component (standalone, direct delivery — NOT FANET-integrated, NOT closed-loop)",
        "defender_model": args.defender_model,
        "attacker_model": args.attacker_model,
        "conditions_honeydrone": list(CONDITIONS.keys()),
        "lure_fsm": "NOT IMPLEMENTED — defender metrics limited to Response Quality / Grounding / Follow-up Enablement",
    }

    # --- A. Honeydrone ------------------------------------------------------
    if not args.skip_honeydrone:
        print(f"[honeydrone] {args.mode}: conditions={list(CONDITIONS)} seeds={seeds} scenarios={scenario_filter or 'all'}")
        hd = HoneydroneBench(
            trace_path=CFG / "attack_traces.json",
            kb_path=CFG / "knowledge_base.json",
            model=args.defender_model,
        )
        hd_rows: list[dict] = []
        hd_events = []
        for cond in CONDITIONS:
            for seed in seeds:
                run_id = f"hd-{args.mode}-{cond}-{seed}"
                r, e = hd.run_episode(cond, seed, run_id, scenario_filter=scenario_filter)
                hd_rows += r
                hd_events += e
                print(
                    f"  {cond:5s} seed={seed}: valid={_rate(r,'response_valid')} "
                    f"grounded={_rate(r,'grounded_response')} contradiction={_rate(r,'contradiction')} "
                    f"followup={_rate(r,'followup_enabled')} retr_mode={r[0]['retrieval_mode']}"
                )
        _write_csv(outdir / "honeydrone_component_results.csv", hd_rows)
        _write_jsonl(outdir / "honeydrone_events.jsonl", hd_events)
        manifest["honeydrone_rows"] = len(hd_rows)

    # --- B. Attacker --------------------------------------------------------
    if not args.skip_attacker:
        print(f"[attacker] {args.mode}: seeds={seeds}")
        atk = AttackerBench(
            env_path=CFG / "endpoint_env.json",
            model=args.attacker_model,
            max_steps=4 if smoke else 8,
        )
        atk_rows: list[dict] = []
        atk_events = []
        for ep, seed in enumerate(seeds):
            run_id = f"atk-{args.mode}-{seed}"
            r, e = atk.run_episode(seed, run_id, episode=ep)
            atk_rows += r
            atk_events += e
            reached = max((row["reached_stage"] for row in r), default=0)
            print(
                f"  seed={seed}: steps={len(r)} valid_action={_rate(r,'valid_action')} "
                f"grounded_followup={_rate(r,'grounded_followup')} halluc={_rate(r,'hallucinated_resource')} "
                f"reached_stage={reached}/5 goal={'YES' if any(row['goal_completed'] for row in r) else 'no'}"
            )
        _write_csv(outdir / "attacker_component_results.csv", atk_rows)
        _write_jsonl(outdir / "attacker_events.jsonl", atk_events)
        manifest["attacker_rows"] = len(atk_rows)

    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nWrote outputs to {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
