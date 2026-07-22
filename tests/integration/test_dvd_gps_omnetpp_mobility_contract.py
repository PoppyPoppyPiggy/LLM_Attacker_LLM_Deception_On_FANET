"""N1-2 — DVD GPS-driven OMNeT++/INET mobility replay: source + behaviour contract.

Hermetic checks (no live DVD, no OMNeT++ required): the passive trajectory recorder is
receive-only (sends NO MAVLink), the WGS84->ENU converter is geodetically correct and emits
BonnMotion + a cross-check against ArduPilot's own LOCAL_POSITION_NED, the M1 OMNeT++ config
replays the moving node via BonnMotionMobility (and does NOT move HD1, §17), the per-pod SITL
home adaptation is backward-compatible, and the exporter/validator carry M1 evidence. Live M1
network results (link degradation + route repair from a REAL trajectory) are produced by
scripts/run_m1.sh and recorded in docs/N1_2_DVD_GPS_MOBILITY_REPLAY.md.

Run: python3 -m unittest tests.integration.test_dvd_gps_omnetpp_mobility_contract
"""
from __future__ import annotations

import importlib.util
import math
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
FANET = REPO / "simulators/omnetpp/fanet"
RECORDER = REPO / "dvd/runtime/trajectory_recorder.py"
RECORDER_SRC = RECORDER.read_text()
CONVERTER = FANET / "scripts/dvd_trace_to_mobility.py"
INI = (FANET / "omnetpp.ini").read_text()
EXPORT_SRC = (FANET / "scripts/export_traces.py").read_text()
VALIDATE_SRC = (FANET / "scripts/validate_results.py").read_text()
STAGES = (REPO / "dvd/overlay/simulator/mgmt/routes/stages.py").read_text()
COMPOSE = (REPO / "stack_generator/pod.compose.yaml").read_text()
GITIGNORE = (REPO / ".gitignore").read_text()


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CONV = _load(CONVERTER, "dvd_trace_to_mobility")
EXPORT = _load(FANET / "scripts/export_traces.py", "export_traces")


class RecorderReceiveOnly(unittest.TestCase):
    # --- N1M-01: recorder sends NO MAVLink (receive-only, non-authoritative) ---
    def test_N1M_01_recorder_sends_nothing(self) -> None:
        banned = ["command_long_send", "set_mode_send", "arducopter_arm", "mav.arm",
                  "set_position_target", "mission_item", "param_set", "mav.command",
                  "mode_mapping", ".arm_", "rc_channels_override"]
        low = RECORDER_SRC.lower()
        for b in banned:
            self.assertNotIn(b.lower(), low, f"recorder must not send MAVLink: {b}")
        # the only mavlink use is a connection + recv_match
        self.assertIn("recv_match", RECORDER_SRC)
        self.assertNotIn(".mav.", RECORDER_SRC)  # no message construction/send at all

    # --- N1M-02: recorder captures GLOBAL_POSITION_INT position fields ---
    def test_N1M_02_recorder_reads_global_position(self) -> None:
        self.assertIn("GLOBAL_POSITION_INT", RECORDER_SRC)
        for f in ("latitude_deg", "longitude_deg", "relative_altitude_m", "monotonic_elapsed_ms"):
            self.assertIn(f, RECORDER_SRC)

    # --- N1M-03: recorder is pod-scoped + bounded (duration), not authoritative ---
    def test_N1M_03_recorder_bounded_pod_scoped(self) -> None:
        self.assertIn("--duration", RECORDER_SRC)
        self.assertIn("--pod-id", RECORDER_SRC)
        self.assertIn("time.monotonic", RECORDER_SRC)


class Wgs84Enu(unittest.TestCase):
    # --- N1M-04: ECEF round-trip identity at the origin is ~0 ---
    def test_N1M_04_enu_origin_zero(self) -> None:
        lat0, lon0, h0 = 37.241861, -115.796917, 137.0
        x0, y0, z0 = CONV._geodetic_to_ecef(lat0, lon0, h0)
        e, n, u = CONV._ecef_to_enu(x0, y0, z0, lat0, lon0, x0, y0, z0)
        self.assertAlmostEqual(e, 0.0, places=6)
        self.assertAlmostEqual(n, 0.0, places=6)
        self.assertAlmostEqual(u, 0.0, places=6)

    # --- N1M-05: 1 arc-second north ≈ 30.8 m, east smaller by cos(lat) ---
    def test_N1M_05_enu_scale_reasonable(self) -> None:
        lat0, lon0, h0 = 37.241861, -115.796917, 137.0
        x0, y0, z0 = CONV._geodetic_to_ecef(lat0, lon0, h0)
        dn = 1.0 / 3600.0
        xn, yn, zn = CONV._geodetic_to_ecef(lat0 + dn, lon0, h0)
        _, north, _ = CONV._ecef_to_enu(xn, yn, zn, lat0, lon0, x0, y0, z0)
        self.assertTrue(29.0 < north < 32.0, north)  # ~30.9 m per arc-second latitude
        xe, ye, ze = CONV._geodetic_to_ecef(lat0, lon0 + dn, h0)
        east, _, _ = CONV._ecef_to_enu(xe, ye, ze, lat0, lon0, x0, y0, z0)
        self.assertTrue(east < north)  # east arc-second is shorter (cos lat)

    # --- N1M-06: uses WGS84 constants (not a spherical hack) ---
    def test_N1M_06_wgs84_constants(self) -> None:
        src = CONVERTER.read_text()
        self.assertIn("6378137.0", src)          # WGS84 semi-major axis
        self.assertIn("298.257223563", src)       # WGS84 inverse flattening

    # --- N1M-07: converter cross-checks ENU vs ArduPilot LOCAL_POSITION_NED ---
    def test_N1M_07_local_ned_crosscheck(self) -> None:
        src = CONVERTER.read_text()
        self.assertIn("local_east_m", src)
        self.assertIn("enu_vs_local_ned_max_abs_err_m", src)


class ConverterOutput(unittest.TestCase):
    def _tiny_trace(self, tmp):
        import json
        # two fixes: origin, then ~1 arc-sec north (~31 m) — LOCAL_NED mirrors it
        recs = [
            {"monotonic_elapsed_ms": 0.0, "latitude_deg": 37.24, "longitude_deg": -115.79,
             "absolute_altitude_m": 100.0, "local_north_m": 0.0, "local_east_m": 0.0,
             "local_down_m": 0.0},
            {"monotonic_elapsed_ms": 1000.0, "latitude_deg": 37.24 + 1 / 3600.0,
             "longitude_deg": -115.79, "absolute_altitude_m": 100.0,
             "local_north_m": 30.9, "local_east_m": 0.0, "local_down_m": 0.0},
        ]
        p = tmp / "t.jsonl"
        p.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
        pos = tmp / "pos.csv"
        pos.write_text("node_id,fanet_ip,mavlink_sysid,x,y,z,forwarding\n"
                       "MD3,10.20.0.13,13,210,450,50,true\n")
        return p, pos

    # --- N1M-08: BonnMotion 3D output + normalized mobility trace produced ---
    def test_N1M_08_converter_outputs(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            trace, pos = self._tiny_trace(tmp)
            out = tmp / "out"
            man = CONV.convert(str(trace), "MD3", str(pos), str(out))
            bonn = (out / "md3_mobility.bonnmotion").read_text().split()
            self.assertEqual(len(bonn) % 4, 0)          # t x y z tuples
            self.assertTrue((out / "dvd_mobility_trace.jsonl").exists())
            self.assertEqual(man["trajectory_authority"], "ardupilot_sitl")
            self.assertEqual(man["coupling"], "offline_trace_replay")

    # --- N1M-09: moving node starts AT its formation slot; displacement is real ---
    def test_N1M_09_formation_anchored_displacement(self) -> None:
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            trace, pos = self._tiny_trace(tmp)
            out = tmp / "out"
            CONV.convert(str(trace), "MD3", str(pos), str(out))
            rows = [json.loads(x) for x in (out / "dvd_mobility_trace.jsonl").read_text().splitlines()]
            self.assertAlmostEqual(rows[0]["x"], 210.0, places=1)   # formation slot
            self.assertAlmostEqual(rows[0]["y"], 450.0, places=1)
            self.assertTrue(rows[-1]["y"] - rows[0]["y"] > 28.0)    # moved ~31 m north

    # --- N1M-10: ENU vs LOCAL_NED cross-check error is small on clean data ---
    def test_N1M_10_crosscheck_small_error(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            trace, pos = self._tiny_trace(tmp)
            man = CONV.convert(str(trace), "MD3", str(pos), str(tmp / "out"))
            self.assertLess(man["enu_vs_local_ned_max_abs_err_m"], 2.0)


class InterpolationAndParsing(unittest.TestCase):
    # --- N1M-11: BonnMotion parse + linear interpolation ---
    def test_N1M_11_pos_at_linear(self) -> None:
        s = [(0.0, 0.0, 0.0, 50.0), (10.0, 100.0, 0.0, 50.0)]
        self.assertEqual(EXPORT.pos_at(s, 0.0), (0.0, 0.0, 50.0))
        self.assertEqual(EXPORT.pos_at(s, 5.0), (50.0, 0.0, 50.0))    # midpoint
        self.assertEqual(EXPORT.pos_at(s, 20.0), (100.0, 0.0, 50.0))  # clamps past end

    # --- N1M-12: parse_bonnmotion groups 4-tuples ---
    def test_N1M_12_parse_bonnmotion(self) -> None:
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".bonnmotion", delete=False) as f:
            f.write("0 1 2 50 1 3 4 50\n")
            name = f.name
        s = EXPORT.parse_bonnmotion(name)
        self.assertEqual(s, [(0, 1, 2, 50), (1, 3, 4, 50)])


class M1ModelConfig(unittest.TestCase):
    # --- N1M-13: M1 config replays the moving node via BonnMotionMobility ---
    def test_N1M_13_m1_bonnmotion_config(self) -> None:
        self.assertIn("[Config T3-M1-AODV-DVD]", INI)
        self.assertIn('*.MD3.mobility.typename = "BonnMotionMobility"', INI)
        self.assertIn("*.MD3.mobility.is3D = true", INI)
        self.assertIn('*.MD3.mobility.traceFile = "generated/md3_mobility.bonnmotion"', INI)

    # --- N1M-14: M1 must NOT move HD1 (§17) — only MD3 gets a moving mobility ---
    def test_N1M_14_hd1_not_moved(self) -> None:
        self.assertNotIn('*.HD1.mobility.typename = "BonnMotionMobility"', INI)
        # the only BonnMotionMobility override in the file is MD3's
        self.assertEqual(INI.count('mobility.typename = "BonnMotionMobility"'), 1)

    # --- N1M-15: M1 is offline replay — no live co-sim / real-time / TAP/TUN ---
    def test_N1M_15_no_live_cosim(self) -> None:
        blob = (INI + EXPORT_SRC + CONVERTER.read_text() + RECORDER_SRC).lower()
        for banned in ("realtimescheduler", "tap", "tun", "cosimulation", "socket=", "emulation"):
            self.assertNotIn(banned, blob)

    # --- N1M-16: generated trajectory dir is gitignored (never committed) ---
    def test_N1M_16_generated_gitignored(self) -> None:
        self.assertIn("simulators/omnetpp/fanet/generated/", GITIGNORE)


class HomeAdaptation(unittest.TestCase):
    # --- N1M-17: per-pod SITL home is env-driven with a frozen-default fallback ---
    def test_N1M_17_home_backward_compatible(self) -> None:
        self.assertIn("DVD_HOME_LAT", STAGES)
        # empty-string safety: `or` fallback (compose passes empty when unset), not get-default
        self.assertIn('os.environ.get("DVD_HOME_LAT") or "37.241861"', STAGES)
        self.assertIn('os.environ.get("DVD_HOME_LON") or "-115.796917"', STAGES)

    # --- N1M-18: compose mounts the recorder read-only + forwards home env ---
    def test_N1M_18_compose_wiring(self) -> None:
        self.assertIn("trajectory_recorder.py:/opt/dvd-runtime/trajectory_recorder.py:ro", COMPOSE)
        self.assertIn("DVD_HOME_LAT=${POD_HOME_LAT:-}", COMPOSE)


class M1Evidence(unittest.TestCase):
    # --- N1M-19: exporter carries M1 mobility/link/route-repair evidence ---
    def test_N1M_19_exporter_m1_fields(self) -> None:
        for f in ("link_transitions", "route_repairs", "mobility_phase", "moving_node"):
            self.assertIn(f, EXPORT_SRC)
        self.assertIn("--mobility-bonnmotion", EXPORT_SRC)

    # --- N1M-20: validator enforces real M1 acceptance (movement + degrade + repair) ---
    def test_N1M_20_validator_m1_acceptance(self) -> None:
        self.assertIn('mobility_phase") == "M1"', VALIDATE_SRC)
        self.assertIn("M1 must not move HD1", VALIDATE_SRC)
        self.assertIn("no link degradation", VALIDATE_SRC)
        self.assertIn("no AODV route repair concurrent", VALIDATE_SRC)
        self.assertIn("must be real ArduPilot data", VALIDATE_SRC)


if __name__ == "__main__":
    unittest.main(verbosity=2)
