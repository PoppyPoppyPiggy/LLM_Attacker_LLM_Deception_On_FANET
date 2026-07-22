"""OVL-2 — Stage Result Correctness regression checks.

Source-level assertions on the overlay `stages.py` (the runtime module imports
flask/docker/models, which aren't installed on the host, so we assert on the
source text/structure) plus manifest/hash integrity. Runtime integration results
(HTTP 200/409/501, verified PASS for stages 1-4, no traceback leak) are recorded
in docs/DVD_RUNTIME_OVERLAY_DESIGN.md and were executed live during OVL-2.

Run with either:
    python3 -m unittest tests.integration.test_dvd_stage_result_correctness
    python3 tests/integration/test_dvd_stage_result_correctness.py
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
OVERLAY = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
FRONTEND = REPO / "dvd/overlay/simulator/mgmt/templates/components/flight_controls.html"
SUMS = REPO / "dvd/UPSTREAM_SHA256SUMS"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"


class StageResultCorrectness(unittest.TestCase):
    def setUp(self) -> None:
        self.src = OVERLAY.read_text(encoding="utf-8")

    def test_exit_code_is_checked(self) -> None:
        self.assertIn("exit_code", self.src)
        self.assertTrue(re.search(r"exit_code\s*!=\s*0", self.src), "exit_code not enforced")
        self.assertIn("SCRIPT_EXIT_NONZERO", self.src)

    def test_get_container_failure_handled(self) -> None:
        self.assertIn("docker.errors.NotFound", self.src)
        self.assertIn("GCS_NOT_RUNNING", self.src)
        self.assertIn("_running_container", self.src)

    def test_http_status_map(self) -> None:
        for code, token in [("200", '"PASS"'), ("409", '"BLOCKED"'), ("422", '"FAIL"'),
                            ("501", '"NOT_IMPLEMENTED"'), ("504", '"TIMEOUT"')]:
            self.assertIn(code, self.src, f"missing HTTP {code}")
            self.assertIn(token, self.src, f"missing result {token}")

    def test_stage_advances_only_on_pass(self) -> None:
        self.assertIn('result="PASS"', self.src)
        self.assertGreaterEqual(self.src.count("_set_stage"), 2)
        # non-PASS results remain distinct and present (NOT_IMPLEMENTED retired at
        # OVL-5 when Stage 5 became real verification)
        for r in ('result="BLOCKED"', 'result="FAIL"', 'result="ERROR"'):
            self.assertIn(r, self.src, f"missing {r}")

    def test_stage5_environment_verified_no_false_success(self) -> None:
        # OVL-5: Stage 5 is real read-only environment verification (no longer 501),
        # and still never fakes success — it advances ONLY on a verified PASS.
        self.assertNotIn("STAGE5_PLANNED_OVL5", self.src)
        s5 = self.src.split('@bp.route("/stage5"')[1].split("@bp.route")[0]
        self.assertIn("_run_environment_verifier", s5)
        self.assertIn('result == "PASS" and verified', s5)
        # the single Stage-5 advance is inside the PASS+verified branch
        self.assertEqual(s5.count('_set_stage("Stage 5", "Active")'), 1)

    def test_stage6_finalization_route(self) -> None:
        # OVL-6: Stage 6 is now routed as episode finalization/recovery — but it
        # PRESERVES the Stage-5 outcome (no new scientific verdict) and is blocked
        # before Stage 5 completes.
        self.assertIn('@bp.route("/stage6"', self.src)
        self.assertIn('reason="STAGE5_NOT_COMPLETE"', self.src)
        self.assertIn("episode_result_preserved", self.src)

    def test_verifier_is_read_only_and_filters_sysid0(self) -> None:
        for banned in ("arducopter_arm", "set_mode_send", "mission_count_send",
                       "param_set_send", "command_long_send"):
            self.assertNotIn(banned, self.src, f"verifier appears to send a command: {banned}")
        self.assertIn("MAV_AUTOPILOT_INVALID", self.src)
        self.assertIn("MAV_TYPE_GCS", self.src)
        self.assertIn("get_srcSystem() != 0", self.src)

    def test_frontend_consumes_backend_result(self) -> None:
        f = FRONTEND.read_text(encoding="utf-8")
        self.assertIn("result === 'PASS'", f)
        self.assertIn("environment_verified === true", f)

    def test_manifest_hashes_match_pinned_upstream(self) -> None:
        manifest = MANIFEST.read_text(encoding="utf-8")
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", manifest)
        self.assertGreaterEqual(len(pairs), 2, "expected >=2 manifest entries")
        for rel, recorded in pairs:
            actual = hashlib.sha256((SUB / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, recorded, f"manifest sha256 mismatch for {rel}")

    def test_inventory_covers_overlay_targets(self) -> None:
        inv = SUMS.read_text(encoding="utf-8")
        self.assertIn("simulator/mgmt/routes/stages.py", inv)
        self.assertIn("simulator/mgmt/templates/components/flight_controls.html", inv)


if __name__ == "__main__":
    unittest.main(verbosity=2)
