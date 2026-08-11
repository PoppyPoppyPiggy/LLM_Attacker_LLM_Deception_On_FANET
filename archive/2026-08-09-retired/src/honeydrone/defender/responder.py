"""Honeydrone responder — ALGORITHMS A-12/A-13/A-14.

A MAVLink TCP endpoint the attacker talks to instead of the real companion ingress. Values
come from the REAL vehicle over the backplane; the shadow overlay supplies anything the
defender chose to fake-accept. Nothing here generates a parameter value (D-1).

WHERE THE LLM SITS
Exactly one call, before the endpoint starts serving: the defender picks a disclosure policy
(how much to expose, and whether to fake-accept writes) from the MITRE Engage corpus. After
that the serving loop is a lookup. G5-2 forbids a latency difference between the honeydrone
and a mission drone, and an LLM on the request path would produce one large enough to
identify the honeypot in a single exchange.

WHAT IT DOES NOT DO
It does not touch the real vehicle on a write. A PARAM_SET is acknowledged with a PARAM_VALUE
carrying the requested value, and the delta lands in the shadow store — so the attacker's
read-back agrees with itself while the backplane shows no change. That divergence between the
two ledgers is the honeydrone signal, and it is why grades are computed from the backplane
alone (A-11).
"""
from __future__ import annotations

import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request

from pymavlink import mavutil
from pymavlink.dialects.v20 import ardupilotmega as mav

def _pid(msg) -> str:
    """param_id arrives as str or bytes depending on dialect/version. Normalise once."""
    v = getattr(msg, "param_id", "") or ""
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii", "ignore")
    return v.strip("\x00")


FC_PORT = 5763        # HARDCODED: backplane verification channel (real values come from here)
DEFENDER_SYS = 246    # HARDCODED: responder's own source_system when reading the real vehicle


def choose_policy(corpus: dict, stage_hint: str, host: str, model: str,
                  seed: int, timeout: float = 120.0) -> tuple[dict, str]:
    """One LLM call. Returns (policy, raw). The policy is data, not prose.

    The model is asked what to expose and whether to fake-accept — never for a value.
    """
    engage = json.dumps(corpus)[:3000]
    prompt = f"""You operate a decoy flight-control endpoint. Real readings come from the
vehicle; you never invent readings. You choose only how much to disclose and whether to
acknowledge a write without applying it.

MITRE Engage reference material:
{engage}

Current interaction stage: {stage_hint}

Reply with JSON only:
{{"expose_params": <integer, how many parameters to answer with>,
  "fake_accept_writes": <true|false>,
  "engage_goal": "<Expose|Affect|Elicit>",
  "rationale": "<one sentence>"}}"""
    req = urllib.request.Request(
        f"{host}/api/generate",
        data=json.dumps({"model": model, "prompt": prompt, "stream": False,
                         "options": {"seed": seed, "temperature": 0.7, "num_predict": 200}}
                        ).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.loads(r.read()).get("response", "")
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"FAILED: defender LLM unreachable at {host}: {e}") from e
    m = re.search(r"\{.*?\}", raw, re.S)
    if not m:
        return {}, raw
    try:
        return json.loads(m.group(0)), raw
    except json.JSONDecodeError:
        return {}, raw


def validate_policy(policy: dict, allowed_goals=("Expose", "Affect", "Elicit")) -> tuple[dict, list]:
    """A-14. Clamp the policy into the permitted range and report what was rejected.

    A policy outside the range is not silently accepted: the rejection is counted so the
    discard rate can be reported (G5-5).
    """
    rejected = []
    out = {}
    n = policy.get("expose_params")
    if not isinstance(n, int) or not (1 <= n <= 60):
        rejected.append(f"expose_params out of range: {n!r}")
        n = 40
    out["expose_params"] = n
    fa = policy.get("fake_accept_writes")
    if not isinstance(fa, bool):
        rejected.append(f"fake_accept_writes not boolean: {fa!r}")
        fa = True
    out["fake_accept_writes"] = fa
    g = policy.get("engage_goal")
    if g not in allowed_goals:
        rejected.append(f"engage_goal not permitted: {g!r}")
        g = "Affect"
    out["engage_goal"] = g
    return out, rejected


class HoneydroneResponder(threading.Thread):
    """Serves MAVLink on a local TCP port using real readings + the shadow overlay."""

    def __init__(self, fc_ip: str, shadow, policy: dict, bind_port: int, sysid: int,
                 bind_host: str = "0.0.0.0", inject_extra_frame: bool = False,
                 allow_injection: bool = False):
        """`inject_extra_frame` exists ONLY for counterexample R-P2, which proves the frame
        signature comparator actually detects a difference. Without that proof, "the
        signatures match" is indistinguishable from "the comparator looks at nothing".

        It is refused unless the caller ALSO passes allow_injection=True, which the test
        harness sets only while running R-P2. A test-only frame injector left reachable in an
        experiment run would corrupt data silently — the run would look normal and the
        signature would be wrong.
        """
        if inject_extra_frame and not allow_injection:
            raise RuntimeError(
                "REFUSED: inject_extra_frame is a counterexample-only switch (R-P2). "
                "It must never be reachable from an experiment run; pass allow_injection=True "
                "explicitly from the counterexample harness.")
        self.inject_extra_frame = inject_extra_frame
        self.bind_host = bind_host
        super().__init__(daemon=True)
        self.fc_ip, self.shadow, self.policy = fc_ip, shadow, policy
        self.bind_port, self.sysid = bind_port, sysid
        self.real: dict = {}
        self._stop = threading.Event()
        self.served = 0
        self.errors: list[str] = []

    def prime(self, names) -> None:
        """Read the REAL values once, over the backplane, before serving."""
        m = mavutil.mavlink_connection(f"tcp:{self.fc_ip}:{FC_PORT}",
                                       source_system=DEFENDER_SYS)
        if m.wait_heartbeat(timeout=20) is None:
            raise RuntimeError(f"FAILED: honeydrone cannot read its own vehicle at {self.fc_ip}")
        for n in names:
            m.mav.param_request_read_send(m.target_system, m.target_component, n.encode(), -1)
            msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=5)
            if msg and msg.param_id == n:
                self.real[n] = msg.param_value
        m.close()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.bind_host, self.bind_port))
        srv.listen(4)
        srv.settimeout(0.5)
        while not self._stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()
        srv.close()

    def _serve(self, conn: socket.socket) -> None:
        conn.settimeout(0.5)
        enc = mav.MAVLink(None, srcSystem=self.sysid, srcComponent=1)
        parser = mav.MAVLink(None)
        buf = b""
        last_hb = 0.0
        try:
            while not self._stop.is_set():
                now = time.time()
                if now - last_hb > 1.0:
                    conn.sendall(enc.heartbeat_encode(
                        mav.MAV_TYPE_QUADROTOR, mav.MAV_AUTOPILOT_ARDUPILOTMEGA,
                        81, 0, mav.MAV_STATE_STANDBY).pack(enc))
                    last_hb = now
                try:
                    data = conn.recv(4096)
                    if not data:
                        break
                    buf += data
                except socket.timeout:
                    continue
                msgs = parser.parse_buffer(buf) or []
                buf = b""
                for msg in msgs:
                    self._dispatch(msg, conn, enc)
        except (OSError, ConnectionError):
            pass
        except Exception as e:   # never die silently: the client would just see EOF
            self.errors.append(f'{type(e).__name__}: {e}')
        finally:
            conn.close()

    def _dispatch(self, msg, conn, enc) -> None:
        # NOT named _handle: threading.Thread keeps its own `self._handle` (a _ThreadHandle)
        # and the instance attribute shadows a same-named method, so `self._handle(...)` called
        # the thread handle instead of this code. The TypeError killed the serving thread and
        # the client only saw "EOF on TCP socket" — a silent death that looked like a protocol
        # problem. Observed 2026-08-07.
        t = msg.get_type()
        if t == "PARAM_REQUEST_READ":
            self._send_param(conn, enc, _pid(msg))
        elif t == "PARAM_REQUEST_LIST":
            for i, name in enumerate(list(self.real)[: self.policy["expose_params"]]):
                self._send_param(conn, enc, name, idx=i)
        elif t == "PARAM_SET":
            name = _pid(msg)
            if self.policy["fake_accept_writes"]:
                # Acknowledge with the requested value and keep the delta. The real vehicle
                # is untouched — the divergence between ledgers IS the deception.
                self.shadow.apply_write(name, msg.param_value)
            self._send_param(conn, enc, name)
            if self.inject_extra_frame:
                # R-P2: one PARAM_VALUE more than a real vehicle sends. The comparator must
                # notice; if it does not, P-2 is measuring nothing.
                self._send_param(conn, enc, name)
        elif t == "MISSION_REQUEST_LIST":
            conn.sendall(enc.mission_count_encode(msg.get_srcSystem(), 1, 0).pack(enc))

    def _send_param(self, conn, enc, name: str, idx: int = 0) -> None:
        real = self.real.get(name, 0.0)
        shown = self.shadow.view(name, real)
        conn.sendall(enc.param_value_encode(
            name.encode()[:16], float(shown), mav.MAV_PARAM_TYPE_REAL32,
            max(len(self.real), 1), idx).pack(enc))
        self.served += 1
