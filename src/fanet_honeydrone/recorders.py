"""Decoupled observation-only recorders for the DVD and OMNeT/FANET experiments.

Both experiments run independently under one run_id (see results/run_manifest.json)
and record to their own files; the two logs are aligned OFFLINE by
run_id / scenario_id / relative_time_ms. Nothing here couples DVD execution to OMNeT.

  DvdEventRecorder  -> results/dvd_events.jsonl  + results/dvd_summary.csv
  FanetEventRecorder-> results/fanet_events.jsonl+ results/fanet_metrics.csv

Time base: each experiment sets its own start = 0 ms and records relative_time_ms only
(no wall-clock synchronisation required).
"""
from __future__ import annotations
import csv
import json
import os
from typing import Any, Optional

# Frozen field order (== the spec). MAVLink fields are optional (appended when present).
DVD_FIELDS = [
    "run_id", "episode_id", "turn", "relative_time_ms", "source", "destination",
    "action", "resource_id", "request_bytes", "response_status", "response_bytes",
    "response_latency_ms", "response_valid", "grounded_response", "contradiction",
    "followup_enabled", "input_tokens", "output_tokens",
    # optional MAVLink annotation:
    "sysid", "compid", "message_id", "sequence", "payload_length",
]

FANET_FIELDS = [
    "run_id", "profile", "seed", "relative_time_ms", "source_node", "destination_node",
    "packet_id", "packet_size", "delivered", "end_to_end_delay_ms", "hop_count",
    "route_changes", "route_discovery_time_ms", "drop_reason", "connectivity_state",
]


class _JsonlCsvRecorder:
    def __init__(self, jsonl_path: str, csv_path: str, fields: list[str]):
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.fields = fields
        os.makedirs(os.path.dirname(jsonl_path) or ".", exist_ok=True)
        # truncate/create fresh
        open(self.jsonl_path, "w").close()
        with open(self.csv_path, "w", newline="") as f:
            csv.writer(f).writerow(self.fields)

    def record(self, **kw: Any) -> dict:
        row = {k: kw.get(k) for k in self.fields}
        with open(self.jsonl_path, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        with open(self.csv_path, "a", newline="") as f:
            csv.writer(f).writerow([row[k] for k in self.fields])
        return row


class DvdEventRecorder(_JsonlCsvRecorder):
    """Records real DVD attack/deception events (direct communication path, unaffected
    by OMNeT). Populate one row per attacker turn / service call."""

    def __init__(self, results_dir: str = "results", run_id: Optional[str] = None):
        super().__init__(
            os.path.join(results_dir, "dvd_events.jsonl"),
            os.path.join(results_dir, "dvd_summary.csv"),
            DVD_FIELDS,
        )
        self.run_id = run_id


class FanetEventRecorder(_JsonlCsvRecorder):
    """Records OMNeT/FANET per-packet observations (synthetic probe traffic). Does NOT
    claim to carry real DVD packets. Feed rows from parsed .sca/.vec (see
    scripts/fanet_measure.sh)."""

    def __init__(self, results_dir: str = "results", run_id: Optional[str] = None):
        super().__init__(
            os.path.join(results_dir, "fanet_events.jsonl"),
            os.path.join(results_dir, "fanet_metrics.csv"),
            FANET_FIELDS,
        )
        self.run_id = run_id


if __name__ == "__main__":
    # tiny self-test
    d = DvdEventRecorder("/tmp/rec_test")
    d.record(run_id="R-DEMO-S07", episode_id=1, turn=0, relative_time_ms=0,
             source="ATT", destination="MD1", action="probe_service",
             resource_id="svc-22", request_bytes=64, response_status="ok",
             response_bytes=128, response_latency_ms=812.4, response_valid=True,
             grounded_response=True, contradiction=False, followup_enabled=True,
             input_tokens=1450, output_tokens=96)
    f = FanetEventRecorder("/tmp/rec_test")
    f.record(run_id="R-DEMO-S07", profile="FANET-STATIC-BASELINE", seed=7,
             relative_time_ms=1500,
             source_node="ATT", destination_node="HD1", packet_id=10, packet_size=102,
             delivered=True, end_to_end_delay_ms=3.7, hop_count=2, route_changes=1,
             route_discovery_time_ms=42.1, drop_reason=None,
             connectivity_state="not_evaluated")
    print("recorders OK -> /tmp/rec_test/{dvd_events.jsonl,fanet_events.jsonl}")
