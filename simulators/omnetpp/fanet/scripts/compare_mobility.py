 #!/usr/bin/env python3
"""N1-2 — compare an M0 static run vs an M1 DVD-trajectory replay run.

Reads two run_manifest.json files (M0 baseline, M1 replay) and reports what the real
ArduPilot-driven movement changed: link transitions (M0 has none), AODV route repairs
toward MD1, steady-state mission-path differences, and per-flow PDR deltas. This is the
M0-vs-M1 evidence that the network effects come from the recorded trajectory, not chance.

Usage: compare_mobility.py <M0_run_dir> <M1_run_dir>
"""
from __future__ import annotations

import json
import pathlib
import sys


def _m(d):
    return json.loads((pathlib.Path(d) / "run_manifest.json").read_text())


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 2:
        raise SystemExit("usage: compare_mobility.py <M0_run_dir> <M1_run_dir>")
    m0, m1 = _m(argv[0]), _m(argv[1])
    pdr0, pdr1 = m0.get("flow_pdr", {}), m1.get("flow_pdr", {})
    cmp = {
        "m0_run": m0["simulation_run_id"], "m1_run": m1["simulation_run_id"],
        "m0_phase": m0["mobility_phase"], "m1_phase": m1["mobility_phase"],
        "m1_moving_node": m1.get("moving_node"),
        "m1_trajectory_source": m1.get("moving_node_trajectory_source"),
        "m0_link_transitions": len(m0.get("link_transitions") or []),
        "m1_link_transitions": m1.get("link_transitions") or [],
        "m0_route_repairs_to_MD1": len(m0.get("route_repairs") or []),
        "m1_route_repairs_to_MD1": m1.get("route_repairs") or [],
        "mission_paths": {"M0": m0.get("mission_paths_steady_state"),
                          "M1": m1.get("mission_paths_steady_state")},
        "flow_pdr_delta": {k: (round((pdr1.get(k) or 0) - (pdr0.get(k) or 0), 3))
                           for k in sorted(set(pdr0) | set(pdr1))},
        "no_partition": all((pdr1.get(f) or 0) > 0 for f in ("F1", "F2", "F3")),
    }
    json.dump(cmp, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
