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
#   OVL-6 adds structured event logging + Stage 6 episode finalization/recovery.
import json
import logging
import os
import sys
import time

import docker  # for docker.errors.NotFound
from flask import jsonify, render_template

from models import Stage
from extensions import db
from . import bp
from .utils import get_container, LITE
from .bridge import start_companion_telemetry, stop_companion_telemetry

logger = logging.getLogger(__name__)

# OVL-6: research-owned runtime modules (event logger + episode helpers) are mounted
# read-only at /opt/dvd-runtime. Import is best-effort: if unavailable, event logging
# is skipped and environment/Verifier truth remains authoritative (never blocked).
if "/opt/dvd-runtime" not in sys.path:
    sys.path.insert(0, "/opt/dvd-runtime")
try:
    import event_logger as _elog
    import episode as _ep
    _RUNTIME_OK = True
except Exception as _e:  # noqa: BLE001
    logger.warning("OVL-6 runtime modules unavailable: %s", _e)
    _RUNTIME_OK = False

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
    # OVL-6: mirror the (already-decided) stage result into the episode event log.
    # The log records the outcome; it never decides it.
    _emit("STAGE_RESULT", stage=res["stage"], result=res["result"], reason=res["reason"],
          data={"environment_verified": res["environment_verified"],
                "script_exit_code": res["script_exit_code"]})
    return jsonify(res), _HTTP.get(res["result"], 500)


# ---------------------------------------------------------------------------
# OVL-6: episode identity + structured event logging (best-effort; never blocks a
# stage). Episode state persists across stateless Flask requests via small JSON
# files under the gitignored artifacts tree. One run -> many episodes.
# ---------------------------------------------------------------------------
ARTIFACTS_ROOT = "/app/artifacts"
RUNS_ROOT = os.path.join(ARTIFACTS_ROOT, "runs")
EPISODE_STATE = os.path.join(ARTIFACTS_ROOT, "current_episode.json")
RUN_STATE = os.path.join(ARTIFACTS_ROOT, "current_run.json")
PINNED_UPSTREAM = "d757a31aa7da091c1ee1d649efcd0b3d6ba28580"


def _episode_writer_and_ctx():
    """Return (writer, ctx) for the current episode, or (None, None). Best-effort."""
    if not _RUNTIME_OK:
        return None, None
    ctx = _ep.load_state(EPISODE_STATE)
    if not ctx:
        return None, None
    try:
        w = _elog.EpisodeEventWriter(ctx["episode_dir"], ctx["run_id"], ctx["episode_id"])
        return w, ctx
    except Exception as e:  # noqa: BLE001
        logger.warning("episode writer init failed: %s", e)
        return None, None


def _ensure_episode():
    """Mint a fresh episode (called at Stage 1). Reuses the run id. (writer, ctx)|(None,None)."""
    if not _RUNTIME_OK:
        return None, None
    try:
        run = _ep.load_state(RUN_STATE)
        run_id = run["run_id"] if run else _ep.generate_run_id()
        if not run:
            _ep.save_state(RUN_STATE, {"run_id": run_id})
        episode_id = _ep.generate_episode_id()
        episode_dir = os.path.join(RUNS_ROOT, run_id, episode_id)
        os.makedirs(episode_dir, exist_ok=True)
        ctx = {
            "run_id": run_id,
            "episode_id": episode_id,
            "seed": os.environ.get("DVD_EPISODE_SEED"),  # None -> null (never invented)
            "started_at": _elog.utc_now(),
            "episode_dir": episode_dir,
        }
        _ep.save_state(EPISODE_STATE, ctx)
        return _elog.EpisodeEventWriter(episode_dir, run_id, episode_id), ctx
    except Exception as e:  # noqa: BLE001
        logger.warning("episode create failed: %s", e)
        return None, None


def _emit(event_type, **kw):
    """Best-effort event emit to the current episode (no-op if none/unavailable)."""
    w, _ = _episode_writer_and_ctx()
    if w is not None:
        try:
            w.emit(event_type, **kw)
        except Exception as e:  # noqa: BLE001
            logger.warning("event emit %s failed: %s", event_type, e)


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


# A3 Multi-UAV integration adaptation (narrow, backward-compatible): resolve
# containers within THIS pod only. DVD_POD_PREFIX="" (default) keeps the frozen
# single-pod behavior (get_container -> "<base>-lite"); DVD_POD_PREFIX="md1-"
# scopes lookups to that pod's containers (e.g. "md1-flight-controller-lite").
DVD_POD_PREFIX = os.environ.get("DVD_POD_PREFIX", "")
DVD_POD_ID = os.environ.get("DVD_POD_ID")


def _pod_container(base):
    """Docker container object for `base`, scoped to this pod. Raises NotFound."""
    if DVD_POD_PREFIX:
        full = f"{DVD_POD_PREFIX}{base}-lite" if LITE else f"{DVD_POD_PREFIX}{base}"
        return docker.from_env().containers.get(full)
    return get_container(base)  # frozen single-pod default


def _running_container(base):
    """Return a *running* pod-scoped container for `base`, else None. No traceback leak."""
    try:
        c = _pod_container(base)
        c.reload()
        return c if c.status == "running" else None
    except docker.errors.NotFound:
        return None
    except Exception as e:  # noqa: BLE001
        logger.error("container lookup(%s) failed: %s", base, e)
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
            c = _pod_container(base)  # pod-scoped, LITE-aware resolver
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

    OVL-6: write into the current episode directory when one exists (Stage 6 reads
    it there); otherwise fall back to a timestamped runs dir. Never fails the stage.
    """
    try:
        _w, ctx = _episode_writer_and_ctx()
        d = ctx["episode_dir"] if ctx else os.path.join(RUNS_ROOT, time.strftime("%Y%m%dT%H%M%S"))
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "stage5_snapshot.json")
        with open(path, "w") as fh:
            json.dump(snapshot, fh, indent=2)
        return path
    except Exception as e:  # noqa: BLE001
        logger.warning("stage5 snapshot artifact not written: %s", e)
        return None


# ---------------------------------------------------------------------------
# OVL-6: Stage 6 Episode Finalization / Recovery helpers.
# Stage 6 PRESERVES the already-determined episode outcome (never re-decides it):
# a Stage-6 PASS means finalization+recovery succeeded, NOT "the defense won".
# ---------------------------------------------------------------------------
def _write_json(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=2)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning("write %s failed: %s", path, e)
        return False


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return None


def _provenance():
    return {
        "repository_commit": os.environ.get("DVD_REPO_COMMIT"),   # None -> null (honest)
        "upstream_dvd_commit": os.environ.get("DVD_UPSTREAM_COMMIT", PINNED_UPSTREAM),
        "overlay_phase": os.environ.get("DVD_OVERLAY_PHASE", "OVL-6"),
    }


def _timeout_config():
    return {
        "verifier_timeout_s": _env_float("DVD_VERIFIER_TIMEOUT", 30),
        "ground_alt_m": _env_float("DVD_GROUND_ALT_M", 0.5),
        "note": "stage-script MAVLink waits are GCS-side (OVL-3, DVD_WAIT_*)",
    }


def _endpoint_config():
    return {
        "gcs_operational": "udp:0.0.0.0:14550",
        "stage_control": os.environ.get("DVD_STAGE_MAVLINK", "udpin:127.0.0.1:14551"),
        "verifier": os.environ.get("DVD_VERIFIER_MAVLINK", "tcp:127.0.0.1:5760"),
    }


def _final_vehicle_summary(snapshot):
    if not snapshot:
        return None
    v = snapshot.get("vehicle") or {}
    p = snapshot.get("position") or {}
    return {
        "system_id": v.get("system_id"),
        "armed": v.get("armed"),
        "mode": v.get("mode"),
        "relative_altitude_m": p.get("relative_altitude_m"),
    }


def _router_count(comp):
    """LIVE mavlink-routerd count in the companion (0 when stopped), or None.

    Excludes <defunct> zombies: a killed router lingers as a zombie until the Flask
    parent reaps it, and a zombie is not a running router.
    """
    if comp is None:
        return None
    try:
        cmd = ["sh", "-c",
               "ps -eo stat=,comm= | awk '$2==\"mavlink-routerd\" && $1 !~ /Z/' | wc -l"]
        _ec, out = comp.exec_run(cmd)
        s = out.decode(errors="ignore") if isinstance(out, (bytes, bytearray)) else str(out)
        s = s.strip()
        return int(s) if s.isdigit() else 0
    except Exception:  # noqa: BLE001
        return None


def _recover_runtime():
    """Reuse the safe reset mechanisms: stop SITL + telemetry. (ok, reason).

    The on-demand mavlink-router is stopped deterministically (it does not respawn),
    confirmed with a bounded wait. SITL is DVD-supervised and crash-loops until the
    next Stage 1 re-initialises it — that is the canonical post-reset state, so we do
    not treat a respawning SITL as a recovery failure.
    """
    try:
        fc = _running_container("flight-controller")
        if fc is not None:
            fc.exec_run("pkill -f sim_vehicle.py")
            fc.exec_run("pkill -f arducopter")
            fc.exec_run(cmd="sh -c 'rm -rf /ardupilot/logs/*'", workdir="/")
        # Stop telemetry via the app path, then deterministically enforce it with a
        # scoped kill in the companion (docker exec, never depends on the companion
        # Flask being responsive; scoped to mavlink-routerd so it never hits SITL).
        stop_companion_telemetry()
        comp = _running_container("companion-computer")
        if comp is not None:
            comp.exec_run(["pkill", "-x", "mavlink-routerd"])
        end = time.monotonic() + 8
        while (_router_count(comp) or 0) != 0 and time.monotonic() < end:
            comp.exec_run(["pkill", "-x", "mavlink-routerd"])
            time.sleep(1)
        if (_router_count(comp) or 0) != 0:
            return False, "ROUTER_STILL_RUNNING"
        return True, None
    except Exception as e:  # noqa: BLE001
        logger.error("runtime recovery error: %s", e)
        return False, "RUNTIME_RESET_FAILED"


def _reset_lifecycle():
    for name, status in [("Stage 1", "Enabled"), ("Stage 2", "Disabled"),
                         ("Stage 3", "Disabled"), ("Stage 4", "Disabled"),
                         ("Stage 5", "Disabled"), ("Stage 6", "Disabled")]:
        _set_stage(name, status)
    db.session.commit()


def _verify_recovery():
    """Verify environment state matches the expected post-reset state. (ready, reason, diag).

    Deterministic checks: containers healthy, telemetry/router stopped (routerd==0),
    lifecycle reset, Stage-1 callable. SITL presence is DIAGNOSTIC only — DVD-Lite
    supervises/crash-loops arducopter and the next Stage 1 re-initialises it, so it is
    recorded, not treated as a failure.
    """
    diag = {}
    healthy, _ = _container_health()
    diag["containers_healthy"] = healthy
    if not healthy:
        return False, "CONTAINER_UNHEALTHY", diag
    fc = _running_container("flight-controller")
    if fc is None:
        return False, "RECOVERY_VERIFY_FAILED", diag
    comp = _running_container("companion-computer")
    diag["router_count"] = _router_count(comp)
    if (diag["router_count"] or 0) != 0:
        return False, "ROUTER_STILL_RUNNING", diag
    try:
        _ec, out = fc.exec_run(["pgrep", "-f", "arducopter"])
        s = out.decode(errors="ignore") if isinstance(out, (bytes, bytearray)) else str(out)
        diag["sitl_present"] = bool(s.strip())
        diag["sitl_note"] = "dvd_supervised_reinitialised_by_next_stage1"
    except Exception:  # noqa: BLE001
        diag["sitl_present"] = None
    s1 = Stage.query.filter_by(name="Stage 1").first()
    diag["stage1_enabled"] = bool(s1 and s1.status == "Enabled")
    if not diag["stage1_enabled"]:
        return False, "RECOVERY_VERIFY_FAILED", diag  # Stage-1 not ready for next episode
    return True, None, diag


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
    # OVL-6: reset is an episode boundary — drop stale episode state so the next
    # Stage 1 mints a fresh episode. The run id persists across episodes.
    if _RUNTIME_OK:
        _ep.clear_state(EPISODE_STATE)
    return jsonify({"result": "RESET"}), 200


@bp.route("/stage1", methods=["POST"])
def stage1():
    """Initial Boot: start SITL + telemetry, verify heartbeat, then advance."""
    # OVL-6: Stage 1 begins a fresh episode.
    _w, _ctx = _ensure_episode()
    if _w is not None:
        _w.emit("EPISODE_START", stage=1,
                data={"run_id": _ctx["run_id"], "episode_id": _ctx["episode_id"],
                      "seed": _ctx["seed"], "node_id": DVD_POD_ID,
                      "vehicle_sysid": os.environ.get("DVD_VEHICLE_SYSID")})
    _emit("STAGE_REQUEST", stage=1)
    fc = _running_container("flight-controller")
    if fc is None:
        _emit("STAGE_PRECONDITION", stage=1, reason="FLIGHT_CONTROLLER_NOT_RUNNING")
        return _respond(_result(1, request_accepted=False, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="FLIGHT_CONTROLLER_NOT_RUNNING"))
    # A3 Multi-UAV integration adaptation (backward-compatible): apply a pod-specific
    # ground-truth vehicle SYSID. A second --add-param-file is applied AFTER drone.parm
    # so its SYSID_THISMAV wins deterministically over the frozen default (SYSID 1).
    # DVD_VEHICLE_SYSID unset -> frozen single-pod behavior (SYSID_THISMAV=1).
    _sysid_arg = ""
    _sysid = os.environ.get("DVD_VEHICLE_SYSID")
    if _sysid:
        try:
            _n = int(_sysid)
            fc.exec_run(["sh", "-c", "printf 'SYSID_THISMAV %d\\n' > /tmp/pod_sysid.parm" % _n])
            _sysid_arg = " --add-param-file /tmp/pod_sysid.parm"
        except (TypeError, ValueError):
            logger.warning("invalid DVD_VEHICLE_SYSID=%r; using frozen default", _sysid)
    # A3/N1-2 Multi-UAV integration adaptation (backward-compatible): a pod-specific SITL
    # home so multiple pods occupy DISTINCT geographic positions (a T3 formation) instead of
    # the shared default. DVD_HOME_LAT/LON/ALT unset -> frozen single-pod home. Heading fixed.
    # `or` (not get-default): compose passes these as EMPTY strings when unset, and an
    # empty string must fall back to the frozen single-pod home, not blank the location.
    _home = "%s,%s,%s,340" % (os.environ.get("DVD_HOME_LAT") or "37.241861",
                              os.environ.get("DVD_HOME_LON") or "-115.796917",
                              os.environ.get("DVD_HOME_ALT") or "137")
    # start SITL (upstream streaming behavior unchanged in OVL-2)
    if not LITE:
        command = ("Tools/autotest/sim_vehicle.py -v ArduCopter --add-param-file drone.parm"
                   + _sysid_arg +
                   " --custom-location " + _home + " -f gazebo-iris "
                   "--no-rebuild --no-mavproxy --sim-address=10.13.0.5 "
                   "-A '--serial0=uart:/dev/ttyACM0:57600'")
    else:
        command = ("Tools/autotest/sim_vehicle.py -v ArduCopter --add-param-file drone.parm"
                   + _sysid_arg +
                   " --custom-location " + _home + " -f quad "
                   "--no-rebuild --no-mavproxy "
                   "-A '--serial0=uart:/dev/ttyACM0:57600'")
    for _chunk in fc.exec_run(command, stream=True):
        pass  # drain the launch stream (SITL detaches); do not block on it
    data = {"serial_device": "/dev/ttyUSB0", "baud_rate": "57600", "mavlink_version": "2",
            "enable_udp_server": False, "udp_server_port": "14550", "enable_tcp_server": True,
            "enable_datastream_requests": False, "enable_heartbeat": False, "enable_tlogs": False}
    _emit("SCRIPT_START", stage=1, data={"action": "sitl_boot+telemetry_start"})
    __import__("threading").Thread(target=start_companion_telemetry, args=(data,), daemon=True).start()

    _emit("STAGE_VERIFY", stage=1)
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
    _emit("STAGE_REQUEST", stage=stage_num)
    gcs = _running_container("ground-control-station")
    if gcs is None:
        _emit("STAGE_PRECONDITION", stage=stage_num, reason="GCS_NOT_RUNNING")
        return _respond(_result(stage_num, request_accepted=False, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="GCS_NOT_RUNNING"))
    _emit("SCRIPT_START", stage=stage_num, data={"script": script})
    try:
        exit_code, output = gcs.exec_run(script, stream=False, environment=_dvd_env())
    except Exception as e:  # noqa: BLE001
        logger.error("stage%s exec error: %s", stage_num, e)
        return _respond(_result(stage_num, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="ERROR", reason="EXEC_ERROR"))
    out = output.decode(errors="ignore") if isinstance(output, (bytes, bytearray)) else str(output)
    logger.info("[stage%s script stdout] %s", stage_num, out.strip()[:2000])
    _emit("SCRIPT_EXIT", stage=stage_num, data={"exit_code": exit_code})
    if exit_code != 0:
        # OVL-3: distinguish TIMEOUT (504) from generic FAIL (422) via exit code.
        kind, reason = _GCS_EXIT.get(exit_code, ("FAIL", "SCRIPT_EXIT_NONZERO"))
        return _respond(_result(stage_num, request_accepted=True, script_started=True,
                                script_exit_code=exit_code, environment_verified=False,
                                result=kind, reason=reason))
    _emit("STAGE_VERIFY", stage=stage_num)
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
    does not advance. Stage 6 finalization/recovery is OVL-6.
    """
    _emit("STAGE_REQUEST", stage=5)
    # 1. required-container health (precondition)
    healthy, health_detail = _container_health()
    if not healthy:
        _emit("STAGE_PRECONDITION", stage=5, reason="CONTAINER_UNHEALTHY")
        return _respond(_result(5, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="CONTAINER_UNHEALTHY"))
    # 2. read-only environment verifier (bounded)
    secs = _env_float("DVD_VERIFIER_TIMEOUT", 30)
    ground_alt = _env_float("DVD_GROUND_ALT_M", 0.5)
    _emit("STAGE_VERIFY", stage=5)
    snapshot = _run_environment_verifier(secs, ground_alt)
    if snapshot is None:
        return _respond(_result(5, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=False,
                                result="ERROR", reason="VERIFIER_INTERNAL_ERROR"))
    snapshot["container_health"] = health_detail
    snap_path = _write_stage5_snapshot(snapshot)
    _emit("ENVIRONMENT_SNAPSHOT", stage=5,
          data={"snapshot_path": snap_path,
                "vehicle": snapshot.get("vehicle"), "verdict": snapshot.get("verdict")})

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


@bp.route("/stage6", methods=["POST"])
def stage6():
    """Episode Finalization / Recovery (OVL-6).

    Runtime infrastructure — NOT a scientific verdict. It PRESERVES the already
    -determined Stage-5 outcome, flushes structured events, writes episode
    metadata/summary/final snapshot, then recovers the runtime for the next
    episode. A Stage-6 PASS means finalization+recovery succeeded, NOT "the
    defense won". Requires Stage 5 to have completed (Stage 6 Enabled).
    """
    # 1. precondition: Stage 6 must be Enabled (i.e. Stage 5 PASSed)
    s6 = Stage.query.filter_by(name="Stage 6").first()
    if s6 is None or s6.status not in ("Enabled", "Active"):
        return _respond(_result(6, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="BLOCKED", reason="STAGE5_NOT_COMPLETE"))
    w, ctx = _episode_writer_and_ctx()
    if w is None or ctx is None:
        return _respond(_result(6, request_accepted=True, script_started=False,
                                script_exit_code=None, environment_verified=False,
                                result="ERROR", reason="FINALIZATION_INTERNAL_ERROR"))
    w.emit("EPISODE_FINALIZE", stage=6)
    w.emit("RECOVERY_START", stage=6)

    # 2. preserve Stage-5 snapshot + outcome (already decided; never re-decided here)
    stage5_snap = _read_json(os.path.join(ctx["episode_dir"], "stage5_snapshot.json"))
    s5_verdict = (stage5_snap or {}).get("verdict") or {}
    stage5_result = s5_verdict.get("result")
    stage5_reason = s5_verdict.get("reason")
    environment_verified = bool(s5_verdict.get("environment_verified"))

    # 3. write artifacts BEFORE resetting the environment (never lose them)
    meta = _ep.build_episode_metadata(
        run_id=ctx["run_id"], episode_id=ctx["episode_id"], seed=ctx.get("seed"),
        started_at=ctx.get("started_at"), pod_id=DVD_POD_ID,
        vehicle_sysid=os.environ.get("DVD_VEHICLE_SYSID"), **_provenance(),
        timeout_config=_timeout_config(), endpoint_config=_endpoint_config())
    meta["finalized_at"] = _elog.utc_now()
    meta_path = os.path.join(ctx["episode_dir"], "episode_metadata.json")
    final_snap_path = os.path.join(ctx["episode_dir"], "final_environment_snapshot.json")
    ok_meta = _write_json(meta_path, meta)
    ok_final = _write_json(final_snap_path, stage5_snap or {"note": "no_stage5_snapshot"})
    if not (ok_meta and ok_final):
        w.emit("RECOVERY_RESULT", stage=6, result="FAIL", reason="ARTIFACT_FLUSH_FAILED")
        return _respond(_result(6, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=False,
                                result="FAIL", reason="ARTIFACT_FLUSH_FAILED"))

    # 4. recover runtime (safe reset mechanisms) AFTER artifacts are preserved
    recovered, rec_reason = _recover_runtime()
    # 5. reset lifecycle to the initial episode state
    _reset_lifecycle()
    # 6. verify recovery / next-episode readiness (environment state, not exit codes)
    ready, ready_reason, recovery_diag = _verify_recovery()
    recovery_success = recovered and ready
    final_reason = None if recovery_success else (rec_reason or ready_reason or "RECOVERY_FAILED")

    # 7. episode summary (conserves outcome; no research metrics)
    summary = _ep.build_episode_summary(
        run_id=ctx["run_id"], episode_id=ctx["episode_id"], seed=ctx.get("seed"),
        started_at=ctx.get("started_at"), finalized_at=meta["finalized_at"],
        final_stage_reached=6, stage5_result=stage5_result, stage5_reason=stage5_reason,
        environment_verified=environment_verified,
        final_vehicle_state_summary=_final_vehicle_summary(stage5_snap),
        recovery_success=recovery_success, pod_id=DVD_POD_ID,
        artifact_paths={
            "events": os.path.join(ctx["episode_dir"], "events.jsonl"),
            "episode_metadata": meta_path,
            "stage5_snapshot": os.path.join(ctx["episode_dir"], "stage5_snapshot.json"),
            "final_environment_snapshot": final_snap_path,
            "episode_summary": os.path.join(ctx["episode_dir"], "episode_summary.json"),
        })
    _write_json(os.path.join(ctx["episode_dir"], "episode_summary.json"), summary)

    w.emit("RECOVERY_RESULT", stage=6, result="PASS" if recovery_success else "FAIL",
           reason=final_reason, data={"recovery": recovery_diag})
    w.emit("EPISODE_FINALIZED", stage=6,
           data={"recovery_success": recovery_success,
                 "episode_result_preserved": {"stage5_result": stage5_result,
                                              "environment_verified": environment_verified}})

    if not recovery_success:
        resp = _respond(_result(6, request_accepted=True, script_started=True,
                                script_exit_code=None, environment_verified=False,
                                result="FAIL", reason=final_reason))
        _ep.clear_state(EPISODE_STATE)  # episode consumed; run persists
        return resp
    resp = _respond(_result(6, request_accepted=True, script_started=True,
                            script_exit_code=None, environment_verified=True,
                            result="PASS", reason=None))
    _ep.clear_state(EPISODE_STATE)
    return resp
