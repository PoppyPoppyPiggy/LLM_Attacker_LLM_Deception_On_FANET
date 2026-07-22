"""OVL-6 — Structured Event Logging + Stage 6 Episode Finalization / Recovery.

Pure-logic tests exercise the event envelope, JSONL writer, secret-scrubbing, and
episode identity/metadata/summary (no docker/pymavlink). Source tests assert the
route emits the core Stage 1-5 events, that /stage6 exists and is blocked before
Stage-5 completion, preserves the Stage-5 outcome, writes the episode artifacts,
recovers the runtime, and resets the lifecycle. Live episode + failure injection
are recorded in docs/DVD_RUNTIME_OVERLAY_DESIGN.md.

Run with:
    python3 -m unittest tests.integration.test_dvd_episode_finalization
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
RUNTIME = REPO / "dvd/runtime"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
COMPOSE = REPO / "dvd/compose/docker-compose.runtime-overlay.yaml"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, RUNTIME / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # stdlib-only
    return mod


EL = _load("event_logger")
EP = _load("episode")


class EventEnvelope(unittest.TestCase):
    # --- OVL6-01: envelope fields stable and ordered ---
    def test_OVL6_01_envelope_fields_stable(self) -> None:
        ev = EL.make_event("run_x", "ep_y", "STAGE_RESULT", stage=2, result="PASS")
        self.assertEqual(tuple(ev.keys()), EL.EVENT_ENVELOPE_FIELDS)
        self.assertEqual(ev["run_id"], "run_x")
        self.assertEqual(ev["episode_id"], "ep_y")
        self.assertEqual(ev["trace_id"], "ep_y")  # defaults to episode_id
        self.assertEqual(ev["event_type"], "STAGE_RESULT")
        self.assertIsInstance(ev["data"], dict)
        self.assertRegex(ev["timestamp"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    # --- OVL6-02: JSONL writer append + flush ---
    def test_OVL6_02_jsonl_writer_appends(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            w = EL.EpisodeEventWriter(d, "run_x", "ep_y")
            self.assertTrue(w.emit("EPISODE_START", stage=1))
            self.assertTrue(w.emit("STAGE_RESULT", stage=1, result="PASS"))
            lines = pathlib.Path(w.path).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            for ln in lines:
                obj = json.loads(ln)
                self.assertEqual(tuple(obj.keys()), EL.EVENT_ENVELOPE_FIELDS)
            self.assertEqual(w.errors, [])

    # --- OVL6-03: secrets never logged ---
    def test_OVL6_03_secret_fields_scrubbed(self) -> None:
        ev = EL.make_event("r", "e", "STAGE_RESULT",
                           data={"password": "x", "Authorization": "Bearer y",
                                 "nested": {"session_cookie": "z"}, "ok": 1})
        self.assertEqual(ev["data"]["password"], "<redacted>")
        self.assertEqual(ev["data"]["Authorization"], "<redacted>")
        self.assertEqual(ev["data"]["nested"]["session_cookie"], "<redacted>")
        self.assertEqual(ev["data"]["ok"], 1)


class EpisodeIdentity(unittest.TestCase):
    def test_ids_path_safe_and_not_timestamp_only(self) -> None:
        r1, r2 = EP.generate_run_id(), EP.generate_run_id()
        e1, e2 = EP.generate_episode_id(), EP.generate_episode_id()
        for i in (r1, r2, e1, e2):
            self.assertRegex(i, r"^(run|episode)_\d{8}T\d{6}Z_[0-9a-f]{6}$")
        self.assertNotEqual(r1, r2)  # random suffix -> not timestamp-only collision
        self.assertNotEqual(e1, e2)

    def test_metadata_honest_null_seed_and_provenance(self) -> None:
        m = EP.build_episode_metadata(
            run_id="r", episode_id="e", seed=None, started_at="t",
            repository_commit=None, upstream_dvd_commit="d757a31", overlay_phase="OVL-6",
            timeout_config={}, endpoint_config={})
        self.assertIsNone(m["seed"])
        self.assertIsNone(m["repository_commit"])
        self.assertEqual(m["upstream_dvd_commit"], "d757a31")
        self.assertEqual(m["overlay_phase"], "OVL-6")
        self.assertIsNone(m["scenario"])

    # --- OVL6-06: summary preserves Stage-5 outcome, invents no research metric ---
    def test_OVL6_06_summary_preserves_outcome_no_metrics(self) -> None:
        s = EP.build_episode_summary(
            run_id="r", episode_id="e", seed=None, started_at="t0", finalized_at="t1",
            final_stage_reached=6, stage5_result="PASS", stage5_reason=None,
            environment_verified=True, final_vehicle_state_summary={"armed": False},
            recovery_success=True, artifact_paths={})
        self.assertEqual(s["stage5_result"], "PASS")
        self.assertTrue(s["environment_verified"])
        self.assertTrue(s["recovery_success"])
        blob = json.dumps(s).lower()
        for banned in ("defender_win", "attacker_win", "pdivr", "tokar", "tgtar", "missionpdr"):
            self.assertNotIn(banned, blob, f"summary must not contain research metric {banned}")


class Stage6Route(unittest.TestCase):
    def setUp(self) -> None:
        self.route = ROUTE.read_text(encoding="utf-8")
        self.compose = COMPOSE.read_text(encoding="utf-8")
        self.s6 = self.route.split('@bp.route("/stage6"')[1] if '@bp.route("/stage6"' in self.route else ""

    # --- OVL6-04: Stage 1-5 core events emitted ---
    def test_OVL6_04_core_events_emitted(self) -> None:
        self.assertIn('emit("EPISODE_START"', self.route)
        for ev in ('"STAGE_REQUEST"', '"SCRIPT_START"', '"SCRIPT_EXIT"',
                   '"STAGE_VERIFY"', '"STAGE_RESULT"', '"ENVIRONMENT_SNAPSHOT"'):
            self.assertIn(ev, self.route, f"missing event emit {ev}")

    # --- OVL6-13 + OVL6-05: /stage6 exists and is blocked before Stage-5 completion ---
    def test_OVL6_13_stage6_route_exists(self) -> None:
        self.assertIn('@bp.route("/stage6"', self.route)
        self.assertIn("def stage6(", self.route)

    def test_OVL6_05_blocked_before_stage5(self) -> None:
        self.assertIn('reason="STAGE5_NOT_COMPLETE"', self.s6)
        self.assertIn('s6.status not in ("Enabled", "Active")', self.s6)

    # --- OVL6-06: route preserves Stage-5 verdict ---
    def test_OVL6_06_route_preserves_stage5(self) -> None:
        self.assertIn("stage5_snapshot.json", self.s6)
        self.assertIn("episode_result_preserved", self.s6)
        self.assertIn("stage5_result", self.s6)

    # --- OVL6-07/08/09: artifacts written ---
    def test_OVL6_07_08_09_artifacts_written(self) -> None:
        self.assertIn("episode_metadata.json", self.s6)
        self.assertIn("episode_summary.json", self.s6)
        self.assertIn("final_environment_snapshot.json", self.s6)
        # artifacts written BEFORE runtime recovery (never lost)
        meta_idx = self.s6.index("episode_metadata.json")
        recover_idx = self.s6.index("_recover_runtime()")
        self.assertLess(meta_idx, recover_idx, "must persist artifacts before recovery")

    # --- OVL6-10: successful Stage 6 resets lifecycle ---
    def test_OVL6_10_resets_lifecycle(self) -> None:
        self.assertIn("_reset_lifecycle()", self.s6)
        reset_fn = self.route.split("def _reset_lifecycle")[1].split("def ")[0]
        self.assertIn('("Stage 1", "Enabled")', reset_fn)
        self.assertIn('("Stage 6", "Disabled")', reset_fn)

    # --- OVL6-11: recovery verification checks environment state ---
    def test_OVL6_11_recovery_verify_env_state(self) -> None:
        vf = self.route.split("def _verify_recovery")[1].split("\ndef ")[0]
        self.assertIn("pgrep", vf)          # no stale SITL
        self.assertIn('"Stage 1"', vf)      # Stage-1 readiness
        self.assertIn("_container_health()", vf)

    # --- OVL6-12: recovery failure does not overwrite Stage-5 verdict ---
    def test_OVL6_12_failure_preserves_verdict(self) -> None:
        # on FAIL the route still emits EPISODE_FINALIZED with episode_result_preserved
        self.assertIn('result="FAIL", reason=final_reason', self.s6)
        self.assertNotIn("stage5_result =", self.s6.split("recovery_success")[1]
                         if "recovery_success" in self.s6 else self.s6)

    def test_compose_mounts_runtime_readonly(self) -> None:
        self.assertIn("/opt/dvd-runtime/event_logger.py:ro", self.compose)
        self.assertIn("/opt/dvd-runtime/episode.py:ro", self.compose)
        self.assertIn("DVD_OVERLAY_PHASE=OVL-6", self.compose)


class ManifestIntegrity(unittest.TestCase):
    def test_OVL6_14_manifest_research_component(self) -> None:
        m = MANIFEST.read_text(encoding="utf-8")
        self.assertIn("phase: OVL-6", m)
        self.assertIn("DVD-R-002", m)
        rc = m.split("research_components:")[1].split("entries:")[0]
        self.assertIn("dvd/runtime/event_logger.py", rc)
        self.assertIn("dvd/runtime/episode.py", rc)
        # research component carries no invented upstream hash
        r2 = rc.split("DVD-R-002")[1]
        self.assertIn("upstream_file: none", r2)
        self.assertNotRegex(r2, r"upstream_sha256:\s*[0-9a-f]{64}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
