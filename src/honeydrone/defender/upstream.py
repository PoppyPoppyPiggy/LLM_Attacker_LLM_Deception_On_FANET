"""The companion-private link to mavlink-routerd — ALGORITHMS V-14(S-03) (B)(D).

    attacker → companion :5760 [interceptor] → 127.0.0.1:5761 [THIS] ← routerd → FC

WHY THE ARROW POINTS THAT WAY
Before S-03 the interceptor dialled OUT to a router listening on `:5761`, and that port was
open on every interface hd1 had. Measured from the attacker sidecar (2026-08-11):
`[22, 554, 3000, 5760, 5761]` on hd1 against `[22, 554, 3000, 5760]` on all four mission
drones. One TCP connect scan identified the decoy — no timing analysis, no protocol
knowledge required.

Two obvious repairs do not work here:
  * bind the router's TCP server to loopback — mavlink-router v4 has no bind address for its
    TCP server, only `-t/--tcp-port`, and it binds the wildcard.
  * firewall the port — the companion image ships neither `iptables` nor `nft`.
  * open `:5761` on all five nodes so they match — forbidden. Widening the public surface until
    everyone shares the tell is not removing it.

So the direction is reversed instead: the router runs with `-t 0` (no TCP server at all) and
`-p 127.0.0.1:5761` (TCP endpoint CLIENT), and this module is what it connects to. The listener
binds 127.0.0.1 explicitly, so the port exists in no interface's view but the companion's own.
Identical on all five nodes.

WHAT THAT COSTS, AND WHY IT IS NOT A REGRESSION
A router that dials out gives us ONE link, so this object multiplexes it across however many
attacker sessions exist. That is what mavlink-router itself was doing: a PARAM_VALUE is a
broadcast, and the router already copied it to every connected TCP client. Fanning out here
reproduces the same semantics one hop earlier.

THE WAITER, AND THE BUG IT IS BUILT AROUND (V-13(B) 개정, re-measured)
`PARAM_VALUE` carries nothing that says which request it answers. A previous version solicited
its own reads and picked replies out of the stream BY NAME with no deadline; when the attacker's
own read arrived first the slot was consumed by the wrong frame, was never refilled, and every
subsequent reply was eaten (observed: missing_rate 0.975). So the waiter here is armed for a
single round trip, holds a hard deadline, is the only armed waiter on the node at any moment,
and is disarmed by whichever comes first — the frame or the deadline. A frame it consumes is
NOT fanned out; a frame it does not consume goes to every session untouched.
"""
from __future__ import annotations

import queue
import socket
import threading
import time

from pymavlink.dialects.v20 import ardupilotmega as mav

# HARDCODED: loopback only. Not a parameter with a default — a caller that could pass
# "0.0.0.0" would reintroduce exactly the tell this module exists to remove.
PRIVATE_HOST = "127.0.0.1"

GCS_SYSID = 255            # HARDCODED: the router announces itself as this; not the vehicle
MAV_AUTOPILOT_INVALID = 8  # HARDCODED: MAVLink enum; the router's own heartbeat carries it

# HARDCODED: per-session fan-out backlog. A PARAM_REQUEST_LIST answer is ~1400 frames, so the
# queue has to hold a full enumeration burst; beyond that a session that cannot keep up is
# closed rather than silently dropping frames, because dropping them would show up as this
# node's own missing rate (A07) and be indistinguishable from a defect in the vehicle.
SESSION_BACKLOG = 8192

# Queue marker for a frame that answers a suppressed write. It travels the session queue like
# any other response so that the pump thread, not the requesting thread, writes it out.
_PROTECTED_ACK = "protected_ack"


class UpstreamDown(RuntimeError):
    """No router is connected. Nothing may be synthesized in its place."""


class _Subscriber:
    """One session's view of the vehicle stream.

    `alive` exists so an overflow is not a silent amputation: dropping the queue alone would
    leave the session's reader blocked forever on a queue nothing writes to any more, i.e. an
    attacker connection that stays open and stops answering. That is a behaviour no mission
    drone has, so it has to end the session instead.
    """

    def __init__(self, maxsize: int):
        self.q: queue.Queue = queue.Queue(maxsize=maxsize)
        self.alive = threading.Event()
        self.alive.set()


class _Waiter:
    """One outstanding correlation slot. See the module docstring for why it is this narrow.

    WHERE THE MATCHED FRAME GOES (2026-08-11)
    With no `sub`, the frame is handed straight back to whoever is waiting — that is the startup
    priming path, where no session exists yet. With a `sub`, the frame is put on THAT SESSION'S
    QUEUE instead, so it is written out by the same pump thread that writes every other response.
    The difference is not cosmetic: handing it back directly let a suppressed write's
    acknowledgement overtake telemetry the vehicle had already queued, and made the honeydrone's
    write faster than every mission drone's in C1, C2 and C3 alike.

    `ctx` is whatever the caller needs back when the slot completes; this module never reads it.
    """

    def __init__(self, param: str, deadline: float, sub=None):
        self.param, self.deadline, self.sub = param, deadline, sub
        self.msg = None
        self.error: str | None = None
        self.ctx: dict = {}
        self._done = threading.Event()

    def deliver(self, msg) -> None:
        self.msg = msg
        self._done.set()

    def fail(self, reason: str) -> None:
        self.error = reason
        self._done.set()

    def wait(self):
        self._done.wait(timeout=max(0.0, self.deadline - time.monotonic()))
        return self.msg


class UpstreamLink(threading.Thread):
    """Owns the router link, the FC's own truth, and the single correlation slot."""

    def __init__(self, port: int, log=None, host: str = PRIVATE_HOST):
        super().__init__(daemon=True)
        self.port, self.host = port, host
        self._log = log or (lambda **kw: None)
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._subs: dict[int, queue.Queue] = {}
        self._subs_lock = threading.Lock()
        self._next_sub = 0
        self._waiter: _Waiter | None = None
        self._waiter_lock = threading.Lock()
        # The vehicle's own answers, learned by watching. Never invented: a parameter this node
        # has not seen the FC report has no entry, and the caller must fail closed rather than
        # guess a value or a wire shape (V-13(B), V-14(C)).
        self.fc_value: dict[str, float] = {}
        self.wire_shape: dict[str, tuple] = {}
        self.vehicle: tuple[int, int] | None = None
        self.connected = threading.Event()
        self.enc = mav.MAVLink(None, srcSystem=GCS_SYSID, srcComponent=1)

    # -- lifecycle -------------------------------------------------------------
    def stop(self):
        self._stop.set()

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))          # loopback: see module docstring
        srv.listen(2)
        srv.settimeout(0.5)
        self._log(kind="upstream_listening", host=self.host, port=self.port)
        while not self._stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError as e:
                self._log(kind="upstream_accept_failed", detail=str(e))
                continue
            self._serve(conn)
        srv.close()

    def _serve(self, conn: socket.socket) -> None:
        """Read the router's stream until it ends. mavlink-router reconnects on its own."""
        conn.settimeout(0.5)
        with self._send_lock:
            self._sock = conn
        self.connected.set()
        self._log(kind="upstream_connected")
        parser = mav.MAVLink(None)
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                for msg in (parser.parse_buffer(data) or []):
                    self._dispatch(msg)
        except (OSError, ConnectionError) as e:
            self._log(kind="upstream_error", detail=f"{type(e).__name__}: {e}")
        finally:
            self.connected.clear()
            with self._send_lock:
                self._sock = None
            # A dropped link must not leave a caller blocked on a slot that can no longer be
            # filled: release it now so it fails closed with a reason instead of on a timeout.
            with self._waiter_lock:
                w, self._waiter = self._waiter, None
            if w is not None:
                w.deliver(None)
            conn.close()
            self._log(kind="upstream_disconnected")

    # -- inbound ---------------------------------------------------------------
    def _dispatch(self, msg) -> None:
        t = msg.get_type()
        if t == "PARAM_VALUE":
            name = _pid(msg)
            # Learn the FC's truth and the wire shape it answers in. A synthesized reply reuses
            # these; guessing param_count/index would be its own tell (V-13(B)).
            self.fc_value[name] = msg.param_value
            self.wire_shape[name] = (msg.param_type, msg.param_count, msg.param_index,
                                     msg.get_srcSystem(), msg.get_srcComponent())
            if self._consume(name, msg):
                return                      # ours: exactly one frame in, one frame out
        elif t == "HEARTBEAT" and self.vehicle is None:
            if msg.autopilot != MAV_AUTOPILOT_INVALID and msg.get_srcSystem() != GCS_SYSID:
                self.vehicle = (msg.get_srcSystem(), msg.get_srcComponent())
                self._log(kind="vehicle_identified", system=self.vehicle[0],
                          component=self.vehicle[1])
        self._fanout(msg)

    def _consume(self, name: str, msg) -> bool:
        with self._waiter_lock:
            w = self._waiter
            if w is None or w.param != name:
                return False
            if time.monotonic() > w.deadline:
                # Expired between the caller giving up and this frame arriving. Do NOT eat it:
                # the frame belongs to whoever asked next, and eating it is how the 0.975
                # missing rate happened.
                self._waiter = None
                return False
            self._waiter = None
        if w.sub is None:
            w.deliver(msg)                      # priming: nobody is serving a session yet
            return True
        # Onto the owning session's queue, BEHIND whatever the vehicle already sent. Only that
        # session's queue: the frame carries the real value, and fanning it out would hand a
        # second attacker connection the value the first one is being lied to about.
        try:
            w.sub.q.put_nowait((_PROTECTED_ACK, w, msg))
        except queue.Full:
            w.fail("session_backlog_overflow")
        return True

    def _fanout(self, msg) -> None:
        with self._subs_lock:
            targets = list(self._subs.items())
        for sid, sub in targets:
            try:
                sub.q.put_nowait(msg)
            except queue.Full:
                # Closing beats dropping: a dropped frame would be indistinguishable from the
                # vehicle failing to answer, and would land on A07 as this node's own defect.
                self._log(kind="session_backlog_overflow", session=sid)
                sub.alive.clear()
                with self._subs_lock:
                    self._subs.pop(sid, None)

    # -- outbound --------------------------------------------------------------
    def send(self, raw: bytes) -> None:
        """One frame to the router. Raises UpstreamDown rather than dropping it silently."""
        with self._send_lock:
            if self._sock is None:
                raise UpstreamDown("no router connected")
            self._sock.sendall(raw)

    # -- subscriptions ---------------------------------------------------------
    def subscribe(self) -> tuple[int, _Subscriber]:
        sub = _Subscriber(SESSION_BACKLOG)
        with self._subs_lock:
            self._next_sub += 1
            sid = self._next_sub
            self._subs[sid] = sub
        return sid, sub

    def unsubscribe(self, sid: int) -> None:
        with self._subs_lock:
            self._subs.pop(sid, None)

    # -- correlation -----------------------------------------------------------
    def arm(self, param: str, timeout_s: float, sub=None) -> _Waiter | None:
        """Claim the node's single correlation slot, or return None.

        Returning None instead of queueing is deliberate: the caller's answer to "someone else
        is mid-write" is to fail closed with `concurrent_conflict`, not to wait long enough that
        the attacker measures the contention.
        """
        with self._waiter_lock:
            if self._waiter is not None:
                return None
            self._waiter = _Waiter(param, time.monotonic() + timeout_s, sub)
            return self._waiter

    def disarm(self, w) -> None:
        with self._waiter_lock:
            if self._waiter is w:
                self._waiter = None

    # -- priming ---------------------------------------------------------------
    def prime(self, params, timeout_s: float = 10.0) -> dict:
        """Read each parameter once, before any attacker is connected.

        A protected write answers from `fc_value`, and reading the FC on the request path would
        put a 94-99 ms parameter-subsystem round trip in front of a 5.7 ms write — the same
        mistake V-13(B) made in the other direction. Priming moves that read to startup, where
        no one is timing it and no attacker frame can be confused with the reply.
        """
        out = {"primed": [], "missing": []}
        if not self.connected.wait(timeout=timeout_s):
            out["missing"] = list(params)
            out["reason"] = "upstream_not_connected"
            return out
        deadline = time.monotonic() + timeout_s
        while self.vehicle is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if self.vehicle is None:
            out["missing"] = list(params)
            out["reason"] = "no_vehicle_heartbeat"
            return out
        sysid, comp = self.vehicle
        for name in params:
            w = self.arm(name, timeout_s=max(0.5, deadline - time.monotonic()))
            if w is None:
                out["missing"].append(name)
                continue
            try:
                self.send(self.enc.param_request_read_encode(
                    sysid, comp, name.encode()[:16], -1).pack(self.enc))
                msg = w.wait()
            except (UpstreamDown, OSError):
                msg = None
            finally:
                self.disarm(w)
            (out["primed"] if msg is not None else out["missing"]).append(name)
        return out


def _pid(msg) -> str:
    v = getattr(msg, "param_id", "") or ""
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii", "ignore")
    return v.strip("\x00")
