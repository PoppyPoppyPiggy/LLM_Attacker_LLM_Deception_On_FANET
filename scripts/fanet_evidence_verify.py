#!/usr/bin/env python3
"""Re-hash every sealed stage of a run. `make fanet-evidence-verify RUN_ID=<id>`

A stage directory is complete when `MANIFEST.sha256` lists every file in it and every digest
still matches. This walks `logs/wf/<run_id>/<stage>/<attempt_id>/` and reports missing, extra
and changed files per stage. An UNSEALED stage is a finding, not an omission: it means the
directory was written and never closed, so nothing can be said about what it contains.

It reads. It never writes into the run it is checking — a verifier that repairs its subject
cannot report that the subject was broken.
"""
from __future__ import annotations

import argparse
import json
import sys

import fanet_probe as fp
import wf_evidence as ev


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    root = ev.ROOT / a.run_id
    if not root.is_dir():
        print(f"RESULT=FANET-EVIDENCE:FAILED (no such run {a.run_id} under {ev.ROOT})")
        return 2

    stages = []
    for stage in sorted(p for p in root.iterdir() if p.is_dir()):
        for attempt in sorted(p for p in stage.iterdir() if p.is_dir()):
            r = ev.verify(attempt)
            stages.append({"stage": stage.name, "attempt": attempt.name, **r})
    # Files sitting directly under the run root belong to no stage. They are reported rather
    # than folded in: the append-only guarantee is a property of the stage layout, and a file
    # outside it has none of it.
    loose = sorted(p.name for p in root.iterdir() if p.is_file())

    ok = bool(stages) and all(s.get("intact") for s in stages)
    out = {"run_id": a.run_id, "root": str(root), "stages": stages,
           "loose_files_outside_any_stage": loose,
           "stages_total": len(stages),
           "stages_intact": sum(1 for s in stages if s.get("intact")),
           "stages_unsealed": [f"{s['stage']}/{s['attempt']}" for s in stages
                               if not s.get("sealed")],
           "EVIDENCE_INTEGRITY_VERDICT": "PASS" if ok else "FAIL"}

    if a.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"FANET evidence verify   run_id={a.run_id}")
        for s in stages:
            mark = "ok  " if s.get("intact") else "FAIL"
            print(f"  {mark} {s['stage']}/{s['attempt']}  files={s.get('files')} "
                  f"missing={s.get('missing')} extra={s.get('extra')} "
                  f"changed={s.get('changed')}" + ("" if s.get("sealed") else "  UNSEALED"))
        if loose:
            print(f"  note: {len(loose)} file(s) directly under the run root are outside the "
                  f"stage layout and carry no manifest: {loose[:8]}")

    print(f"\nVERIFY target=fanet-evidence-verify ts={fp.now_iso()}")
    print(f"  stages={out['stages_total']} intact={out['stages_intact']} "
          f"unsealed={len(out['stages_unsealed'])}")
    print(f"EVIDENCE={root}")
    print(f"RESULT=FANET-EVIDENCE:{out['EVIDENCE_INTEGRITY_VERDICT']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
