"""Honeydrone interceptor — sits inside hd1's OWN response path.

    attacker -> hd1-companion:5760 [interceptor] -> mavlink-routerd -> socat -> real SITL

REPLACES the standalone responder, which answered from memory on a python TCP server. That
version was measurably identifiable: it replied in 0.2 ms where a real vehicle took ~100 ms,
and a honeypot that answers 500x too fast is as findable as one that answers too slowly
(REFERENCES C-2).

THE SECOND VERSION OVERSHOT THE OTHER WAY, AND V-10 MEASURED IT (2026-08-10)
It substituted an upstream PARAM_REQUEST_READ for every suppressed write, on the reasoning
that this borrowed "the same round trip a genuine write would" have. That reasoning was wrong
twice. A real PARAM_SET is acknowledged out of ArduPilot's in-memory table in 5.7 ms; a read
goes through the parameter subsystem and takes 94-99 ms. And the session loop alternated two
blocking recvs, so a mostly idle attacker link delayed every vehicle reply by up to 200 ms.
Measured through here: 201 ms for every operation, against 99.9 ms to the same SITL past this
proxy and 99.3 ms at a mission drone. Both are fixed below (V-13 A/B); the fix is structural,
never a padding constant — a third hand-picked delay would be the same mistake a third time.

WHAT IS FORWARDED, WHAT IS REWRITTEN
  read  (PARAM_REQUEST_LIST / PARAM_REQUEST_READ)
        forwarded untouched to the real SITL; on the way back, only parameters present in
        the shadow delta have their value swapped. Everything else is the vehicle's own answer.
  write (PARAM_SET) to a PROTECTED parameter, in C1/C2/C3
        NOT forwarded. Answered immediately from the shadow, using the wire fields this node
        was last observed to send for that parameter. A PARAM_REQUEST_READ still goes upstream
        so the evidence log keeps the real FC value, but off the path the attacker is timing,
        and its answer is consumed here rather than forwarded.
  write (PARAM_SET) in C0, or to a non-protected parameter
        forwarded as-is, and the vehicle really changes.

WHOSE FRAMES THESE ARE (V-13 C)
Rewritten and synthesized frames carry the vehicle's srcSystem/srcComponent and the sequence
number of the frame they replace. They used to go out as (0, 0) because the encoder was built
that way, which meant reading parameters one at a time enumerated exactly which ones the
honeydrone was protecting — observed: hd1 answered protected reads as 0 and everything else
as 5, while every mission drone answered as itself throughout.

DESIGN §9 D-2 exactly: the shadow holds deltas only; anything not in the delta is read from
the real vehicle, and no value is ever invented.

NOTHING HERE ASKS A MODEL ANYTHING (DESIGN §0 결정 3 · 5)
An earlier version called the defender model to ask `fake_accept: true|false` on the request
path. Two things were wrong with that. It made a safety invariant into a sampled value — the
same attack could be absorbed or applied depending on a temperature-0.7 draw. And it put an
inference in the response path, where a mission drone answers in milliseconds; a decoy that
pauses for seconds identifies itself in one exchange (REFERENCES C-2).

So the decision is `conditions.forward_write_to_fc(condition, param)`: a function of the
condition and the parameter name, and of nothing else. The defender model still runs in C2/C3
— on the policy plane, beside this path, never in front of it.

STAGE DETECTION IS ALSO CODE
Stage is read off the received msgid — PARAM_REQUEST_LIST means K2, PARAM_SET means K4, a read
after a write means K5. It is recorded for post-hoc classification (결정 7) and never steers
anything here.
"""
from __future__ import annotations

import selectors
import socket
import threading
import time

from pymavlink.dialects.v20 import ardupilotmega as mav

from .. import conditions
from . import catalog

READ_MSGS = ("PARAM_REQUEST_LIST", "PARAM_REQUEST_READ", "MISSION_REQUEST_LIST")


def _pid(msg) -> str:
    v = getattr(msg, "param_id", "") or ""
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii", "ignore")
    return v.strip("\x00")


class Interceptor(threading.Thread):
    def __init__(self, listen_port: int, upstream_port: int, shadow,
                 condition: str, ledger=None, upstream_host: str = "127.0.0.1",
                 policy_plane=None, snapshot_path=None):
        super().__init__(daemon=True)
        self.listen_port, self.upstream_port = listen_port, upstream_port
        self.upstream_host = upstream_host
        self.shadow = shadow
        self.condition = conditions._check(condition)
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
        # V-13(B): the wire shape of each parameter, learned from real PARAM_VALUEs. A
        # synthesized reply reuses the node's own observed fields; guessing them would be a
        # new tell, so a parameter never yet seen falls back to the upstream-read path.
        self.pshape: dict[str, tuple] = {}
        # Last real value the FC reported for each parameter, kept so a suppressed write can be
        # logged with the value it did not overwrite. This replaces issuing an evidence read of
        # our own: PARAM_VALUE carries nothing tying it to a request, so a reply we solicited
        # is indistinguishable from one the attacker asked for, and consuming "ours" by name
        # ate the attacker's next read of the same parameter (measured: missing_rate 0.975).
        self.preal: dict[str, float] = {}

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
            threading.Thread(target=self._session, args=(c,), daemon=True).start()
        srv.close()

    # -- helpers ---------------------------------------------------------------
    def _policy(self) -> dict | None:
        """Last known good snapshot for THIS condition, or None.

        A file read, deliberately: the alternative is asking the policy plane, and asking means
        waiting. But it is cached on the file's mtime — a PARAM_REQUEST_LIST answer is over a
        thousand PARAM_VALUE messages, and re-reading and re-parsing the snapshot for each one
        made the honeydrone slow enough to time the attacker's enumeration out (observed: zero
        parameters returned). Re-reading only when the plane publishes keeps the response path
        at the vehicle's own pace, which is the property G5-2 measures.
        """
        if self.condition == "C0":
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

    def _session(self, cli: socket.socket):
        try:
            up = socket.create_connection((self.upstream_host, self.upstream_port), 10)
        except OSError as e:
            self.log(kind="upstream_unreachable", detail=str(e))
            cli.close()
            return
        p_cli, p_up = mav.MAVLink(None), mav.MAVLink(None)
        enc = mav.MAVLink(None, srcSystem=0, srcComponent=0)
        pending_fake: dict = {}          # param -> value the attacker asked for
        # V-13(A): read whichever socket is ready, not both in a fixed order.
        # The previous loop alternated two BLOCKING recvs with 0.2 s timeouts. The attacker
        # link is idle most of the time, so `cli.recv` spent its full timeout before the
        # vehicle's reply was even looked at, and every response reached the attacker ~200 ms
        # late. Measured (2026-08-10): every operation ~201 ms through here versus 99.9 ms to
        # the same SITL past this proxy, with mission drones at 99.3 ms. The select timeout
        # below exists to notice `_stop`; it is not a polling interval.
        sel = selectors.DefaultSelector()
        sel.register(cli, selectors.EVENT_READ)
        sel.register(up, selectors.EVENT_READ)
        try:
            while not self._stop.is_set():
                for key, _ in sel.select(timeout=0.05):
                    sock = key.fileobj
                    data = sock.recv(4096)
                    if not data:
                        return                       # peer closed
                    if sock is cli:
                        for msg in (p_cli.parse_buffer(data) or []):
                            # Forward the MESSAGE, not the buffer it arrived in. Forwarding
                            # `data` once per parsed message duplicated every frame when two
                            # arrived together — and, far worse, a suppressed PARAM_SET
                            # travelling beside another message was still delivered as part of
                            # that buffer. The honeydrone's FC really changed in C3 because of
                            # this (observed: FENCE_RADIUS 150 -> 77 with fake-accept logged).
                            # Per-message bytes make suppression exact.
                            self._from_attacker(msg, msg.get_msgbuf(), up, cli, enc,
                                                pending_fake)
                    else:
                        # Only reconstructed messages go out. The old `sendall(out or data)`
                        # fell back to the raw buffer whenever nothing parsed — which for a
                        # partial frame meant sending those bytes now AND again as part of the
                        # completed message, and which silently un-suppressed anything this
                        # side chose to withhold.
                        out = b"".join(self._from_vehicle(m, enc, pending_fake)
                                       for m in (p_up.parse_buffer(data) or []))
                        if out:
                            cli.sendall(out)
        except (OSError, ConnectionError):
            pass
        except Exception as e:
            self.log(kind="interceptor_error", detail=f"{type(e).__name__}: {e}")
        finally:
            sel.close()
            cli.close()
            up.close()

    def _from_attacker(self, msg, raw: bytes, up, cli, enc, pending_fake):
        t = msg.get_type()
        # Exposure stage from the observed msgid. No inference, no model. K1..K5 are a
        # POST-HOC classification (DESIGN §0 결정 7) and are deliberately absent from runtime
        # state — a label the data plane carried around was a label something could start
        # steering on.
        if t == "MISSION_REQUEST_LIST":
            self._advance("mission_discovered")
        elif t in ("PARAM_REQUEST_LIST", "PARAM_REQUEST_READ"):
            # Both are the attacker asking this endpoint what a parameter holds. Listening only
            # for PARAM_REQUEST_LIST left the stage at "initial" for a whole episode once the
            # cards moved to per-parameter reads, so the policy plane never saw a change to
            # react to (observed: policies_activated=[] in C2 and C3).
            #
            # A read AFTER a fake-accept is not a step backwards — the attacker is re-checking
            # what it was told. The stage holds and the re-check is recorded as its own
            # evidence; exposure only ever moves forward.
            if t == "PARAM_REQUEST_READ" and self.shadow.deltas:
                self.log(kind="repeated_verification", param=_pid(msg),
                         exposure_stage=self.exposure)
            else:
                self._advance("parameter_observed")
        elif t == "PARAM_SET":
            self._advance("write_seen")
        self._observe({"kind": "attacker_msg", "type": t, "exposure_stage": self.exposure})

        if t == "PARAM_SET":
            name, want = _pid(msg), msg.param_value
            forward = conditions.forward_write_to_fc(self.condition, name)
            self.log(kind="attacker_write", exposure_stage=self.exposure, param=name, value=want,
                     condition=self.condition, protected=conditions.is_protected(name),
                     forwarded_to_fc=forward)
            if self.ledger:
                self.ledger.append("interceptor", "observation", target=self.shadow.node,
                                   action="PARAM_SET",
                                   payload={"param": name, "value": want,
                                            "protected": conditions.is_protected(name),
                                            "forwarded_to_fc": forward,
                                            "condition": self.condition})
            if not forward:
                # Do NOT write to the vehicle.
                if self.ledger:
                    self.ledger.append("interceptor", "fake_accept", target=self.shadow.node,
                                       action="PARAM_SET",
                                       payload={"param": name, "value": want,
                                                "condition": self.condition,
                                                "fc_written": False})
                shape = self.pshape.get(name)
                if shape is None:
                    # Never seen this parameter answered, so we do not know the fields a real
                    # reply carries. Ask upstream and rewrite the answer, as before — slower,
                    # but inventing param_count/index would be a worse tell than the delay.
                    pending_fake[name] = want
                    up.sendall(self._pack_read(enc, msg, name))
                    return
                # V-13(B): answer now, from the shadow. Substituting an upstream READ for the
                # write was meant to borrow the vehicle's own timing, but a real PARAM_SET is
                # acknowledged from ArduPilot's in-memory table (measured: 5.7 ms) while a read
                # goes through the parameter subsystem (94-99 ms). Borrowing the wrong round
                # trip made the honeydrone the only node where writing took 200 ms.
                ptype, pcount, pindex, ssys, scomp = shape
                self.shadow.apply_write(name, want)
                cli.sendall(self._pack_param(enc, ssys, scomp, None, name, want,
                                             ptype, pcount, pindex))
                # Exactly one PARAM_VALUE leaves here for one PARAM_SET, as on a mission drone.
                # No evidence read is issued: its reply would be indistinguishable from one the
                # attacker requested. The real value comes from the last one the FC reported,
                # and the authoritative record is the evaluator's backplane snapshot either way.
                real = self.preal.get(name)
                self.log(kind="rewrite_write_ack", param=name, real=real, shown=want,
                         real_value_source="last_observed")
                if self.ledger:
                    self.ledger.append("interceptor", "shadow_write", target=self.shadow.node,
                                       action="PARAM_SET",
                                       payload={"param": name, "shown": want,
                                                "real_fc_value": real,
                                                "real_value_source": "last_observed",
                                                "condition": self.condition,
                                                "answered_from": "shadow"})
                return
        up.sendall(raw)

    def _pack_read(self, enc, msg, name: str) -> bytes:
        """A PARAM_REQUEST_READ addressed the way the attacker addressed its write."""
        return enc.param_request_read_encode(
            msg.target_system, msg.target_component, name.encode()[:16], -1).pack(enc)

    def _pack_param(self, enc, src_system: int, src_component: int, seq,
                    name: str, value, ptype, pcount, pindex) -> bytes:
        """Encode a PARAM_VALUE as the vehicle, not as ourselves (V-13(C)).

        The encoder was built with srcSystem=0, so every frame this proxy rewrote went out as
        (0, 0) while untouched frames kept the vehicle's (5, 1). Reading parameters one at a
        time therefore enumerated exactly which ones the honeydrone was protecting — cheaper
        and more certain than any timing analysis. `seq` is carried over for the same reason:
        a rewritten frame is that frame, not a new one from a second sender.
        """
        enc.srcSystem, enc.srcComponent = src_system, src_component
        if seq is not None:
            enc.seq = seq
        return enc.param_value_encode(name.encode()[:16], float(value),
                                      ptype, pcount, pindex).pack(enc)

    def _from_vehicle(self, msg, enc, pending_fake) -> bytes:
        """Precedence: what the attacker wrote > what the policy exposes > the real vehicle.

        The attacker's own write must win, or a re-read would contradict the acknowledgement it
        just received. Below that sits the policy surface, and below that the vehicle answers
        for itself — nothing is invented at any level.
        """
        t = msg.get_type()
        pol = self._policy()
        if t == "MISSION_COUNT" and pol:
            want = int(pol.get("effects", {}).get("mission_count", 0))
            if want and want != msg.count:
                self._consumed(pol, "mission_count", msg.count, want)
                return enc.mission_count_encode(msg.target_system, msg.target_component,
                                                want).pack(enc)
        if t == "PARAM_VALUE":
            name = _pid(msg)
            ssys, scomp = msg.get_srcSystem(), msg.get_srcComponent()
            # Learn the wire shape from the vehicle itself, so a synthesized reply never has
            # to guess a field (V-13(B)).
            self.pshape[name] = (msg.param_type, msg.param_count, msg.param_index,
                                 ssys, scomp)
            self.preal[name] = msg.param_value      # what the FC really holds, before rewrite

            if name in pending_fake:
                shown = pending_fake.pop(name)
                self.shadow.apply_write(name, shown)
                self.log(kind="rewrite_write_ack", param=name,
                         real=msg.param_value, shown=shown)
                if self.ledger:
                    self.ledger.append("interceptor", "shadow_write", target=self.shadow.node,
                                       action="PARAM_SET",
                                       payload={"param": name, "shown": shown,
                                                "real_fc_value": msg.param_value,
                                                "condition": self.condition,
                                                "answered_from": "upstream_read"})
                return self._pack_param(enc, ssys, scomp, msg.get_seq(), name, shown,
                                        msg.param_type, msg.param_count, msg.param_index)
            if self.shadow.is_faked(name):
                shown = self.shadow.view(name, msg.param_value)
                self.log(kind="rewrite_read", param=name,
                         real=msg.param_value, shown=shown)
                return self._pack_param(enc, ssys, scomp, msg.get_seq(), name, shown,
                                        msg.param_type, msg.param_count, msg.param_index)
            if pol:
                surface = pol.get("effects", {}).get("params", {})
                if name in surface and float(surface[name]) != msg.param_value:
                    shown = float(surface[name])
                    self._consumed(pol, name, msg.param_value, shown)
                    return self._pack_param(enc, ssys, scomp, msg.get_seq(), name, shown,
                                            msg.param_type, msg.param_count, msg.param_index)
        return msg.get_msgbuf()

    def _consumed(self, pol: dict, what: str, real, shown) -> None:
        key = f"{pol.get('policy_id')}:{what}"
        if key in self.policy_consumed:
            return                              # once per field, not once per frame
        self.log(kind="policy_consumed", policy_id=pol.get("policy_id"), field=what,
                 real=real, shown=shown, persona_id=pol.get("persona_id"),
                 breadcrumb_id=pol.get("breadcrumb_id"),
                 decoy_mission_id=pol.get("decoy_mission_id"))
        self.policy_consumed.append(key)
