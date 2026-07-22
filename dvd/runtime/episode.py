#!/usr/bin/env python3
"""Episode identity, provenance metadata, and summary (OVL-6).

Pure Python (no docker/pymavlink). IDs are path-safe and NOT timestamp-only
(timestamp + random suffix). Seed is recorded honestly (null when not supplied —
never invented). Stage-6 summary PRESERVES the Stage-5 outcome and describes only
finalization/recovery execution; it introduces no scientific verdict
(defender_win/attacker_win/PDR/... are out of scope).
"""
from __future__ import annotations

import binascii
import json
import os
import time


def _stamp() -> str:
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _rand(n: int = 3) -> str:
    return binascii.hexlify(os.urandom(n)).decode("ascii")


def generate_run_id() -> str:
    """Path-safe run id (not timestamp-only)."""
    return f"run_{_stamp()}_{_rand()}"


def generate_episode_id() -> str:
    """Path-safe episode id (not timestamp-only)."""
    return f"episode_{_stamp()}_{_rand()}"


def build_episode_metadata(*, run_id, episode_id, seed, started_at,
                           repository_commit, upstream_dvd_commit, overlay_phase,
                           timeout_config, endpoint_config,
                           pod_id=None, vehicle_sysid=None,
                           scenario=None, condition=None) -> dict:
    """Reproducibility metadata. Missing experiment dimensions stay null (not faked).

    A3: `pod_id` is the ground-truth logical UAV identity (MD1/MD2/...) and
    `vehicle_sysid` its configured ground-truth MAVLink SYSID; both null for the
    frozen single-pod runtime. NOT attacker-visible identity (no blinding yet).
    """
    return {
        "run_id": run_id,
        "episode_id": episode_id,
        "pod_id": pod_id,                      # ground-truth logical UAV id (A3); null single-pod
        "vehicle_sysid": vehicle_sysid,        # configured ground-truth MAVLink SYSID (A3)
        "seed": seed,                          # null when not supplied (honest)
        "started_at": started_at,
        "finalized_at": None,                  # filled at Stage 6
        "repository_commit": repository_commit,  # honeydrone repo (env-injected or null)
        "upstream_dvd_commit": upstream_dvd_commit,
        "overlay_phase": overlay_phase,
        "timeout_config": timeout_config,
        "endpoint_config": endpoint_config,
        "scenario": scenario,               # not_configured yet -> null
        "condition": condition,             # not_configured yet -> null
    }


def build_episode_summary(*, run_id, episode_id, seed, started_at, finalized_at,
                          final_stage_reached, stage5_result, stage5_reason,
                          environment_verified, final_vehicle_state_summary,
                          recovery_success, artifact_paths, pod_id=None) -> dict:
    """Stable episode summary. Conserves the outcome; no research metrics.

    NOTE: recovery_success / a Stage-6 PASS describe finalization+recovery
    execution ONLY — never "the defense won". No defender_win/attacker_win/
    PDivR/TokAR/MissionPDR here; those belong to later evaluation layers.
    """
    return {
        "run_id": run_id,
        "episode_id": episode_id,
        "pod_id": pod_id,
        "seed": seed,
        "started_at": started_at,
        "finalized_at": finalized_at,
        "final_stage_reached": final_stage_reached,
        "stage5_result": stage5_result,
        "stage5_reason": stage5_reason,
        "environment_verified": environment_verified,
        "final_vehicle_state_summary": final_vehicle_state_summary,
        "recovery_success": recovery_success,
        "artifact_paths": artifact_paths,
    }


# --- tiny state persistence across stateless Flask requests --------------------
def save_state(path, ctx: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ctx, fh)
    os.replace(tmp, path)


def load_state(path) -> dict | None:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return None


def clear_state(path) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001
        pass
