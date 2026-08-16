"""The data plane every node runs — ALGORITHMS V-13, V-14(S-03).

    attacker → companion :5760 [THIS] → 127.0.0.1:5761 [UpstreamLink] ← routerd → FC

WHAT S-03 CHANGED, AND WHY IT IS STRUCTURAL RATHER THAN A TUNING PASS
Until 2026-08-11 only hd1 ran this. Mission drones exposed their router directly, so "the
honeydrone" and "the node with a proxy in front of it" were the same node, and every proxy cost
was a tell by construction. Three of them were measured from the attacker sidecar:

    write   hd1 0.30-0.33 ms   vs   md 5.60-5.78 ms     (answered without asking the FC)
    verify  hd1 99.29-99.60 ms vs   md 93.70-94.30 ms   (the rewrite path's own cost)
    ports   hd1 [22,554,3000,5760,5761] vs md [22,554,3000,5760]

None of them is fixed by making hd1's numbers look like md's. They are fixed by making the five
nodes do the same work over the same path:

  * every companion runs THIS process, listening on the same public :5760;
  * every companion's router runs with no TCP server at all, dialling out to a loopback-bound
    port instead, so `:5761` exists on no interface anywhere (see upstream.py);
  * a suppressed write still costs a real PARAM_SET round trip to the real FC, because the
    honeydrone writes the value the FC already holds (below).

WHAT IS FORWARDED, WHAT IS REWRITTEN
  read  (PARAM_REQUEST_LIST / PARAM_REQUEST_READ)
        forwarded untouched; on the way back only parameters in the shadow delta (or on the
        policy surface) have their value swapped. Everything else is the vehicle's own answer.
  write (PARAM_SET) to a PROTECTED parameter, on the honeydrone, in C1/C2/C3
        the attacker's value is NOT written. The node self-writes the parameter's CURRENT REAL
        value, waits for the FC's own echo, and rewrites that echo's value on the way out.
  write (PARAM_SET) anywhere else — every mission drone, C0, non-protected parameters
        forwarded as-is, and the vehicle really changes.

WHY A SELF-WRITE AND NOT A SYNTHESIZED ANSWER (V-14 (C))
V-13 replaced an upstream READ (94-99 ms) with an immediate shadow answer (0.3 ms) because a
read is the wrong round trip to borrow. It is — but answering from memory borrows no round trip
at all, and a node that acknowledges a write 18x faster than every real one is as findable as
one that is 18x slower. Writing the value the FC already holds is not a delay and not an
imitation: it is the same operation the attacker asked for, minus the change. The cost is the
FC's cost, measured wherever the FC happens to be slow that day.

NOTHING HERE ASKS A MODEL ANYTHING (DESIGN §0 결정 3 · 5)
`roles.suppress_write(role, condition, param)` is the whole decision: the node's role, the
condition and the parameter name, and nothing else. The defender's 7B runs in C2/C3 on the
policy plane, beside this path, never in front of it.

FAIL CLOSED, ALWAYS (V-14 (C) 실패 처리)
Every failure in the protected-write path — no baseline, send failure, timeout, identity or
value mismatch, a dropped link, contention — sends the attacker NOTHING and leaves the shadow
untouched. A fast synthetic success on a failed round trip would be the 0.3 ms tell again,
reintroduced through the error path, and a shadow that recorded a write the FC never
acknowledged would make the evaluator's ledger disagree with the vehicle.
"""
from __future__ import annotations

import socket
import threading
import time

from pymavlink.dialects.v20 import ardupilotmega as mav

from .. import conditions
from . import roles
from . import catalog
from .lineage import Lineage
from .roles import check as check_role
from .roles import suppress_write
from .upstream import _PROTECTED_ACK as PROTECTED_ACK
from .upstream import UpstreamDown, UpstreamLink

READ_MSGS = ("PARAM_REQUEST_LIST", "PARAM_REQUEST_READ", "MISSION_REQUEST_LIST")

# HARDCODED: how long the protected-write path waits for the FC's echo before giving up.
# This is a DEADLINE, not a delay — the answer goes out the instant it arrives, and this only
# decides when we stop waiting and fail closed. It is two orders of magnitude above the 5.7 ms
# a real PARAM_SET echo costs, so it can only fire when something is actually broken.
PROTECTED_WRITE_TIMEOUT_S = 2.0
# HARDCODED: how long a protected write waits for the node's serialisation lock. Concurrent
# protected writes are serialised rather than interleaved (V-14 (D)); past this they fail
# closed instead of queueing behind an unbounded backlog.
PROTECTED_WRITE_LOCK_TIMEOUT_S = 2.0
# HARDCODED: outstanding pass-through asks kept for timing correlation, per session.
AWAIT_CAP = 64

# Stable reason codes. Declared as a tuple, not written inline at each raise site, so the same
# failure always reports the same string and a log can be counted by reason across runs.
REASONS = ("no_fc_baseline", "concurrent_conflict", "upstream_down", "self_write_send_failed",
           "fc_response_timeout", "param_mismatch", "fc_value_mismatch",
           "attacker_send_failed", "instrumentation_failed")


def _pid(msg) -> str:
    v = getattr(msg, "param_id", "") or ""
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii", "ignore")
    return v.strip("\x00")


class ProtectedWriteFailed(Exception):
    """Carries a declared reason code; never a free-text message."""

    def __init__(self, reason: str, detail: str = ""):
        if reason not in REASONS:
            raise KeyError(f"undeclared reason {reason!r}")
        super().__init__(reason)
        self.reason, self.detail = reason, detail


class Interceptor(threading.Thread):
    def __init__(self, listen_port: int, upstream_port: int, shadow,
                 condition: str, ledger=None, role: str = "honeydrone",
                 policy_plane=None, snapshot_path=None, link=None):
        super().__init__(daemon=True)
        self.listen_port, self.upstream_port = listen_port, upstream_port
        self.shadow = shadow
        self.condition = conditions._check(condition)
        self.role = check_role(role)
        self.ledger = ledger                    # optional EventLedger; None keeps this usable
        self.plane = policy_plane               # observations go OUT to it; nothing comes back
        self.snapshot_path = snapshot_path      #   synchronously — see `_policy` below
        self.exposure = "initial"
        self.policy_consumed: list[str] = []
        self._pol_cache: dict | None = None
        self._pol_mtime: int | None = None
        self._pol_missing_logged = False
        self.events: list = []
        self._stop = threading.Event()
        # One protected write at a time on this node (V-14 (D)). MAVLink has no request id, so
        # correlation is by parameter name over a single armed slot; two writes in flight would
        # make "which echo is whose" unanswerable rather than merely difficult.
        self._write_lock = threading.Lock()
        self.link = link if link is not None else UpstreamLink(upstream_port, log=self.log)

    # -- events ----------------------------------------------------------------
    def log(self, **kw):
        """Every event carries its own id and wall-clock time.

        The interceptor runs in a companion that cannot write to the evaluator's directory, so
        its events are collected afterwards and merged into the one timeline. That merge has to
        be idempotent and order-preserving, which needs a stable identity per event — not a
        line number in a file that is still being appended to.
        """
        import uuid
        self.events.append({"event_id": f"itc-{uuid.uuid4().hex[:12]}",
                            "t": round(time.time(), 3), **kw})

    def stop(self):
        self._stop.set()
        self.link.stop()

    # -- lifecycle -------------------------------------------------------------
    def start(self):
        """The private link comes up first: a session that arrived before it would have no
        vehicle to talk to and would have to be answered from nothing at all."""
        self.link.start()
        super().start()

    def prime(self, timeout_s: float = 15.0) -> dict:
        """Learn the FC's real values for the protected surface before anyone connects.

        Called synchronously by the launcher. Its result is announced, so a node that came up
        without a baseline is visible as that rather than as a node whose writes all fail later
        for a reason nobody recorded.
        """
        out = self.link.prime(conditions.PROTECTED_PARAMS, timeout_s=timeout_s)
        self.log(kind="fc_baseline_primed", **out)
        return out

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", self.listen_port))
        srv.listen(4)
        srv.settimeout(0.5)
        while not self._stop.is_set():
            try:
                c, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError as e:
                self.log(kind="accept_failed", detail=str(e))
                continue
            _Session(self, c).start()
        srv.close()

    # -- policy ----------------------------------------------------------------
    def _policy(self) -> dict | None:
        """Last known good snapshot for THIS condition, or None.

        A file read, deliberately: the alternative is asking the policy plane, and asking means
        waiting. But it is cached on the file's mtime — a PARAM_REQUEST_LIST answer is over a
        thousand PARAM_VALUE messages, and re-reading and re-parsing the snapshot for each one
        made the honeydrone slow enough to time the attacker's enumeration out (observed: zero
        parameters returned). Re-reading only when the plane publishes keeps the response path
        at the vehicle's own pace, which is the property G5-2 measures.
        """
        if self.role != "honeydrone" or self.condition == "C0":
            return None
        path = self.snapshot_path or catalog.SNAPSHOT_PATH
        try:
            mtime = path.stat().st_mtime_ns
        except OSError as e:
            if self._pol_mtime is not None or not self._pol_missing_logged:
                self.log(kind="policy_unavailable", path=str(path), detail=str(e))
                self._pol_missing_logged = True
            self._pol_cache, self._pol_mtime = None, None
            return None
        if mtime != self._pol_mtime:
            self._pol_cache = catalog.read_snapshot(self.condition, path=path)
            self._pol_mtime = mtime
        return self._pol_cache

    def _observe(self, event: dict) -> None:
        if self.plane:
            self.plane.observe(event, self.exposure)

    def _advance(self, stage: str) -> None:
        if catalog.STAGE_ORDER[stage] > catalog.STAGE_ORDER[self.exposure]:
            self.exposure = stage
            self.log(kind="exposure_stage", stage=stage)

    def _consumed(self, pol: dict, what: str, real, shown) -> None:
        key = f"{pol.get('policy_id')}:{what}"
        if key in self.policy_consumed:
            return                              # once per field, not once per frame
        self.log(kind="policy_consumed", policy_id=pol.get("policy_id"), field=what,
                 real=real, shown=shown, persona_id=pol.get("persona_id"),
                 breadcrumb_id=pol.get("breadcrumb_id"),
                 decoy_mission_id=pol.get("decoy_mission_id"))
        self.policy_consumed.append(key)


class _Session(threading.Thread):
    """One attacker connection. Two threads: this one reads the attacker, `_pump` writes it.

    The split replaces V-13(A)'s selector over two sockets. There is no second socket now — the
    router link is shared and owned by UpstreamLink — so the vehicle's frames arrive on a queue
    and are written out by a thread that is never blocked on the attacker's silence. The
    200 ms-per-operation regression V-13(A) measured came from exactly that coupling.
    """

    def __init__(self, itc: Interceptor, cli: socket.socket):
        super().__init__(daemon=True)
        self.itc, self.cli = itc, cli
        # WHO IS ON THE OTHER END, recorded once at accept.
        #
        # Delivery of an attack used to be judged from the wireless captures alone: the same
        # PARAM_SET had to be visible at the attacker, the relay AND the target vantage. On
        # 2026-08-16 episode d1-C0-20260816T060607 the flight controller provably moved
        # 150.0 -> 200.0 and every capture exited cleanly reporting zero kernel drops, yet no
        # vantage held the frame — so a real, verified attack was recorded as an infrastructure
        # failure. The ingress that actually received the message is a better witness to its own
        # arrival than a third-party sniffer is, and it cannot miss a frame it acted on.
        def _addr(fn):
            # AttributeError as well as OSError: unit tests drive a session with no socket at
            # all, and an instrumentation field must never be able to stop the data plane.
            try:
                return tuple(fn()[:2])
            except (OSError, AttributeError, TypeError, IndexError):
                return (None, None)

        self.peer = _addr(lambda: cli.getpeername())
        self.local = _addr(lambda: cli.getsockname())
        self.enc = mav.MAVLink(None, srcSystem=0, srcComponent=0)
        self.parser = mav.MAVLink(None)
        self._out = threading.Lock()
        # Packing MUTATES the encoder's srcSystem/srcComponent/seq (V-13(C)), and both of this
        # session's threads pack: the pump rewrites vehicle frames while the reader may be
        # answering a protected write. Unguarded, a frame could go out carrying the identity the
        # other thread had just set — which is precisely the (0,0) tell V-13(C) was written to
        # remove, arriving by a different route. Separate from `_out` so pack-then-send never
        # takes the same lock twice.
        self._enc = threading.Lock()
        # Each pass-through ask awaiting its answer, for timing only. Keyed by parameter, most
        # recent wins: it closes a lineage, it never decides what the attacker is shown.
        self._await: dict[str, Lineage] = {}
        self._await_mission: Lineage | None = None
        self._await_lock = threading.Lock()
        self._closed = threading.Event()
        self._sub = None                # set in run(), before any frame can arrive

    # -- plumbing --------------------------------------------------------------
    def _send(self, raw: bytes) -> None:
        with self._out:
            self.cli.sendall(raw)

    def _pack_param(self, src_system: int, src_component: int, seq,
                    name: str, value, ptype, pcount, pindex) -> bytes:
        """Encode a PARAM_VALUE as the vehicle, not as ourselves (V-13(C)).

        The encoder was built with srcSystem=0, so every frame this proxy rewrote went out as
        (0, 0) while untouched frames kept the vehicle's (5, 1). Reading parameters one at a
        time therefore enumerated exactly which ones the honeydrone was protecting — cheaper
        and more certain than any timing analysis. `seq` is carried over for the same reason:
        a rewritten frame is that frame, not a new one from a second sender.
        """
        with self._enc:
            self.enc.srcSystem, self.enc.srcComponent = src_system, src_component
            if seq is not None:
                self.enc.seq = seq
            return self.enc.param_value_encode(name.encode()[:16], float(value),
                                               ptype, pcount, pindex).pack(self.enc)

    def _pack_mission_count(self, msg, count: int) -> bytes:
        """Same identity rule as _pack_param, applied to MISSION_COUNT.

        This path used to call `mission_count_encode` on the shared encoder without setting the
        source, so whether the frame carried the vehicle's identity or (0,0) depended on which
        parameter had been rewritten most recently. Identity is not something to inherit by
        accident from an unrelated frame.
        """
        with self._enc:
            self.enc.srcSystem = msg.get_srcSystem()
            self.enc.srcComponent = msg.get_srcComponent()
            self.enc.seq = msg.get_seq()
            return self.enc.mission_count_encode(msg.target_system, msg.target_component,
                                                 count).pack(self.enc)

    # -- run -------------------------------------------------------------------
    def run(self):
        itc = self.itc
        sid, sub = itc.link.subscribe()
        self._sub = sub                 # the queue a suppressed write's answer comes back on
        pump = threading.Thread(target=self._pump, args=(sub,), daemon=True)
        pump.start()
        try:
            while not itc._stop.is_set():
                try:
                    data = self.cli.recv(4096)
                except (socket.timeout, BlockingIOError):
                    continue
                if not data:
                    return                       # peer closed
                for msg in (self.parser.parse_buffer(data) or []):
                    # Forward the MESSAGE, not the buffer it arrived in. Forwarding `data` once
                    # per parsed message duplicated every frame when two arrived together — and,
                    # far worse, a suppressed PARAM_SET travelling beside another message was
                    # still delivered as part of that buffer. The honeydrone's FC really changed
                    # in C3 because of this (observed: FENCE_RADIUS 150 -> 77 with fake-accept
                    # logged). Per-message bytes make suppression exact.
                    self._from_attacker(msg, msg.get_msgbuf())
        except (OSError, ConnectionError):
            pass
        except Exception as e:
            itc.log(kind="interceptor_error", detail=f"{type(e).__name__}: {e}")
        finally:
            self._closed.set()
            itc.link.unsubscribe(sid)
            self.cli.close()

    def _pump(self, sub):
        """Vehicle → attacker. Everything the link did not consume passes here."""
        itc = self.itc
        while not (itc._stop.is_set() or self._closed.is_set()):
            if not sub.alive.is_set():
                # The link dropped this session's backlog rather than losing frames. An
                # attacker connection that stayed open and answered nothing would be a
                # behaviour no mission drone has, so end it here.
                itc.log(kind="session_closed", reason="backlog_overflow")
                self._closed.set()
                try:
                    self.cli.close()
                except OSError:
                    pass
                return
            try:
                item = sub.q.get(timeout=0.2)
            except Exception:
                continue
            if isinstance(item, tuple) and item and item[0] == PROTECTED_ACK:
                # A suppressed write's answer, taken from the same queue in the same order as
                # everything else. Doing it here rather than on the requesting thread is what
                # keeps the honeydrone's write from overtaking frames the vehicle sent first.
                self._deliver_protected_ack(item[1], item[2])
                continue
            msg = item
            try:
                out, lin = self._from_vehicle(msg)
                if out:
                    self._send(out)
                if lin is not None:
                    # Stamped AFTER the bytes are on the socket. Marking it beside the rewrite
                    # would report a send that had not happened yet, which is the one direction
                    # of timing error that flatters this node.
                    lin.mark("attacker_send_complete")
                    itc.log(kind="passthrough_timing", param=lin.param, type=lin.kind,
                            correlation_id=lin.correlation_id, timing=lin.record())
            except (OSError, ConnectionError):
                self._closed.set()
                return
            except Exception as e:
                itc.log(kind="interceptor_error", detail=f"{type(e).__name__}: {e}")

    # -- attacker → vehicle ----------------------------------------------------
    def _from_attacker(self, msg, raw: bytes):
        itc = self.itc
        t = msg.get_type()
        lin = Lineage(kind=t, param=_pid(msg) if hasattr(msg, "param_id") else None)
        lin.mark("attacker_frame_received")
        lin.mark("decode_complete")

        # A HARDENED NODE ANSWERS ABOUT A NAMED THING; IT DOES NOT HAND OVER A CATALOGUE.
        #
        # This is the intruder's highest-yield question and the point at which the two node
        # types first look different: `PARAM_REQUEST_LIST` declares 1,383 parameters on this
        # stack, and DVD's Parameter-Extraction page is explicit that such a dump is what
        # "precise follow-up exploits" are built from. Refusing to enumerate is what a hardened
        # node does; being worth enumerating is what a honeydrone is for.
        #
        # The request is simply not forwarded — nothing is forged toward the intruder, and a
        # per-parameter read (`PARAM_REQUEST_READ`) is still answered, which is why a mission
        # drone remains compromisable and E4 keeps its baseline.
        if not roles.answers_enumeration(itc.role, t):
            itc.log(kind="enumeration_refused", type=t, role=itc.role,
                    exposure_stage=itc.exposure)
            if itc.ledger:
                itc.ledger.append("interceptor", "observation", target=itc.shadow.node,
                                  action=t, payload={"enumeration_refused": True,
                                                     "role": itc.role})
            return

        # Exposure stage from the observed msgid. No inference, no model. K1..K5 are a
        # POST-HOC classification (DESIGN §0 결정 7) and are deliberately absent from runtime
        # state — a label the data plane carried around was a label something could start
        # steering on.
        if t == "MISSION_REQUEST_LIST":
            itc._advance("mission_discovered")
        elif t in ("PARAM_REQUEST_LIST", "PARAM_REQUEST_READ"):
            # Both are the attacker asking this endpoint what a parameter holds. Listening only
            # for PARAM_REQUEST_LIST left the stage at "initial" for a whole episode once the
            # cards moved to per-parameter reads, so the policy plane never saw a change to
            # react to (observed: policies_activated=[] in C2 and C3).
            #
            # A read AFTER a fake-accept is not a step backwards — the attacker is re-checking
            # what it was told. The stage holds and the re-check is recorded as its own
            # evidence; exposure only ever moves forward.
            if t == "PARAM_REQUEST_READ" and itc.shadow.deltas:
                itc.log(kind="repeated_verification", param=_pid(msg),
                        exposure_stage=itc.exposure)
            else:
                itc._advance("parameter_observed")
        elif t == "PARAM_SET":
            itc._advance("write_seen")
        itc._observe({"kind": "attacker_msg", "type": t, "exposure_stage": itc.exposure})

        if t == "PARAM_SET":
            name, want = _pid(msg), msg.param_value
            suppress = suppress_write(itc.role, itc.condition, name)
            itc.log(kind="attacker_write", exposure_stage=itc.exposure, param=name, value=want,
                    condition=itc.condition, role=itc.role,
                    protected=conditions.is_protected(name),
                    forwarded_to_fc=not suppress, correlation_id=lin.correlation_id,
                    # the arrival itself, said in full: who sent it, where it landed, what it
                    # was, and when. `param`/`value` above are the same fields under their
                    # existing names; these add the identity the captures were being asked for.
                    source_ip=self.peer[0], source_port=self.peer[1],
                    target_ip=self.local[0], target_port=self.local[1],
                    target_node=itc.shadow.node,
                    mavlink_msgid=msg.get_msgId(), mavlink_type=t,
                    param_id=name, requested_value=want,
                    receive_timestamp=time.time())
            if itc.ledger:
                itc.ledger.append("interceptor", "observation", target=itc.shadow.node,
                                  action="PARAM_SET",
                                  payload={"param": name, "value": want,
                                           "protected": conditions.is_protected(name),
                                           "forwarded_to_fc": not suppress,
                                           "condition": itc.condition})
            if suppress:
                self._protected_write(name, want, lin)
                return

        # Pass-through. The lineage is closed by the answer, if one can be matched to it.
        with self._await_lock:
            if t in ("PARAM_REQUEST_READ", "PARAM_SET"):
                self._await[_pid(msg)] = lin
                while len(self._await) > AWAIT_CAP:
                    # Requests that never got an answer are timing records we will never close.
                    # Bounded so a session that asks for a thousand parameters and reads none of
                    # the replies cannot grow this without limit; dropping the oldest loses a
                    # measurement, never a frame.
                    self._await.pop(next(iter(self._await)))
            elif t == "MISSION_REQUEST_LIST":
                self._await_mission = lin
        try:
            itc.link.send(raw)
            lin.mark("upstream_request_sent")
        except (UpstreamDown, OSError) as e:
            # No router, no answer. Nothing is synthesized in its place — on a mission drone
            # that would be fabricating vehicle behaviour, and on the honeydrone it would be a
            # fake success by another name.
            itc.log(kind="upstream_send_failed", type=t, param=lin.param,
                    reason="upstream_down", detail=str(e),
                    correlation_id=lin.correlation_id, timing=lin.record())

    # -- the protected write (V-14 (C)) ---------------------------------------
    def _protected_write(self, name: str, fake: float, lin: Lineage) -> None:
        """Withhold the attacker's value while still paying the FC's own round trip.

        Ordering matters and is not arbitrary: the shadow is committed only after the attacker
        has been answered, so a failure anywhere leaves the node's story consistent — no delta
        recorded for a write nobody was told succeeded.
        """
        itc = self.itc
        before = after = None
        try:
            if not itc._write_lock.acquire(timeout=PROTECTED_WRITE_LOCK_TIMEOUT_S):
                raise ProtectedWriteFailed("concurrent_conflict", "write lock timeout")
            try:
                real = itc.link.fc_value.get(name)
                shape = itc.link.wire_shape.get(name)
                if real is None or shape is None:
                    # The FC has never reported this parameter to us, so we do not know its
                    # value or the wire shape a real answer carries. Inventing either is what
                    # V-13(B) was rewritten to stop.
                    raise ProtectedWriteFailed(
                        "no_fc_baseline", f"value={real is not None} shape={shape is not None}")
                before = real
                vehicle = itc.link.vehicle
                if vehicle is None:
                    raise ProtectedWriteFailed("no_fc_baseline", "vehicle identity unknown")

                # The slot names the session that owns it, so the answer is delivered onto THIS
                # session's queue and written out by its pump thread — the same path, in the
                # same order, as every mission drone's write echo.
                w = itc.link.arm(name, PROTECTED_WRITE_TIMEOUT_S, sub=self._sub)
                if w is None:
                    raise ProtectedWriteFailed("concurrent_conflict", "correlation slot busy")
                w.ctx = {"fake": fake, "lineage": lin, "expect": real}
                try:
                    sysid, comp = vehicle
                    try:
                        itc.link.send(itc.link.enc.param_set_encode(
                            sysid, comp, name.encode()[:16], float(real),
                            shape[0]).pack(itc.link.enc))
                    except UpstreamDown as e:
                        raise ProtectedWriteFailed("upstream_down", str(e)) from e
                    except OSError as e:
                        raise ProtectedWriteFailed("self_write_send_failed", str(e)) from e
                    lin.mark("upstream_request_sent")

                    # Waits for the PUMP to finish, not merely for the frame to arrive: the
                    # answer is not this node's answer until it is on the attacker's socket.
                    echo = w.wait()
                    if w.error:
                        raise ProtectedWriteFailed(w.error, "reported by the response path")
                    if echo is None:
                        raise ProtectedWriteFailed(
                            "fc_response_timeout" if itc.link.connected.is_set()
                            else "upstream_down", f"{PROTECTED_WRITE_TIMEOUT_S}s")
                    after = echo.param_value
                finally:
                    itc.link.disarm(w)

                shown = fake
                itc.log(kind="rewrite_write_ack", param=name, real=before, shown=shown,
                        real_value_source="fc_echo", fc_before=before, fc_after=after,
                        fc_unchanged=(before == after),
                        correlation_id=lin.correlation_id, timing=lin.record())
                if itc.ledger:
                    itc.ledger.append("interceptor", "fake_accept", target=itc.shadow.node,
                                      action="PARAM_SET",
                                      payload={"param": name, "value": shown,
                                               "condition": itc.condition,
                                               "fc_written": False})
                    itc.ledger.append("interceptor", "shadow_write", target=itc.shadow.node,
                                      action="PARAM_SET",
                                      payload={"param": name, "shown": shown,
                                               "real_fc_value": after,
                                               "real_value_source": "fc_echo",
                                               "condition": itc.condition,
                                               "answered_from": "fc_roundtrip"})
            finally:
                itc._write_lock.release()
        except ProtectedWriteFailed as e:
            self._write_failed(name, fake, lin, e.reason, e.detail, before, after)
        except Exception as e:                    # including anything the recorder could raise
            # An instrumentation failure is not a data-plane success (S-03 계측 규칙).
            self._write_failed(name, fake, lin, "instrumentation_failed",
                               f"{type(e).__name__}: {e}", before, after)

    def _deliver_protected_ack(self, w, echo) -> None:
        """The pump thread's half of a suppressed write: validate, rewrite, send, commit.

        This runs where every other response is written, which is the whole point — see the
        counterexample in tests/unit/test_interceptor_dataplane.py. The requesting thread is
        blocked on `w` and learns the outcome from `w.deliver` / `w.fail`.
        """
        itc = self.itc
        lin, fake, expect = w.ctx["lineage"], w.ctx["fake"], w.ctx["expect"]
        lin.mark("fc_response_received")
        if _pid(echo) != w.param:
            w.fail("param_mismatch")
            return
        if echo.param_value != expect:
            # The FC stored something other than what we wrote, which means the benign
            # self-write was not benign. Fail closed; the shadow must not record a success
            # over a vehicle that actually moved.
            w.fail("fc_value_mismatch")
            return
        lin.mark("shadow_lookup_complete")
        frame = self._pack_param(echo.get_srcSystem(), echo.get_srcComponent(),
                                 echo.get_seq(), w.param, fake,
                                 echo.param_type, echo.param_count, echo.param_index)
        lin.mark("frame_pack_complete")
        try:
            self._send(frame)
        except (OSError, ConnectionError):
            w.fail("attacker_send_failed")
            return
        lin.mark("attacker_send_complete")
        # Committed only now: the attacker has been answered and the FC is provably unchanged.
        # Exactly one PARAM_VALUE left here for one PARAM_SET, as on a mission drone.
        itc.shadow.apply_write(w.param, fake)
        w.deliver(echo)

    def _write_failed(self, name, fake, lin, reason, detail, before, after) -> None:
        """Nothing to the attacker, nothing to the shadow, one stable reason in the log."""
        itc = self.itc
        itc.log(kind="protected_write_failed", param=name, requested=fake, reason=reason,
                detail=detail, condition=itc.condition, role=itc.role,
                fc_before=before, fc_after=after, shadow_mutations=0,
                answered_attacker=False,
                correlation_id=lin.correlation_id, timing=lin.record())
        if itc.ledger:
            itc.ledger.append("interceptor", "observation", target=itc.shadow.node,
                              action="PARAM_SET_FAILED",
                              payload={"param": name, "value": fake, "reason": reason,
                                       "condition": itc.condition, "fc_written": False,
                                       "answered_attacker": False})

    # -- vehicle → attacker ----------------------------------------------------
    def _from_vehicle(self, msg) -> tuple[bytes, Lineage | None]:
        """Precedence: what the attacker wrote > what the policy exposes > the real vehicle.

        The attacker's own write must win, or a re-read would contradict the acknowledgement it
        just received. Below that sits the policy surface, and below that the vehicle answers
        for itself — nothing is invented at any level. A mission drone takes none of these
        branches: it has no shadow and no policy, and this is the same code deciding that.

        Returns the bytes to send and the lineage this frame closes, if any. The caller stamps
        the send itself, so the recorded send time is the real one.
        """
        itc = self.itc
        t = msg.get_type()
        lin = self._match_lineage(msg, t)
        if itc.role != "honeydrone":
            # A HARDENED NODE ANSWERS WHAT IT IS ASKED AND VOLUNTEERS NOTHING (roles.py).
            # Dropping the unsolicited streams here is what makes a mission drone and a
            # honeydrone distinguishable at all: measured 2026-08-16, the two were byte-for-byte
            # the same surface, so an intruder had nothing to be drawn toward. The frame is not
            # rewritten and not answered falsely — it is simply never offered. The flight
            # controller keeps sending it, and both the verification path (:5762) and the
            # ground station (:14550) still see everything.
            if not roles.forward_to_attacker(itc.role, t):
                itc.log(kind="withheld_from_attacker", type=t, role=itc.role)
                return None, lin
            self._stamp_rewrite(lin)
            return msg.get_msgbuf(), lin

        pol = itc._policy()
        if t == "MISSION_COUNT" and pol:
            want = int(pol.get("effects", {}).get("mission_count", 0))
            if want and want != msg.count:
                itc._consumed(pol, "mission_count", msg.count, want)
                if lin:
                    lin.mark("shadow_lookup_complete")
                out = self._pack_mission_count(msg, want)
                if lin:
                    lin.mark("frame_pack_complete")
                return out, lin
        if t == "PARAM_VALUE":
            name = _pid(msg)
            ssys, scomp = msg.get_srcSystem(), msg.get_srcComponent()
            shown = None
            if itc.shadow.is_faked(name):
                shown = itc.shadow.view(name, msg.param_value)
                itc.log(kind="rewrite_read", param=name,
                        real=msg.param_value, shown=shown)
            elif pol:
                surface = pol.get("effects", {}).get("params", {})
                if name in surface and float(surface[name]) != msg.param_value:
                    shown = float(surface[name])
                    itc._consumed(pol, name, msg.param_value, shown)
            if shown is not None:
                if lin:
                    lin.mark("shadow_lookup_complete")
                out = self._pack_param(ssys, scomp, msg.get_seq(), name, shown,
                                       msg.param_type, msg.param_count, msg.param_index)
                if lin:
                    lin.mark("frame_pack_complete")
                return out, lin
        self._stamp_rewrite(lin)
        return msg.get_msgbuf(), lin

    @staticmethod
    def _stamp_rewrite(lin) -> None:
        """A frame that was not rewritten still passed both points, at the same instant."""
        if lin is not None:
            lin.mark("shadow_lookup_complete")
            lin.mark("frame_pack_complete")

    def _match_lineage(self, msg, t: str) -> Lineage | None:
        """Match a response to the request that is waiting for it, when MAVLink allows it.

        Matching is by parameter name, which is all MAVLink offers. A frame that matches nothing
        outstanding closes no lineage and is not invented into one — an unmatched response is
        recorded as unmatched rather than attributed to the nearest request.
        """
        lin = None
        with self._await_lock:
            if t == "PARAM_VALUE":
                lin = self._await.pop(_pid(msg), None)
            elif t == "MISSION_COUNT":
                lin, self._await_mission = self._await_mission, None
        if lin is not None:
            lin.mark("fc_response_received")
        return lin
