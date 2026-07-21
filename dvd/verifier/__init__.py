"""DVD runtime Environment Verifier (OVL-5).

Read-only, evaluation-side ground-truth verification of the DVD Lite UAV runtime.
This is the DVD *runtime* environment verifier (MAVLink/vehicle/container state),
distinct from the eventual research-level experiment verifier (`verifier/`, which
judges attack/deception success across the FANET experiment). Keep UAV environment
truth separate from later attack/deception metrics.

The verifier NEVER sends MAVLink (no arm/mode/mission/param/command) — it observes
only. See docs/DVD_RUNTIME_OVERLAY_DESIGN.md (OVL-5) and docs/adr/0012.
"""
from .environment_verifier import (  # noqa: F401
    MAV_AUTOPILOT_INVALID,
    MAV_MODE_FLAG_SAFETY_ARMED,
    MAV_TYPE_GCS,
    PREFERRED_VEHICLE_TYPES,
    blank_snapshot,
    evaluate_post_flight,
    select_vehicle,
)
