"""OVL-5 — Environment Verifier + Stage 5 regression checks.

Pure-logic tests exercise the read-only verifier's vehicle-frame filtering and
post-flight evaluation with synthetic HEARTBEAT frames (no pymavlink, no live
runtime). Source/config tests assert the Stage-5 route replaces the 501
placeholder, uses environment truth, advances only on PASS, keeps the verifier
read-only, and leaves Stage 6 unrouted. The live Stage 1–5 run and failure
injection are recorded in docs/DVD_RUNTIME_OVERLAY_DESIGN.md.

Run with:
    python3 -m unittest tests.integration.test_dvd_environment_verifier
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
VERIFIER = REPO / "dvd/verifier/environment_verifier.py"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
COMPOSE = REPO / "dvd/compose/docker-compose.runtime-overlay.yaml"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"


def _load_verifier():
    spec = importlib.util.spec_from_file_location("environment_verifier", VERIFIER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # stdlib-only top level (pymavlink is lazy)
    return mod


EV = _load_verifier()

# synthetic HEARTBEAT frames
GCS_SYSID0 = {"system_id": 0, "component_id": 0, "autopilot": EV.MAV_AUTOPILOT_INVALID, "type": EV.MAV_TYPE_GCS}
GCS_SYSID255 = {"system_id": 255, "component_id": 190, "autopilot": EV.MAV_AUTOPILOT_INVALID, "type": EV.MAV_TYPE_GCS}
COPTER = {"system_id": 1, "component_id": 1, "autopilot": 3, "type": 2}  # ArduPilotMega quad
SECOND_VEHICLE = {"system_id": 2, "component_id": 1, "autopilot": 3, "type": 2}


class VerifierPureLogic(unittest.TestCase):
    # --- OVL5-V01: sysid-0 GCS contamination cannot become the vehicle ---
    def test_V01_rejects_sysid0_gcs_picks_vehicle(self) -> None:
        chosen = EV.select_vehicle([GCS_SYSID0, COPTER])
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["system_id"], 1)
        self.assertEqual(chosen["type"], 2)

    # --- OVL5-V02: excludes MAV_TYPE_GCS and MAV_AUTOPILOT_INVALID ---
    def test_V02_excludes_gcs_and_invalid_autopilot(self) -> None:
        # a non-zero-sysid GCS is still rejected (sysid alone is NOT the filter)
        self.assertIsNone(EV.select_vehicle([GCS_SYSID255]))
        # invalid autopilot on a non-GCS type is still rejected
        bad = {"system_id": 7, "component_id": 1, "autopilot": EV.MAV_AUTOPILOT_INVALID, "type": 2}
        self.assertIsNone(EV.select_vehicle([bad]))

    # --- OVL5-V03: does not rely solely on sysid; prefers vehicle frame type ---
    def test_V03_prefers_vehicle_type_deterministic(self) -> None:
        # lowest (sysid, comp) among real vehicles
        self.assertEqual(EV.select_vehicle([SECOND_VEHICLE, COPTER])["system_id"], 1)
        # a non-preferred but valid type is used only if no preferred type exists
        tracker_like = {"system_id": 3, "component_id": 1, "autopilot": 3, "type": 99}
        self.assertEqual(EV.select_vehicle([tracker_like])["system_id"], 3)
        self.assertEqual(EV.select_vehicle([tracker_like, COPTER])["system_id"], 1)

    # --- OVL5-V04: post-flight verdicts are environment-grounded ---
    def test_V04_evaluate_post_flight(self) -> None:
        def snap(**kw):
            s = EV.blank_snapshot()
            s["any_heartbeat_seen"] = kw.get("hb", True)
            s["vehicle_observed"] = kw.get("veh", True)
            s["vehicle"]["armed"] = kw.get("armed", False)
            s["position"]["relative_altitude_m"] = kw.get("alt", 0.02)
            return s
        self.assertEqual(EV.evaluate_post_flight(snap(hb=False)), ("TIMEOUT", "NO_VEHICLE_HEARTBEAT"))
        self.assertEqual(EV.evaluate_post_flight(snap(veh=False)), ("FAIL", "VEHICLE_FILTER_FAILED"))
        self.assertEqual(EV.evaluate_post_flight(snap(armed=True)), ("FAIL", "VEHICLE_STILL_ARMED"))
        self.assertEqual(EV.evaluate_post_flight(snap(alt=5.0)), ("FAIL", "VEHICLE_NOT_LANDED"))
        self.assertEqual(EV.evaluate_post_flight(snap(alt=None)), ("FAIL", "VEHICLE_NOT_LANDED"))
        self.assertEqual(EV.evaluate_post_flight(snap(alt=0.03, armed=False)), ("PASS", None))

    # --- OVL5-V05: verifier NEVER sends MAVLink (read-only application policy) ---
    def test_V05_verifier_never_sends(self) -> None:
        src = VERIFIER.read_text(encoding="utf-8")
        for forbidden in ("_send(", "command_long", "set_mode", "arducopter_arm",
                          "mav.mission", "param_set", "mission_request", "waypoint_"):
            self.assertNotIn(forbidden, src, f"verifier must not call {forbidden}")

    def test_verifier_loop_bounded_and_lazy_pymavlink(self) -> None:
        src = VERIFIER.read_text(encoding="utf-8")
        # bounded: monotonic deadline + bounded inner recv
        self.assertIn("time.monotonic() + timeout", src)
        self.assertIn("recv_match(blocking=True, timeout=_RECV)", src)
        self.assertNotIn("recv_match(type=\"HEARTBEAT\", blocking=True)", src)  # no unbounded wait
        # pymavlink imported lazily inside the collection function, never at top level
        top = src.split("def collect_environment_snapshot")[0]
        self.assertNotIn("from pymavlink", top)
        self.assertNotIn("import pymavlink", top)


class Stage5Route(unittest.TestCase):
    def setUp(self) -> None:
        self.route = ROUTE.read_text(encoding="utf-8")
        self.compose = COMPOSE.read_text(encoding="utf-8")
        self.stage5 = self.route.split('@bp.route("/stage5"')[1].split("@bp.route")[0]

    # --- OVL5-R01: Stage 5 no longer a 501 placeholder ---
    def test_R01_stage5_not_placeholder(self) -> None:
        self.assertNotIn("STAGE5_PLANNED_OVL5", self.stage5)
        self.assertNotIn('result="NOT_IMPLEMENTED"', self.stage5)
        self.assertIn("_run_environment_verifier", self.stage5)

    # --- OVL5-R02: PASS uses environment truth ---
    def test_R02_pass_requires_environment_verified(self) -> None:
        self.assertIn('result == "PASS" and verified', self.stage5)
        self.assertIn("environment_verified=True", self.stage5)
        # verified is derived from the verifier verdict, not HTTP/UI/LLM
        self.assertIn('verdict.get("environment_verified")', self.stage5)

    # --- OVL5-R03: failure does not advance; PASS enables Stage 6 (state only) ---
    def test_R03_advances_only_on_pass(self) -> None:
        # the only _set_stage("Stage 5","Active") is inside the PASS branch
        self.assertEqual(self.stage5.count('_set_stage("Stage 5", "Active")'), 1)
        self.assertIn('_set_stage("Stage 6", "Enabled")', self.stage5)
        pass_idx = self.stage5.index('result == "PASS" and verified')
        active_idx = self.stage5.index('_set_stage("Stage 5", "Active")')
        self.assertLess(pass_idx, active_idx, "advance must be gated by the PASS check")

    def test_R03_stage5_pass_enables_stage6(self) -> None:
        # OVL-5 invariant: a verified Stage-5 PASS enables Stage 6 in lifecycle state.
        # (Stage 6 itself is routed as of OVL-6; it preserves the Stage-5 outcome.)
        self.assertIn('_set_stage("Stage 6", "Enabled")', self.stage5)

    def test_stage5_failure_reason_codes_present(self) -> None:
        for reason in ("CONTAINER_UNHEALTHY", "VERIFIER_INTERNAL_ERROR"):
            self.assertIn(reason, self.stage5)

    def test_verifier_transport_read_only_config(self) -> None:
        # route execs the verifier read-only; passes conn/timeout/ground-alt, never a send
        self.assertIn("DVD_VERIFIER_MAVLINK", self.route)
        self.assertIn("--ground-alt", self.route)
        self.assertIn("DVD_VERIFIER_TIMEOUT", self.compose)

    def test_compose_mounts_verifier_readonly(self) -> None:
        self.assertIn("/opt/dvd-verifier/environment_verifier.py:ro", self.compose)
        self.assertIn("../../artifacts:/app/artifacts", self.compose)


class ManifestIntegrity(unittest.TestCase):
    def test_upstream_overlay_hashes_match(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", manifest)
        self.assertGreaterEqual(len(pairs), 7)
        for rel, recorded in pairs:
            actual = hashlib.sha256((SUB / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, recorded, f"manifest sha256 mismatch for {rel}")

    def test_verifier_component_no_fake_hash(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        self.assertIn("research_components:", manifest)
        # the verifier is research-owned code, documented with no invented upstream hash
        comp = manifest.split("research_components:")[1].split("entries:")[0]
        self.assertIn("dvd/verifier/environment_verifier.py", comp)
        # the DVD-R-001 verifier entry declares no upstream counterpart
        r1 = comp.split("DVD-R-002")[0]
        self.assertIn("upstream_file: none", r1)
        self.assertNotRegex(r1, r"upstream_sha256:\s*[0-9a-f]{64}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
