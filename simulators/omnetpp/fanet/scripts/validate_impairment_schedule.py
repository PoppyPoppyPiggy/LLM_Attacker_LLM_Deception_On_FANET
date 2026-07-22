#!/usr/bin/env python3
"""N1-3 — validate a FANET impairment schedule against its schema + derivation invariants.

Schema:   docs/schemas/fanet_impairment_schedule.schema.json
Invariants (ADR 0014 / spec §6-§8):
  * provenance present for DERIVED schedules (simulation_run_id + configuration_hash non-null)
  * per-pair windows monotonic, non-overlapping, start <= end
  * loss/reorder/dup/corrupt probabilities in [0, 1]; delay/jitter >= 0; bandwidth > 0
  * link_up False  => loss_probability == 1.0     (down link => total loss)
  * route_available False => loss_probability == 1.0  (no end-to-end route => total loss)
  * MISSING MEASUREMENTS NOT SILENTLY ZEROED: an omnetpp_trace_derived window that is up+routed
    must leave delay_ms / jitter_ms / loss_probability / bandwidth_kbps NULL, never 0 (§8)
  * synthetic magnitudes only under derivation_method == "synthetic_validation"

Exit non-zero on any violation.

Usage: validate_impairment_schedule.py <schedule.json> [--schema docs/schemas/fanet_impairment_schedule.schema.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import jsonschema

REPO = pathlib.Path(__file__).resolve().parents[4]
DEFAULT_SCHEMA = REPO / "docs/schemas/fanet_impairment_schedule.schema.json"


def validate(schedule, schema):
    errors = []
    try:
        jsonschema.validate(schedule, schema)
    except jsonschema.ValidationError as e:
        return ["schema: %s (at %s)" % (e.message, "/".join(map(str, e.absolute_path)))]

    method = schedule["derivation_method"]
    variant = schedule["variant"]
    prov = schedule["provenance"]

    if method == "omnetpp_trace_derived":
        if not prov.get("simulation_run_id"):
            errors.append("provenance.simulation_run_id required for a derived schedule")
        if not prov.get("configuration_hash"):
            errors.append("provenance.configuration_hash required for a derived schedule")

    by_pair = {}
    for i, r in enumerate(schedule["records"]):
        by_pair.setdefault((r["src_node"], r["dst_node"]), []).append((i, r))

        if r["timestamp_end"] < r["timestamp_start"]:
            errors.append("record %d: timestamp_end < timestamp_start" % i)

        for f in ("loss_probability", "reorder_probability", "duplicate_probability",
                  "corrupt_probability"):
            v = r.get(f)
            if v is not None and not (0.0 <= v <= 1.0):
                errors.append("record %d: %s=%r out of [0,1]" % (i, f, v))
        for f in ("delay_ms", "jitter_ms"):
            v = r.get(f)
            if v is not None and v < 0:
                errors.append("record %d: %s=%r < 0" % (i, f, v))
        if r.get("bandwidth_kbps") is not None and r["bandwidth_kbps"] <= 0:
            errors.append("record %d: bandwidth_kbps must be > 0" % i)

        if not r["link_up"] and r["loss_probability"] != 1.0:
            errors.append("record %d: link down but loss_probability != 1.0" % i)
        if not r["route_available"] and r["loss_probability"] != 1.0:
            errors.append("record %d: route unavailable but loss_probability != 1.0" % i)

        if r["derivation_method"] == "omnetpp_trace_derived" and r["link_up"] and r["route_available"]:
            for f in ("delay_ms", "jitter_ms", "loss_probability", "bandwidth_kbps"):
                if r.get(f) == 0 or r.get(f) == 0.0:
                    errors.append("record %d: derived up+routed window has %s=0 "
                                  "(missing measurement must be null, not zeroed)" % (i, f))
        if r["derivation_method"] not in ("omnetpp_trace_derived", "synthetic_validation"):
            errors.append("record %d: unknown derivation_method" % i)

    # per-pair monotonic + non-overlapping
    for pair, recs in by_pair.items():
        prev_end = None
        for _, r in sorted(recs, key=lambda x: x[1]["timestamp_start"]):
            if prev_end is not None and r["timestamp_start"] < prev_end - 1e-9:
                errors.append("pair %s: overlapping windows near t=%s" % (pair, r["timestamp_start"]))
            prev_end = r["timestamp_end"]

    if variant == "I0" and schedule["records"]:
        errors.append("I0 must be a no-impairment control (0 records)")
    return errors


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("schedule")
    p.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    a = p.parse_args(argv)
    schedule = json.loads(pathlib.Path(a.schedule).read_text())
    schema = json.loads(pathlib.Path(a.schema).read_text())
    errors = validate(schedule, schema)
    if errors:
        for e in errors:
            sys.stderr.write("FAIL: %s\n" % e)
        print(json.dumps({"schedule": a.schedule, "valid": False, "errors": len(errors)}))
        return 1
    print(json.dumps({"schedule": a.schedule, "valid": True,
                      "variant": schedule["variant"], "records": len(schedule["records"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
