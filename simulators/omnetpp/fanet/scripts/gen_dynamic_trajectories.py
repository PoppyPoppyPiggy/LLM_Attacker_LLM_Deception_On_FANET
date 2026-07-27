#!/usr/bin/env python3
"""LAB-V1.1 — deterministic generator for the dynamic-profile BonnMotion trajectories (N1, N3).

Writes to simulators/omnetpp/fanet/generated/ (gitignored). Trajectories are deterministic functions of the
node geometry + the 250 m comm range (N1-1), NOT tuned to any treatment outcome. OMNeT++/INET then executes the
mobility and the AODV routing produces the actual reachability dynamics (Python only writes the mobility input).

N1 EDGE INSTABILITY: MD1 oscillates across the 250 m ATT edge over [10,42] s -> frequent ATT<->MD1 route flaps
                     (bounded degradation; connectivity generally retained via the rest of the T3 mesh).
N3 PARTIAL PARTITION: HD1 leaves range entirely for a sustained window [18,28] s then returns -> one sustained
                      ATT->HD1 outage + recovery (the rest of the swarm stays reachable).
"""
from __future__ import annotations

import math
import pathlib

HERE = pathlib.Path(__file__).resolve().parents[1]
GEN = HERE / "generated"
ATT = (300, 0)
COMM_RANGE = 250  # m (N1-1)


def _d(p, q):
    return round(math.hypot(p[0] - q[0], p[1] - q[1]), 1)


def gen_n1():
    """MD1 alternates IN(219 m)/OUT(272 m) each 1 s over [10,42] -> edge flapping."""
    IN, OUT = (140, 150), (110, 195)
    assert _d(ATT, IN) < COMM_RANGE < _d(ATT, OUT), (_d(ATT, IN), _d(ATT, OUT))
    wp = ["0 140 150 50", "10 140 150 50"]
    t = 10
    while t < 42:
        t += 1; wp.append("%d %d %d 50" % (t, OUT[0], OUT[1]))
        t += 1; wp.append("%d %d %d 50" % (t, IN[0], IN[1]))
    wp.append("45 140 150 50")
    (GEN / "n1_md1_edge.bonnmotion").write_text(" ".join(wp) + "\n")
    return {"IN_dist": _d(ATT, IN), "OUT_dist": _d(ATT, OUT)}


def gen_n3():
    """HD1 fully isolated [18,28] then recovers -> sustained ATT->HD1 partition + recovery.
    FAR must be >250 m from every node yet inside the 600x600 constraint area (BonnMotion bound)."""
    FAR = (595, 150)
    for other in (ATT, (140, 150), (300, 300), (210, 450), (390, 450), (300, 600)):
        assert _d(other, FAR) > COMM_RANGE, (other, _d(other, FAR))
    assert 0 <= FAR[0] <= 600 and 0 <= FAR[1] <= 600
    wp = ["0 460 150 50", "16 460 150 50", "18 595 150 50", "28 595 150 50", "30 460 150 50", "45 460 150 50"]
    (GEN / "n3_hd1_partition.bonnmotion").write_text(" ".join(wp) + "\n")
    return {"FAR_dist_ATT": _d(ATT, FAR), "partition_window_s": [18, 28]}


def main():
    GEN.mkdir(parents=True, exist_ok=True)
    import json
    print(json.dumps({"n1": gen_n1(), "n3": gen_n3()}))


if __name__ == "__main__":
    main()
