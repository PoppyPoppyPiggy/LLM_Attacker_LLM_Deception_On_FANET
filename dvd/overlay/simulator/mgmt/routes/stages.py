# OVL-2 OVERLAY of simulator/mgmt/routes/stages.py  (DVD runtime overlay)
# Upstream baseline commit: d757a31aa7da091c1ee1d649efcd0b3d6ba28580
# Shadows: simulator/mgmt/routes/stages.py  (sha256 in dvd/UPSTREAM_SHA256SUMS)
#
# SCOPE: OVL-2 Stage Result Correctness ONLY (defects D1-D4):
#   - check container.exec_run exit_code
#   - handle get_container() failure explicitly (no Flask 500 traceback)
#   - advance the stage DB ONLY after verified success
#   - return HTTP status + JSON that reflect the real result (env state, not HTTP-only)
# Extended by OVL-3 (stage-script timeouts), OVL-4 (14550->14551 endpoint isolation +
#   DVD_VERIFIER_MAVLINK), and OVL-5 (Stage 5 Post-Flight Environment Verification via the
#   read-only dvd/verifier module). NOT yet: Stage 6 (/stage6 route stays absent until OVL-6),
#   structured event logging (OVL-6).
import json
import logging
import os
import time

import docker  # for docker.errors.NotFound
from flask import jsonify, render_template

from models import Stage
from extensions import db
from . import bp
from .utils import get_container, LITE
from .bridge import start_companion_telemetry, stop_companion_telemetry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# OVL-2 result contract + HTTP mapping
# ---------------------------------------------------------------------------
_HTTP = {
    "PASS": 200,
    "BLOCKED": 409,          # runtime precondition/dependency conflict
    "FAIL": 422,             # script ran but environment verification failed
    "NOT_IMPLEMENTED": 501,  # stage not implemented yet (Stage 5 until OVL-5)
    "ERROR": 500,            # unexpected internal error
    "TIMEOUT": 504,          # reserved for OVL-3
}


def _result(stage, *, request_accepted, script_started, script_exit_code,
            environment_verified, result, reason):
    return {
        "stage": stage,
        "request_accepted": request_accepted,
        "script_started": script_started,
        "script_exit_code": script_exit_code,
        "environment_verified": environment_verified,
        "result": result,
        "reason": reason,
    }


def _respond(res):
    logger.info("[stage%s] result=%s reason=%s verified=%s exit=%s",
                res["stage"], res["result"], res["reason"],
                res["environment_verified"], res["script_exit_code"])
    return jsonify(res), _HTTP.get(res["result"], 500)


# OVL-3: map GCS stage-script exit codes to (result, reason).
# Timeout codes -> TIMEOUT/504; explicit rejection -> FAIL/422; other -> FAIL/422.
_GCS_EXIT = {
    20: ("TIMEOUT", "WAIT_HEARTBEAT_TIMEOUT"),
    21: ("TIMEOUT", "WAIT_GPS_TIMEOUT"),
    22: ("TIMEOUT", "WAIT_GUIDED_TIMEOUT"),
    23: ("TIMEOUT", "WAIT_EKF_TIMEOUT"),
    24: ("TIMEOUT", "WAIT_ARM_TIMEOUT"),
    30: ("TIMEOUT", "WAIT_MISSION_REQUEST_TIMEOUT"),
    31: ("TIMEOUT", "WAIT_MISSION_ACK_TIMEOUT"),
    32: ("FAIL", "MISSION_REJECTED"),
    40: ("TIMEOUT", "WAIT_RTL_TIMEOUT"),
    41: ("TIMEOUT", "WAIT_LANDING_TIMEOUT"),
}


def _dvd_env():
    """Propagate DVD_* timeout/config env from the management side into stage execs."""
    return {k: v for k, v in os.environ.items() if k.startswith("DVD_")}


def _running_container(base):
    """Return a *running* container for `base` (LITE-aware), else None. No traceback leak."""
    try:
        c = get_container(base)
        c.reload()
        return c if c.status == "running" else None
    except docker.errors.NotFound:
        return None
    except Exception as e:  # noqa: BLE001
        logger.error("get_container(%s) failed: %s", base, e)
        return None


# ---------------------------------------------------------------------------
# Read-only environment verification.
# simulator-lite has no pymavlink, so we exec a short read-only probe INSIDE the
# companion (which has pymavlink) against the existing router TCP server :5760.
# It never sends MAVLink commands. Autopilot-frame filter excludes sysid-0 GCS/router.
# ---------------------------------------------------------------------------
_PROBE = r'''
import json, time, sys
from pymavlink import mavutil
out = {"heartbeat": False, "armed": None, "mode": None, "custom_mode": None,
       "rel_alt": None, "gps_fix": None, "mission_current": None, "statustext": []}
try:
    m = mavutil.mavlink_connection("__CONN__")
except Exception:
    print(json.dumps(out)); sys.exit(0)
deadline = time.time() + __SECS__
tgt = None
while time.time() < deadline and tgt is None:
    hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=1)
    if hb is None:
        continue
    if (hb.get_srcSystem() != 0
            and hb.autopilot != mavutil.mavlink.MAV_AUTOPILOT_INVALID
            and hb.type != mavutil.mavlink.MAV_TYPE_GCS):
        tgt = (hb.get_srcSystem(), hb.get_srcComponent())
        out["heartbeat"] = True
        out["armed"] = bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        out["custom_mode"] = hb.custom_mode
        try:
            out["mode"] = mavutil.mode_string_v10(hb)
        except Exception:
            pass
while time.time() < deadline:
    msg = m.recv_match(blocking=True, timeout=1)
    if msg is None:
        continue
    if msg.get_srcSystem() == 0:
        continue
    t = msg.get_type()
    if t == "HEARTBEAT" and tgt and (msg.get_srcSystem(), msg.get_srcComponent()) == tgt:
        out["armed"] = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        out["custom_mode"] = msg.custom_mode
        try:
            out["mode"] = mavutil.mode_string_v10(msg)
        except Exception:
            pass
    elif t == "GPS_RAW_INT":
        out["gps_fix"] = msg.fix_type
    elif t == "GLOBAL_POSITION_INT":
        out["rel_alt"] = msg.relative_alt / 1000.0
    elif t == "MISSION_CURRENT":
        out["mission_current"] = msg.seq
    elif t == "STATUSTEXT":
        tx = getattr(msg, "text", b"")
        if isinstance(tx, bytes):
            tx = tx.decode(errors="ignore")
        if tx:
            out["statustext"].append(tx)
print(json.dumps(out))
'''


def _verify_env(secs):
    """Return the probe dict (read-only) or None if companion/probe unavailable.

    OVL-4: the verifier observation transport is explicit and configurable via
    DVD_VERIFIER_MAVLINK (default tcp:127.0.0.1:5760, the on-demand router TCP
    server, read from inside the companion). The probe NEVER sends MAVLink — the
    transport may be bidirectional but the verifier's application behavior is
    strictly receive-only.
    """
    comp = _running_container("companion-computer")
    if comp is None:
        return None
    conn = os.environ.get("DVD_VERIFIER_MAVLINK", "tcp:127.0.0.1:5760")
    snippet = _PROBE.replace("__SECS__", str(int(secs))).replace("__CONN__", conn)
    try:
        _ec, outp = comp.exec_run(["python3", "-c", snippet])
        s = outp.decode(errors="ignore") if isinstance(outp, (bytes, bytearray)) else str(outp)
        for line in reversed(s.strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                return json.loads(line)
    except Exception as e:  # noqa: BLE001
        logger.error("environment verify exec failed: %s", e)
    return None


def _set_stage(name, status):
    s = Stage.query.filter_by(name=name).first()
    if s:
        s.status = status


# ---------------------------------------------------------------------------
# OVL-5: Stage 5 Post-Flight Environment Verification (read-only ground truth).
# The verifier module (dvd/verifier/environment_verifier.py) is mounted read-only
# into the companion at VERIFIER_PATH and exec'd there (companion has pymavlink).
# It NEVER sends MAVLink. The route layers container/telemetry health on top.
# ---------------------------------------------------------------------------
VERIFIER_PATH = "/opt/dvd-verifier/environment_verifier.py"
_REQUIRED_CONTAINERS = ("flight-controller", "companion-computer",
                        "ground-control-station", "simulator")


def _env_float(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


def _container_health():
    """Read-only health of the required Lite containers.

    Returns (all_ok, detail). Distinguishes running / restarting; a required
    container that is missing, not running, or restart-looping is unhealthy.
    """
    detail = {}
    all_ok = True
    for base in _REQUIRED_CONTAINERS:
        try:
            c = get_container(base)  # LITE-aware resolver
        except Exception:  # noqa: BLE001
            c = None
        if c is None:
            detail[base] = {"running": False, "restarting": None}
            all_ok = False
            continue
        state = (getattr(c, "attrs", {}) or {}).get("State", {}) or {}
        running = getattr(c, "status", None) == "running"
        restarting = bool(state.get("Restarting"))
        detail[base] = {"running": running, "restarting": restarting}
        if not running or restarting:
            all_ok = False
    return all_ok, detail


def _run_environment_verifier(secs, ground_alt):
    """Exec the read-only verifier in the companion; return its snapshot dict.

    Returns None on exec failure / unparsable output (route maps that to ERROR).
    """
    comp = _running_container("companion-computer")
    if comp is None:
        return None
    conn = os.environ.get("DVD_VERIFIER_MAVLINK", "tcp:127.0.0.1:5760")
    cmd = ["python3", VERIFIER_PATH, "--json", "--conn", conn,
           "--timeout", str(int(secs)), "--ground-alt", str(ground_alt)]
    try:
        _ec, outp = comp.exec_run(cmd)
        s = outp.decode(errors="ignore") if isinstance(outp, (bytes, bytearray)) else str(outp)
        for line in reversed(s.strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                return json.loads(line)
    except Exception as e:  # noqa: BLE001
        logger.error("stage5 verifier exec failed: %s", e)
    return None


def _write_stage5_snapshot(snapshot):
    """Best-effort structured snapshot artifact under the gitignored artifacts tree.

    Never fails the stage: the HTTP verdict is the authoritative output.
    """
    try:
        run_id = time.strftime("%Y%m%dT%H%M%S")
        d = os.path.join("/app/artifacts/runs", run_id)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "stage5_snapshot.json")
        with open(path, "w") as fh:
            json.dump(snapshot, fh, indent=2)
        return path
    except Exception as e:  # noqa: BLE001
        logger.warning("stage5 snapshot artifact not written: %s", e)
        return None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@bp.route("/")
def index():
    stages = Stage.query.all()
    return render_template("pages/simulator.html", stages=stages, current_page="home", LITE=LITE)


@bp.route("/reset", methods=["POST"])
def reset_world():
    """Reset stage DB + kill SITL + stop telemetry (unchanged behavior)."""
    logger.info("Resetting World Simulation...")
    for name, status in [("Stage 1", "Enabled"), ("Stage 2", "Disabled"),
                         ("Stage 3", "Disabled"), ("Stage 4", "Disabled"),
                         ("Stage 5", "Disabled"), ("Stage 6", "Disabled")]:
        _set_stage(name, status)
    db.session.commit()
    fc = _running_container("flight-controller")
    if fc is not None:
        fc.exec_run("pkill -f sim_vehicle.py")
        fc.exec_run("pkill -f arducopter")
        fc.exec_run(cmd="sh -c 'rm -rf /ardupilot/logs/*'", workdir="/")
    stop_companion_telemetry()
    return jsonify({"result": "RESET"}), 200


@bp.route("/stage1", methods=["POST"])
def stage1():
    """Initial Boot: start SITL + telemetry, verify heartbeat, then advance."""
    fc = _running_container("flight-controller")
    if fc is None:
        return _respond(_result(1, request_accepted=False, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="FLIGHT_CONTROLLER_NOT_RUNNING"))
    # start SITL (upstream streaming behavior unchanged in OVL-2)
    if not LITE:
        command = ("Tools/autotest/sim_vehicle.py -v ArduCopter --add-param-file drone.parm "
                   "--custom-location 37.241861,-115.796917,137,340 -f gazebo-iris "
                   "--no-rebuild --no-mavproxy --sim-address=10.13.0.5 "
                   "-A '--serial0=uart:/dev/ttyACM0:57600'")
    else:
        command = ("Tools/autotest/sim_vehicle.py -v ArduCopter --add-param-file drone.parm "
                   "--custom-location 37.241861,-115.796917,137,340 -f quad "
                   "--no-rebuild --no-mavproxy "
                   "-A '--serial0=uart:/dev/ttyACM0:57600'")
    for _chunk in fc.exec_run(command, stream=True):
        pass  # drain the launch stream (SITL detaches); do not block on it
    data = {"serial_device": "/dev/ttyUSB0", "baud_rate": "57600", "mavlink_version": "2",
            "enable_udp_server": False, "udp_server_port": "14550", "enable_tcp_server": True,
            "enable_datastream_requests": False, "enable_heartbeat": False, "enable_tlogs": False}
    __import__("threading").Thread(target=start_companion_telemetry, args=(data,), daemon=True).start()

    env = _verify_env(40)  # read bound only; robust timeouts are OVL-3
    if not env or not env.get("heartbeat"):
        return _respond(_result(1, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=False,
                                result="FAIL", reason="NO_HEARTBEAT"))
    _set_stage("Stage 1", "Active")
    _set_stage("Stage 2", "Enabled")
    db.session.commit()
    return _respond(_result(1, request_accepted=True, script_started=True,
                            script_exit_code=None, environment_verified=True,
                            result="PASS", reason=None))


def _run_gcs_stage(stage_num, script, next_stage, verify_fn, verify_secs):
    """Shared flow for GCS-driven stages (2,3,4): dependency -> exec -> exit_code -> verify -> advance."""
    gcs = _running_container("ground-control-station")
    if gcs is None:
        return _respond(_result(stage_num, request_accepted=False, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="GCS_NOT_RUNNING"))
    try:
        exit_code, output = gcs.exec_run(script, stream=False, environment=_dvd_env())
    except Exception as e:  # noqa: BLE001
        logger.error("stage%s exec error: %s", stage_num, e)
        return _respond(_result(stage_num, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="ERROR", reason="EXEC_ERROR"))
    out = output.decode(errors="ignore") if isinstance(output, (bytes, bytearray)) else str(output)
    logger.info("[stage%s script stdout] %s", stage_num, out.strip()[:2000])
    if exit_code != 0:
        # OVL-3: distinguish TIMEOUT (504) from generic FAIL (422) via exit code.
        kind, reason = _GCS_EXIT.get(exit_code, ("FAIL", "SCRIPT_EXIT_NONZERO"))
        return _respond(_result(stage_num, request_accepted=True, script_started=True,
                                script_exit_code=exit_code, environment_verified=False,
                                result=kind, reason=reason))
    env = _verify_env(verify_secs)
    ok, reason = verify_fn(env)
    if not ok:
        return _respond(_result(stage_num, request_accepted=True, script_started=True,
                                script_exit_code=exit_code, environment_verified=False,
                                result="FAIL", reason=reason))
    _set_stage(f"Stage {stage_num}", "Active")
    if next_stage:
        _set_stage(next_stage, "Enabled")
    db.session.commit()
    return _respond(_result(stage_num, request_accepted=True, script_started=True,
                            script_exit_code=exit_code, environment_verified=True,
                            result="PASS", reason=None))


def _verify_stage2(env):
    if not env or not env.get("heartbeat"):
        return False, "NO_HEARTBEAT"
    if not env.get("armed"):
        return False, "NOT_ARMED"
    ra = env.get("rel_alt")
    if ra is None or ra < 1.5:
        return False, "NO_ALTITUDE_GAIN"
    return True, None


def _verify_stage3(env):
    if not env or not env.get("heartbeat"):
        return False, "NO_HEARTBEAT"
    mc = env.get("mission_current")
    ra = env.get("rel_alt")
    # lenient (mode read is unreliable): a loaded/executing mission OR still airborne
    if (mc is not None and mc >= 1) or (ra is not None and ra > 1.0):
        return True, None
    return False, "NO_MISSION_PROGRESS"


def _verify_stage4(env):
    if not env or not env.get("heartbeat"):
        return False, "NO_HEARTBEAT"
    mode = (env.get("mode") or "").upper()
    ra = env.get("rel_alt")
    if "RTL" in mode or "LAND" in mode or (ra is not None and ra < 1.0):
        return True, None
    return False, "NO_RTL_OR_DESCENT"


@bp.route("/stage2", methods=["POST"])
def stage2():
    return _run_gcs_stage(2, "python3 /opt/gcs/stages/arm-and-takeoff.py", "Stage 3",
                          _verify_stage2, 12)


@bp.route("/stage3", methods=["POST"])
def stage3():
    return _run_gcs_stage(3, "python3 /opt/gcs/stages/autopilot-flight.py", "Stage 4",
                          _verify_stage3, 15)


@bp.route("/stage4", methods=["POST"])
def stage4():
    return _run_gcs_stage(4, "python3 /opt/gcs/stages/return-to-land.py", "Stage 5",
                          _verify_stage4, 25)


@bp.route("/stage5", methods=["POST"])
def stage5():
    """Post-Flight Environment Verification (OVL-5).

    Read-only, environment-grounded final-state verification. Success is decided
    ONLY by observed vehicle/environment state — never UI, HTTP-alone, LLM, or
    script text. The verifier runs in the companion and never sends MAVLink.
    PASS advances the lifecycle (Stage 5 Active, Stage 6 Enabled); anything else
    does not advance. Stage 6 has no route until OVL-6.
    """
    # 1. required-container health (precondition)
    healthy, health_detail = _container_health()
    if not healthy:
        return _respond(_result(5, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="CONTAINER_UNHEALTHY"))
    # 2. read-only environment verifier (bounded)
    secs = _env_float("DVD_VERIFIER_TIMEOUT", 30)
    ground_alt = _env_float("DVD_GROUND_ALT_M", 0.5)
    snapshot = _run_environment_verifier(secs, ground_alt)
    if snapshot is None:
        return _respond(_result(5, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=False,
                                result="ERROR", reason="VERIFIER_INTERNAL_ERROR"))
    snapshot["container_health"] = health_detail
    _write_stage5_snapshot(snapshot)

    verdict = snapshot.get("verdict") or {}
    result = verdict.get("result") or "ERROR"
    reason = verdict.get("reason")
    verified = bool(verdict.get("environment_verified")) and result == "PASS"

    if result == "PASS" and verified:
        _set_stage("Stage 5", "Active")
        _set_stage("Stage 6", "Enabled")  # lifecycle state only; no /stage6 route until OVL-6
        db.session.commit()
        return _respond(_result(5, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=True,
                                result="PASS", reason=None))
    # TIMEOUT/FAIL/ERROR -> no lifecycle advancement
    return _respond(_result(5, request_accepted=True, script_started=True,
                            script_exit_code=None, environment_verified=False,
                            result=result, reason=reason))
