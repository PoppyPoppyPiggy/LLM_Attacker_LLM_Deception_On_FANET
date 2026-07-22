"""OVL-4 — MAVLink Endpoint Isolation regression checks (source/config-level).

Asserts the overlay separates the GCS operational endpoint (udp:14550) from a
dedicated loopback Stage-Control endpoint (udpin:127.0.0.1:14551) via MAVProxy
fan-out, that the read-only verifier transport is explicit and non-mutating, and
that the companion mavlink-router launch is non-blocking with duplicate
protection. The live-runtime evidence (isolated listeners, bidirectional Stage
2/3/4 PASS, non-blocking /start-telemetry, single router) is recorded in
docs/DVD_RUNTIME_OVERLAY_DESIGN.md.

Run with:
    python3 -m unittest tests.integration.test_dvd_mavlink_endpoint_isolation
    python3 tests/integration/test_dvd_mavlink_endpoint_isolation.py
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
GCS_STAGES = REPO / "dvd/overlay/ground-control-station/stages"
INIT = REPO / "dvd/overlay/ground-control-station/init"
TELEMETRY = REPO / "dvd/overlay/companion-computer/interface/routes/telemetry.py"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
COMPOSE = REPO / "dvd/compose/docker-compose.runtime-overlay.yaml"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"

GCS_PORT = "14550"
STAGE_PORT = "14551"
STAGE_ENDPOINT = "udpin:127.0.0.1:14551"


class EndpointIsolation(unittest.TestCase):
    def setUp(self) -> None:
        self.init = INIT.read_text(encoding="utf-8")
        self.telemetry = TELEMETRY.read_text(encoding="utf-8")
        self.route = ROUTE.read_text(encoding="utf-8")
        self.compose = COMPOSE.read_text(encoding="utf-8")
        self.stages = {p.name: p.read_text(encoding="utf-8")
                       for p in GCS_STAGES.glob("*.py")}

    # --- OVL4-E01: stage-control endpoint distinct from GCS, loopback-only ---
    def test_E01_stage_endpoint_isolated(self) -> None:
        self.assertNotEqual(GCS_PORT, STAGE_PORT)
        for name, src in self.stages.items():
            self.assertIn(STAGE_ENDPOINT, src, f"{name} missing stage-control default")
            # default must NOT be MAVProxy's own 14550 bind
            self.assertNotIn('"udp:0.0.0.0:14550"', src, f"{name} still defaults to 14550")
            # loopback only (not exposed on 0.0.0.0)
            self.assertNotIn("udpin:0.0.0.0:14551", src)
            # still overridable via env (config, not hardcoded-only)
            self.assertIn('os.environ.get("DVD_STAGE_MAVLINK"', src)

    # --- OVL4-E02: GCS init keeps 14550 operational + fans out 14551 ---
    def test_E02_gcs_init_fanout(self) -> None:
        self.assertIn("--master=udp:0.0.0.0:14550", self.init)
        self.assertIn("--out=udp:127.0.0.1:14551", self.init)

    def test_E02_compose_injects_stage_endpoint(self) -> None:
        self.assertIn(f"DVD_STAGE_MAVLINK={STAGE_ENDPOINT}", self.compose)

    # --- OVL4-E02: verifier transport explicit + non-mutating ---
    def test_E02_verifier_transport_explicit(self) -> None:
        self.assertIn("DVD_VERIFIER_MAVLINK", self.route)
        self.assertIn("tcp:127.0.0.1:5760", self.route)

    def test_E02_verifier_is_receive_only(self) -> None:
        # the probe snippet must never send MAVLink / mutate the vehicle
        probe = re.search(r"_PROBE = r'''(.*?)'''", self.route, re.S)
        self.assertIsNotNone(probe)
        body = probe.group(1)
        for forbidden in ("_send(", "command_long", "set_mode", "arducopter_arm",
                          "mav.mission", "param_set"):
            self.assertNotIn(forbidden, body, f"verifier probe must not call {forbidden}")

    # --- OVL4-E03: router launch is non-blocking + detached ---
    def test_E03_router_launch_non_blocking(self) -> None:
        start = self.telemetry.split("def start_telemetry")[1].split("def stop_telemetry")[0]
        # the actual blocking call is `.communicate(` — must be gone (a comment
        # mentioning "no communicate()" without the dot is fine)
        self.assertNotIn(".communicate(", start, "start must not block on communicate()")
        self.assertIn("start_new_session=True", start)
        self.assertIn("process.poll()", start)

    # --- OVL4-E04: duplicate-router protection, scoped stop ---
    def test_E04_duplicate_router_guard(self) -> None:
        start = self.telemetry.split("def start_telemetry")[1].split("def stop_telemetry")[0]
        self.assertIn("_routerd_pids()", start)
        self.assertIn("ROUTER_ALREADY_RUNNING", start)

    def test_E04_stop_is_scoped_never_sitl(self) -> None:
        # scoped to the exact process name mavlink-routerd (excludes zombies); must
        # not broadly pkill or touch SITL/ArduPilot
        self.assertIn('"mavlink-routerd"', self.telemetry)
        self.assertIn('"Z" not in', self.telemetry)  # live-only (no defunct zombies)
        self.assertNotIn("arducopter", self.telemetry)
        self.assertNotIn("sim_vehicle", self.telemetry)
        self.assertNotIn('"ps", "aux"', self.telemetry)

    def test_E04_no_raw_tracebacks_stable_reasons(self) -> None:
        # the router lifecycle paths (start/stop) expose stable enum reasons,
        # not str(e) / raw traceback leaks (unrelated upstream endpoints untouched)
        lifecycle = (self.telemetry.split("def start_telemetry")[1]
                     .split("def get_telemetry_status")[0])
        self.assertIn("ROUTER_START_FAILED", lifecycle)
        # API responses use enum reasons; str(e) must not leak into a jsonify body
        self.assertNotIn("'error': str(e)", lifecycle)
        self.assertNotIn("'error': f", lifecycle)

    # --- OVL4-E05: manifest integrity + compose mounts match overlays ---
    def test_E05_manifest_hashes_match_pinned_upstream(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", manifest)
        self.assertGreaterEqual(len(pairs), 7, "expect >=7 overlay entries at OVL-4")
        for rel, recorded in pairs:
            actual = hashlib.sha256((SUB / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, recorded, f"manifest sha256 mismatch for {rel}")

    def test_E05_manifest_declares_ovl4_entries(self) -> None:
        # the OVL-4 endpoint-isolation entries persist as the overlay phase advances
        manifest = MANIFEST.read_text(encoding="utf-8")
        self.assertIn("DVD-P0-006", manifest)
        self.assertIn("DVD-P0-007", manifest)

    def test_E05_compose_mounts_declared_overlays_readonly(self) -> None:
        required = [
            "/init:ro",
            "/interface/routes/telemetry.py:ro",
            "/opt/gcs/stages/arm-and-takeoff.py:ro",
            "/app/simulator/mgmt/routes/stages.py:ro",
        ]
        for frag in required:
            self.assertIn(frag, self.compose, f"compose missing read-only mount {frag}")
        # no whole-directory shadowing of mgmt or the stages dir
        self.assertNotIn(":/app/simulator/mgmt:ro", self.compose)
        self.assertNotIn(":/opt/gcs/stages:ro", self.compose)

    def test_E05_overlay_files_exist_for_manifest(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        # only real entries (values under dvd/); skip the field-contract comment
        rels = re.findall(r"^\s*overlay_file:\s*(dvd/\S+)", manifest, re.M)
        self.assertGreaterEqual(len(rels), 7)
        for rel in rels:
            self.assertTrue((REPO / rel).is_file(), f"missing overlay file {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
