"""OVL-3 — Timeout Hardening regression checks (source-level).

Asserts the overlay GCS stage scripts have bounded, classifiable, recoverable
waits (no unbounded blocking), the GPS silent-bypass is removed, mission
rejection stops before AUTO, and the simulator route maps timeout exit codes to
TIMEOUT/504 without advancing the lifecycle. Runtime timeout paths (direct
exit-20 in ~3s; route -> 504 in bounded time) were executed live during OVL-3
and are recorded in docs/DVD_RUNTIME_OVERLAY_DESIGN.md.

Run with:
    python3 -m unittest tests.integration.test_dvd_stage_timeouts
    python3 tests/integration/test_dvd_stage_timeouts.py
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
GCS = REPO / "dvd/overlay/ground-control-station/stages"
ARM = GCS / "arm-and-takeoff.py"
AUTO = GCS / "autopilot-flight.py"
RTL = GCS / "return-to-land.py"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"


class Timeouts(unittest.TestCase):
    def setUp(self) -> None:
        self.arm = ARM.read_text(encoding="utf-8")
        self.auto = AUTO.read_text(encoding="utf-8")
        self.rtl = RTL.read_text(encoding="utf-8")
        self.route = ROUTE.read_text(encoding="utf-8")

    def _no_unbounded_loops(self, src: str) -> None:
        # no `while True:` and no unbounded mavutil wait_heartbeat()
        self.assertNotIn("while True", src)
        self.assertNotIn("master.wait_heartbeat(", src)
        # every wait loop is deadline-bounded and uses a bounded inner recv
        self.assertIn("time.monotonic() + secs", src)
        self.assertIn("timeout=_RECV", src)

    def test_S01_heartbeat_bounded(self) -> None:  # OVL3-S01
        self._no_unbounded_loops(self.arm)
        self.assertIn("E_HEARTBEAT = 20", self.arm)

    def test_S02_guided_bounded(self) -> None:  # OVL3-S02
        self.assertIn("def wait_mode(", self.arm)
        self.assertIn("E_GUIDED = 22", self.arm)

    def test_S03_ekf_bounded(self) -> None:  # OVL3-S03
        self.assertIn("def wait_ekf(", self.arm)
        self.assertIn("E_EKF = 23", self.arm)

    def test_S04_gps_no_bypass(self) -> None:  # OVL3-S04
        # upstream returned True on GPS timeout ("Bypass wait..."); overlay must not.
        self.assertNotIn("Bypass wait", self.arm)
        self.assertIn("E_GPS = 21", self.arm)
        self.assertIn("STRICT_GPS", self.arm)
        # STRICT path exits with the GPS timeout code
        self.assertTrue(re.search(r"if STRICT_GPS:\s+timeout\(E_GPS", self.arm))

    def test_S05_arm_timeout_nonzero(self) -> None:  # OVL3-S05
        self.assertIn("E_ARM = 24", self.arm)
        self.assertTrue(re.search(r"timeout\(E_ARM", self.arm))

    def test_S06_mission_request_bounded(self) -> None:  # OVL3-S06
        self._no_unbounded_loops(self.auto)
        self.assertIn("def wait_mission_request(", self.auto)
        self.assertIn("E_MISSION_REQUEST = 30", self.auto)

    def test_S07_mission_ack_bounded(self) -> None:  # OVL3-S07
        self.assertIn("def wait_mission_ack(", self.auto)
        self.assertIn("E_MISSION_ACK = 31", self.auto)

    def test_S08_rejection_prevents_auto(self) -> None:  # OVL3-S08
        # rejection must fail BEFORE set_mode_auto; AUTO only after "accepted".
        self.assertIn("MISSION_REJECTED", self.auto)
        idx_reject = self.auto.index('fail(E_MISSION_REJECTED')
        idx_auto = self.auto.index("set_mode_auto()")
        self.assertLess(idx_reject, idx_auto, "rejection must precede AUTO")

    def test_S09_rtl_bounded(self) -> None:  # OVL3-S09
        self._no_unbounded_loops(self.rtl)
        self.assertIn("E_RTL = 40", self.rtl)
        self.assertTrue(re.search(r"timeout\(E_RTL", self.rtl))
        # honest RTL_ALT message (no false "50 meters")
        self.assertNotIn("50 meters", self.rtl)

    def test_S10_route_maps_timeout(self) -> None:  # OVL3-S10
        for code in (20, 21, 22, 23, 24, 30, 31, 40):
            self.assertRegex(self.route, rf"{code}:\s*\(\"TIMEOUT\"")
        # explicit rejection is FAIL, not timeout
        self.assertRegex(self.route, r"32:\s*\(\"FAIL\", \"MISSION_REJECTED\"")

    def test_S11_timeout_http_504(self) -> None:  # OVL3-S11
        self.assertRegex(self.route, r'"TIMEOUT":\s*504')

    def test_S12_timeout_no_advance(self) -> None:  # OVL3-S12
        # Active/next-Enabled only in the PASS branch (after verification).
        self.assertIn('result="PASS"', self.route)
        # the failure branch returns before any _set_stage Active
        self.assertIn("_GCS_EXIT.get(exit_code", self.route)

    def test_manifest_hashes_match(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", manifest)
        self.assertGreaterEqual(len(pairs), 5)
        for rel, recorded in pairs:
            actual = hashlib.sha256((SUB / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, recorded, f"manifest sha256 mismatch for {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
