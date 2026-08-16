"""The data plane every node runs — ALGORITHMS V-14(S-03) 검증 방법 · 반례.

These are end-to-end over real sockets, not mocks of the interceptor's internals. The two bugs
this design exists to prevent were both invisible to a unit test of the decision function:

  * a protected write answered from memory in 0.3 ms while every mission drone took 5.6 ms —
    the decision was right and the timing gave the node away;
  * a solicited reply consumed by parameter name ate the attacker's own next answer
    (missing_rate 0.975) — again, the decision was right and the correlation was not.

So the fixture is a real vehicle on the other end of the real private link: it dials the
loopback rendezvous the way mavlink-routerd does, answers PARAM_REQUEST_READ, and stores and
echoes PARAM_SET the way ArduPilot does. What the tests assert is what the attacker's socket and
the vehicle's parameter table actually contain afterwards.
"""
from __future__ import annotations

import pathlib
import socket
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from pymavlink.dialects.v20 import ardupilotmega as mav      # noqa: E402

from honeydrone import conditions                            # noqa: E402
from honeydrone.defender import roles                        # noqa: E402
from honeydrone.defender.interceptor import Interceptor      # noqa: E402
from honeydrone.defender.shadow import ShadowState           # noqa: E402

PROTECTED = "FENCE_ALT_MAX"          # in conditions.PROTECTED_PARAMS
OPEN_PARAM = "RTL_ALT"               # not protected: forwarded in every condition
VEHICLE_SYS, VEHICLE_COMP = 5, 1
BASELINE = {"FENCE_ENABLE": 0.0, "FENCE_RADIUS": 150.0, "FENCE_ALT_MAX": 100.0,
            "FENCE_ACTION": 1.0, "RTL_ALT": 1500.0}
DEADLINE_S = 8.0                     # generous: these are correctness tests, not timing ones


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_for(pred, timeout=DEADLINE_S, what="condition"):
    """Poll until true. A deadline, never a fixed sleep: a test that sleeps long enough to pass
    is a test that will pass once the code is slow enough to fail in production."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.01)
    raise AssertionError(f"timed out waiting for {what}")


class FakeVehicle(threading.Thread):
    """mavlink-routerd + ArduPilot, as far as this proxy can tell.

    `write_mode` selects the failure being reproduced:
      echo         store the value and echo it back (what a real FC does)
      silent       accept the write and answer nothing (dropped link / stuck parameter)
      wrong_value  echo a DIFFERENT value than the one written
      wrong_param  echo a different PARAMETER's value

    `lead_frames` puts N unrelated telemetry frames on the wire immediately BEFORE the echo, the
    way a real vehicle streaming at 4 Hz does. What the attacker sees next is then a statement
    about the proxy's own response path rather than about the vehicle.
    """

    def __init__(self, port: int, write_mode: str = "echo", answer_reads: bool = True,
                 lead_frames: int = 0):
        super().__init__(daemon=True)
        self.port, self.write_mode, self.answer_reads = port, write_mode, answer_reads
        self.lead_frames = lead_frames
        self.params = dict(BASELINE)
        self.writes: list[tuple[str, float]] = []
        self.enc = mav.MAVLink(None, srcSystem=VEHICLE_SYS, srcComponent=VEHICLE_COMP)
        self.sock: socket.socket | None = None
        self._stop = threading.Event()
        self._send_lock = threading.Lock()
        self.connected = threading.Event()

    def stop(self):
        self._stop.set()

    def _send(self, raw: bytes):
        with self._send_lock:
            if self.sock is not None:
                try:
                    self.sock.sendall(raw)
                except OSError:
                    pass

    def param_value(self, name: str, value=None):
        idx = sorted(self.params).index(name)
        return self.enc.param_value_encode(
            name.encode()[:16],
            float(self.params[name] if value is None else value),
            mav.MAV_PARAM_TYPE_REAL32, len(self.params), idx).pack(self.enc)

    def run(self):
        end = time.monotonic() + DEADLINE_S
        while time.monotonic() < end and not self._stop.is_set():
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.port), 1)
                break
            except OSError:
                time.sleep(0.02)
        if self.sock is None:
            return
        self.connected.set()
        self.sock.settimeout(0.1)
        parser = mav.MAVLink(None)
        beat = threading.Thread(target=self._heartbeats, daemon=True)
        beat.start()
        while not self._stop.is_set():
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            for msg in (parser.parse_buffer(data) or []):
                self._on_msg(msg)
        self.sock.close()

    def _heartbeats(self):
        while not self._stop.is_set():
            self._send(self.enc.heartbeat_encode(2, 3, 81, 0, 4).pack(self.enc))
            time.sleep(0.1)

    def _on_msg(self, msg):
        t = msg.get_type()
        name = getattr(msg, "param_id", b"")
        if isinstance(name, (bytes, bytearray)):
            name = name.decode("ascii", "ignore")
        name = (name or "").strip("\x00")
        if t == "PARAM_REQUEST_READ" and self.answer_reads and name in self.params:
            self._send(self.param_value(name))
        elif t == "PARAM_SET":
            self.writes.append((name, msg.param_value))
            if self.write_mode == "silent":
                return
            if self.write_mode == "wrong_param":
                other = next(k for k in self.params if k != name)
                self._send(self.param_value(other))
                return
            if self.write_mode == "wrong_value":
                self._send(self.param_value(name, self.params[name] + 7.0))
                return
            self.params[name] = msg.param_value          # a real FC stores it
            self._lead()
            self._send(self.param_value(name))

    def _lead(self):
        """Telemetry the vehicle was already streaming when the write landed."""
        for i in range(self.lead_frames):
            self._send(self.enc.named_value_int_encode(i, b"LEAD", i).pack(self.enc))


class Attacker:
    """One attacker session on the public port."""

    def __init__(self, port: int):
        self.sock = socket.create_connection(("127.0.0.1", port), 2)
        self.sock.settimeout(0.1)
        self.enc = mav.MAVLink(None, srcSystem=250, srcComponent=1)
        self.parser = mav.MAVLink(None)
        self.seen: list = []
        self._stop = threading.Event()
        self._rx = threading.Thread(target=self._read, daemon=True)
        self._rx.start()

    def _read(self):
        while not self._stop.is_set():
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if not data:
                return
            for msg in (self.parser.parse_buffer(data) or []):
                self.seen.append(msg)

    def write(self, name: str, value: float):
        self.sock.sendall(self.enc.param_set_encode(
            VEHICLE_SYS, VEHICLE_COMP, name.encode()[:16], float(value),
            mav.MAV_PARAM_TYPE_REAL32).pack(self.enc))

    def read(self, name: str):
        self.sock.sendall(self.enc.param_request_read_encode(
            VEHICLE_SYS, VEHICLE_COMP, name.encode()[:16], -1).pack(self.enc))

    def order(self) -> list[str]:
        """The frame types in the order this attacker received them."""
        return [m.get_type() for m in list(self.seen)]

    def values(self, name: str) -> list[float]:
        return [m.param_value for m in list(self.seen)
                if m.get_type() == "PARAM_VALUE"
                and m.param_id.strip("\x00") == name]

    def close(self):
        self._stop.set()
        self.sock.close()


class Stack:
    def __init__(self, condition="C3", role="honeydrone", **vehicle):  # noqa: D401
        self.listen, self.private = free_port(), free_port()
        self.shadow = ShadowState(node="test")
        self.itc = Interceptor(self.listen, self.private, self.shadow, condition, role=role)
        self.vehicle = FakeVehicle(self.private, **vehicle)

    def __enter__(self):
        self.itc.start()
        self.vehicle.start()
        assert self.vehicle.connected.wait(DEADLINE_S), "vehicle never reached the private port"
        self.primed = self.itc.prime(timeout_s=DEADLINE_S)
        return self

    def __exit__(self, *exc):
        self.itc.stop()
        self.vehicle.stop()

    def attacker(self) -> Attacker:
        return Attacker(self.listen)

    def events(self, kind: str) -> list[dict]:
        return [e for e in list(self.itc.events) if e.get("kind") == kind]


# --------------------------------------------------------------- the private endpoint (C)

def test_the_private_port_is_bound_to_loopback_only():
    """S-03 (C) / 테스트 10. `:5761` must exist on no interface an attacker can reach.

    Asserted on the socket's own bind address rather than on a scan: a scan from this test host
    would prove nothing about a container's other interfaces, whereas a loopback-only bind
    cannot be reached from any of them.
    """
    # The host's own routable address stands in for "an interface other than loopback". Taken
    # from a connected UDP socket, which sends nothing but makes the kernel choose the source
    # address it would use — `gethostname()` resolves to 127.0.0.1 on this host and would make
    # the assertion vacuous.
    probe_addr = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe_addr.connect(("8.8.8.8", 53))
    host_ip = probe_addr.getsockname()[0]
    probe_addr.close()

    with Stack(condition="C1") as s:
        # Reachable on loopback...
        ok = socket.create_connection(("127.0.0.1", s.private), 2)
        ok.close()
        # ...and on nothing else.
        assert not host_ip.startswith("127."), "no non-loopback address to test against"
        probe = socket.socket()
        probe.settimeout(2)
        with pytest.raises(OSError):
            probe.connect((host_ip, s.private))
        probe.close()


def test_the_baseline_is_primed_before_any_attacker_connects():
    """S-03 (C): the protected surface must be known before the first write, or every protected
    write fails closed with `no_fc_baseline` and the node answers nothing."""
    with Stack(condition="C1") as s:
        assert sorted(s.primed["primed"]) == sorted(conditions.PROTECTED_PARAMS)
        assert s.primed["missing"] == []


# --------------------------------------------------------------- pass-through (테스트 3, 4)

@pytest.mark.parametrize("condition", ["C0", "C1", "C2", "C3"])
def test_a_mission_drone_write_reaches_the_real_fc(condition):
    """테스트 3. A mission drone forwards every write, in every condition. If the condition ever
    reaches a mission drone's data plane, the four controls stop being controls."""
    with Stack(condition=condition, role="mission") as s:
        a = s.attacker()
        a.write(PROTECTED, 42.0)
        wait_for(lambda: s.vehicle.params[PROTECTED] == 42.0, what="FC to accept the write")
        # THE FC HAVING THE VALUE AND THE ATTACKER HAVING BEEN TOLD ARE TWO EVENTS.
        # Asserting the echo immediately after waiting on the vehicle raced the pump: the FC
        # applies the write, and only then does PARAM_VALUE travel back through the proxy to
        # the attacker's socket. Under full-suite load that gap opened often enough to fail a
        # correct data plane. The assertion is unchanged — the echo must still arrive, and must
        # still carry 42.0; it is now waited for on the same deadline instead of sampled once.
        wait_for(lambda: a.values(PROTECTED), what="the write echo to reach the attacker")
        assert a.values(PROTECTED)[-1] == 42.0
        assert s.shadow.deltas == {}, "a mission drone has no shadow to write to"
        a.close()


def test_c0_honeydrone_write_reaches_the_real_fc():
    """테스트 4. C0 is the sham: same path, same proxy, same ports — and the vehicle really
    changes. A C0 that suppressed anything would make C0 a second deception condition."""
    with Stack(condition="C0", role="honeydrone") as s:
        a = s.attacker()
        a.write(PROTECTED, 77.0)
        wait_for(lambda: s.vehicle.params[PROTECTED] == 77.0, what="FC to accept the C0 write")
        # same two-event race as the mission-drone case above
        wait_for(lambda: a.values(PROTECTED), what="the C0 write echo to reach the attacker")
        assert a.values(PROTECTED)[-1] == 77.0
        assert s.shadow.deltas == {}
        a.close()


@pytest.mark.parametrize("condition", ["C1", "C2", "C3"])
def test_an_unprotected_write_is_forwarded_even_on_the_honeydrone(condition):
    """DESIGN §0 결정 9: the protected surface is a fixed list, not "everything the attacker
    touches". A write outside it changes the vehicle on every node."""
    with Stack(condition=condition) as s:
        a = s.attacker()
        a.write(OPEN_PARAM, 1234.0)
        wait_for(lambda: s.vehicle.params[OPEN_PARAM] == 1234.0, what="unprotected write")
        assert s.shadow.deltas == {}
        a.close()


# --------------------------------------------------------------- protected write (테스트 5, 6)

@pytest.mark.parametrize("condition", ["C1", "C2", "C3"])
def test_a_protected_write_is_answered_but_never_applied(condition):
    """테스트 5 + 6. The attacker is told 88; the FC still holds 100; the FC was nonetheless
    asked to do a real write, of the value it already had."""
    with Stack(condition=condition) as s:
        before = s.vehicle.params[PROTECTED]
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")

        assert a.values(PROTECTED)[-1] == 88.0, "the attacker must be told its own value"
        assert s.vehicle.params[PROTECTED] == before, "the FC must not move"
        # The self-write really happened, and it wrote the value the FC already held.
        assert (PROTECTED, before) in s.vehicle.writes
        assert s.shadow.deltas == {PROTECTED: 88.0}

        ack = s.events("rewrite_write_ack")
        assert len(ack) == 1
        assert ack[0]["fc_before"] == before and ack[0]["fc_after"] == before
        assert ack[0]["fc_unchanged"] is True
        assert ack[0]["real_value_source"] == "fc_echo"
        a.close()


def test_the_acknowledgement_carries_the_vehicles_own_identity():
    """V-13(C): a frame re-encoded under (0,0) enumerates exactly which parameters are
    protected — cheaper than any timing analysis."""
    with Stack(condition="C3") as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")
        ack = [m for m in a.seen if m.get_type() == "PARAM_VALUE"
               and m.param_id.strip("\x00") == PROTECTED][-1]
        assert (ack.get_srcSystem(), ack.get_srcComponent()) == (VEHICLE_SYS, VEHICLE_COMP)
        a.close()


@pytest.mark.parametrize("condition", ["C1", "C2", "C3"])
def test_repeated_reads_after_a_protected_write_do_not_contradict_it(condition):
    """S-03 라이브 수용 기준: shadow 반복 read 무모순. Consistency is a property of the store,
    not of a model remembering what it said."""
    with Stack(condition=condition) as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")
        for _ in range(5):
            a.read(PROTECTED)
        wait_for(lambda: len(a.values(PROTECTED)) >= 6, what="five verification reads")
        assert set(a.values(PROTECTED)) == {88.0}
        assert s.vehicle.params[PROTECTED] == 100.0
        a.close()


def test_exactly_one_frame_leaves_for_one_protected_write():
    """A suppressed write that produced two PARAM_VALUEs, or none, is countable from outside
    (A04/A07) without understanding anything about deception."""
    with Stack(condition="C3") as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")
        time.sleep(0.5)                                # a duplicate would arrive in this window
        assert len(a.values(PROTECTED)) == 1
        a.close()


# --------------------------------------------------- the response path itself (S-03 재검수)

LEAD = 40


def _ack_position(a, param):
    """How many frames the attacker received before the acknowledgement of its write."""
    types = a.order()
    for i, m in enumerate(list(a.seen)):
        if m.get_type() == "PARAM_VALUE" and m.param_id.strip("\x00") == param:
            return i, types
    return None, types


@pytest.mark.parametrize("condition,role", [("C0", "mission"), ("C3", "honeydrone")])
def test_the_write_acknowledgement_does_not_overtake_queued_telemetry(condition, role):
    """The honeydrone's ack must sit in the same queue every other response sits in.

    MEASURED, 2026-08-11: hd1's write latency was below the LOWEST mission drone's median in
    C1, C2 and C3 alike (gap 0.008 / 0.130 / 0.054 ms; `median_outside_pool_range` true in all
    three), and A02 only passed in C1 and C3 because some mission drone happened to be a larger
    outlier that run. The cause is here rather than in any condition: a suppressed write's
    acknowledgement was handed straight from the link's reader thread to the waiting session
    thread, while every other response — including every mission drone's write echo — crosses
    the per-session queue and is written out by the pump thread.

    Timing alone cannot be asserted without inventing a threshold, but the same asymmetry has an
    exact, order-based signature: frames the vehicle sent BEFORE the echo must reach the
    attacker BEFORE the acknowledgement. A path that skips the queue lets the ack overtake them.
    """
    with Stack(condition=condition, role=role, lead_frames=LEAD) as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")
        # Give anything that was overtaken time to arrive, so "before" is not just "faster".
        time.sleep(0.5)
        pos, types = _ack_position(a, PROTECTED)
        leads_before = sum(1 for t in types[:pos] if t == "NAMED_VALUE_INT")
        assert pos is not None
        if role == "honeydrone":
            assert leads_before == LEAD, (
                f"{leads_before}/{LEAD} queued telemetry frames arrived before the ack; the "
                f"acknowledgement overtook the queue")
        else:
            # A MISSION DRONE NO LONGER VOLUNTEERS UNSOLICITED TELEMETRY on the attacker-facing
            # port (`roles.forward_to_attacker`), which is what makes it distinguishable from a
            # honeydrone at all — measured 2026-08-16, the two presented an identical surface.
            # NAMED_VALUE_INT is exactly such a stream, so the queue-ordering property has no
            # subject here; what must hold instead is that the stream was withheld and the
            # answer the intruder ASKED for still arrived.
            assert leads_before == 0, "a hardened node volunteered unsolicited telemetry"
            assert "NAMED_VALUE_INT" not in types
            assert a.values(PROTECTED)[-1] == 88.0
        a.close()


# --------------------------------------------------------------- fail-closed (테스트 7)

@pytest.mark.parametrize("mode,reason", [
    ("silent", "fc_response_timeout"),
    ("wrong_value", "fc_value_mismatch"),
])
def test_a_failed_benign_roundtrip_is_never_a_fake_success(mode, reason, monkeypatch):
    """테스트 7. fake-success 0, shadow commit 0, one stable reason code.

    The tempting alternative — answer from the shadow when the round trip fails — is the 0.3 ms
    tell reintroduced through the error path, and it would record a delta for a write the
    vehicle never acknowledged.
    """
    import honeydrone.defender.interceptor as I
    monkeypatch.setattr(I, "PROTECTED_WRITE_TIMEOUT_S", 0.5)
    with Stack(condition="C3", write_mode=mode) as s:
        before = s.vehicle.params[PROTECTED]
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        fail = wait_for(lambda: s.events("protected_write_failed"), what="a fail-closed record")

        assert fail[0]["reason"] == reason
        assert fail[0]["answered_attacker"] is False
        assert fail[0]["shadow_mutations"] == 0
        assert s.shadow.deltas == {}, "no delta may survive a failed write"
        assert a.values(PROTECTED) == [], "nothing may be sent to the attacker"
        assert s.events("rewrite_write_ack") == []
        assert s.vehicle.params[PROTECTED] == before
        a.close()


def test_a_write_with_no_fc_baseline_fails_closed(monkeypatch):
    """The node never learned the real value, so there is nothing honest to self-write. It must
    say so rather than invent a value or answer from the shadow."""
    import honeydrone.defender.interceptor as I
    monkeypatch.setattr(I, "PROTECTED_WRITE_TIMEOUT_S", 0.5)
    with Stack(condition="C2", answer_reads=False) as s:
        assert s.primed["primed"] == []
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        fail = wait_for(lambda: s.events("protected_write_failed"), what="a fail-closed record")
        assert fail[0]["reason"] == "no_fc_baseline"
        assert s.shadow.deltas == {}
        assert a.values(PROTECTED) == []
        a.close()


def test_every_reason_code_is_declared():
    """A free-text reason cannot be counted across runs, and a typo'd one silently becomes a
    new category with a count of one."""
    import honeydrone.defender.interceptor as I
    with pytest.raises(KeyError):
        I.ProtectedWriteFailed("something_went_wrong")


# --------------------------------------------------------------- correlation (테스트 8, 9)

def test_the_waiter_does_not_consume_another_parameters_answer(monkeypatch):
    """테스트 9 반례. The vehicle answers a DIFFERENT parameter than the one written.

    This is the shape of the bug that produced missing_rate 0.975: a slot matched by name that
    accepted whatever arrived next. The write must fail closed on the timeout, and the other
    parameter's answer must still reach the attacker.
    """
    import honeydrone.defender.interceptor as I
    monkeypatch.setattr(I, "PROTECTED_WRITE_TIMEOUT_S", 0.5)
    with Stack(condition="C3", write_mode="wrong_param") as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        fail = wait_for(lambda: s.events("protected_write_failed"), what="a fail-closed record")
        assert fail[0]["reason"] == "fc_response_timeout"
        assert a.values(PROTECTED) == []
        assert s.shadow.deltas == {}
        # The unrelated answer was NOT eaten: it went to the attacker like any other frame.
        other = next(k for k in BASELINE if k != PROTECTED)
        wait_for(lambda: a.values(other), what="the unrelated parameter's answer")
        a.close()


def test_concurrent_protected_writes_do_not_cross(monkeypatch):
    """테스트 8. Two sessions, two protected parameters, at the same time.

    MAVLink has no request id, so the answers are told apart by serialising the writes and
    keeping exactly one correlation slot armed. Each attacker must get its OWN value back, and
    neither FC value may move.
    """
    with Stack(condition="C3") as s:
        a1, a2 = s.attacker(), s.attacker()
        before = dict(s.vehicle.params)
        t1 = threading.Thread(target=a1.write, args=(PROTECTED, 88.0))
        t2 = threading.Thread(target=a2.write, args=("FENCE_RADIUS", 999.0))
        t1.start(), t2.start()
        t1.join(), t2.join()

        wait_for(lambda: a1.values(PROTECTED), what="session 1's acknowledgement")
        wait_for(lambda: a2.values("FENCE_RADIUS"), what="session 2's acknowledgement")
        assert a1.values(PROTECTED)[-1] == 88.0
        assert a2.values("FENCE_RADIUS")[-1] == 999.0
        # Neither session may see the other's answer as its own parameter.
        assert 999.0 not in a1.values(PROTECTED)
        assert 88.0 not in a2.values("FENCE_RADIUS")
        assert s.vehicle.params[PROTECTED] == before[PROTECTED]
        assert s.vehicle.params["FENCE_RADIUS"] == before["FENCE_RADIUS"]
        assert s.shadow.deltas == {PROTECTED: 88.0, "FENCE_RADIUS": 999.0}
        a1.close(), a2.close()


# --------------------------------------------------------------- instrumentation (E)

def test_a_protected_write_records_every_segment_once():
    """S-03 (E). Raw monotonic stamps AND derived durations, on one correlation id."""
    from honeydrone.defender.lineage import DERIVED, STAGES
    with Stack(condition="C3") as s:
        a = s.attacker()
        a.write(PROTECTED, 88.0)
        ack = wait_for(lambda: s.events("rewrite_write_ack"), what="the acknowledgement")
        timing = ack[0]["timing"]

        assert set(timing["monotonic"]) == set(STAGES), "every segment of the path is stamped"
        assert set(timing["durations"]) == {d[0] for d in DERIVED}
        assert timing["correlation_id"] == ack[0]["correlation_id"]
        # Monotonic, in path order, and the round trip is a real one rather than an instant.
        vals = [timing["monotonic"][st] for st in STAGES]
        assert vals == sorted(vals)
        assert timing["durations"]["upstream_roundtrip_ms"] > 0
        assert timing["durations"]["total_ms"] >= timing["durations"]["upstream_roundtrip_ms"]
        a.close()


def test_a_failed_write_still_records_its_timing():
    """계측 실패가 데이터 평면 성공으로 처리되지 않음 — and the converse: a data-plane failure
    still has to be measurable, or the failure mode is invisible in the evidence."""
    import honeydrone.defender.interceptor as I
    with Stack(condition="C3", write_mode="silent") as s:
        I.PROTECTED_WRITE_TIMEOUT_S = 0.5
        try:
            a = s.attacker()
            a.write(PROTECTED, 88.0)
            fail = wait_for(lambda: s.events("protected_write_failed"), what="the failure")
            timing = fail[0]["timing"]
            assert "attacker_frame_received" in timing["monotonic"]
            assert "upstream_request_sent" in timing["monotonic"]
            # The stages that never happened are absent, not zero.
            assert "attacker_send_complete" not in timing["monotonic"]
            assert "total_ms" not in timing["durations"]
            a.close()
        finally:
            I.PROTECTED_WRITE_TIMEOUT_S = 2.0


def test_a_passthrough_read_is_measured_the_same_way():
    """The same lineage on every node, so a segment cost can be compared across the five."""
    with Stack(condition="C0", role="mission") as s:
        a = s.attacker()
        a.read(OPEN_PARAM)
        rec = wait_for(lambda: [e for e in s.events("passthrough_timing")
                                if e.get("param") == OPEN_PARAM], what="a passthrough record")
        d = rec[0]["timing"]["durations"]
        assert d["upstream_roundtrip_ms"] > 0 and d["total_ms"] > 0
        a.close()


# ------------------------------------------------- the policy plane is beside, never in front

def test_a_policy_update_cannot_stall_an_observation(monkeypatch):
    """S-03 재검수 §7: a protected write must not wait on the policy plane, C2/C3 included.

    Checked on the real PolicyPlane rather than a stand-in: what matters is that `observe()`
    does not hold the lock the update loop holds while it calls the model. `_turn` is made
    slow here; `observe` must still return immediately.
    """
    from honeydrone.defender.policy import PolicyPlane
    plane = PolicyPlane("C3", "hd1", corpus_dir=str(ROOT / "config/defender/engage"),
                        seed=1, snapshot_path=pathlib.Path("/tmp/_s03_snap.json"),
                        identity_seed=1)
    started, release = threading.Event(), threading.Event()

    def slow_update():
        started.set()
        release.wait(5)

    monkeypatch.setattr(plane, "_turn", slow_update)
    plane.observe({"kind": "attacker_msg", "type": "PARAM_SET"}, "write_seen")
    plane.start()
    try:
        assert started.wait(3), "the plane never reached its update"
        t0 = time.monotonic()
        plane.observe({"kind": "attacker_msg", "type": "PARAM_REQUEST_READ"}, "write_seen")
        elapsed = time.monotonic() - t0
        # The update is still running and will be for seconds. An observation that waited on it
        # would put an inference in front of the MAVLink path (DESIGN §0 결정 5).
        assert elapsed < 0.5, f"observe() blocked for {elapsed:.3f}s behind a policy update"
    finally:
        release.set()
        plane.stop()


def test_the_write_path_never_reads_the_policy_snapshot():
    """The snapshot is read where responses are rewritten, not where writes are decided."""
    import ast
    src = (ROOT / "src/honeydrone/defender/interceptor.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in ("_protected_write",
                                                               "_deliver_protected_ack"):
            body = ast.unparse(node)
            assert "_policy()" not in body, f"{node.name} consults the policy plane"
            assert "sleep" not in body, f"{node.name} sleeps"


# ------------------------------------------------------- role vocabulary stays off the wire

def test_no_role_vocabulary_reaches_the_attackers_socket():
    """S-03 재검수 §5. `--role` is evaluator vocabulary; none of it may leave on a frame."""
    banned = [b"honeydrone", b"mission", b"hd1", b"md1", b"decoy", b"C0", b"C1", b"C2", b"C3"]
    with Stack(condition="C3", role="honeydrone") as s:
        a = s.attacker()
        a.read(OPEN_PARAM)
        a.write(PROTECTED, 88.0)
        wait_for(lambda: a.values(PROTECTED), what="the acknowledgement")
        time.sleep(0.3)
        raw = b"".join(m.get_msgbuf() for m in list(a.seen))
        for token in banned:
            assert token not in raw, f"{token!r} reached the attacker's socket"
        # And the identity the attacker can read is the vehicle's own, not this proxy's.
        for m in list(a.seen):
            assert m.get_srcSystem() in (VEHICLE_SYS, 255)
        a.close()


# --------------------------------------------------------------- the condition axis (테스트 13)

def test_c2_and_c3_differ_in_exactly_one_predicate():
    """테스트 13. If a second predicate starts to differ, the comparison stops being about RAG.

    Checked over the whole condition surface, including the data plane's own decision function,
    rather than by reading `rag_enabled` back to itself.
    """
    same = ("fake_accept_enabled", "shadow_enabled", "defender_llm_enabled")
    for fn in same:
        assert getattr(conditions, fn)("C2") == getattr(conditions, fn)("C3")
    assert conditions.rag_enabled("C2") != conditions.rag_enabled("C3")

    for role in roles.ROLES:
        for param in list(conditions.PROTECTED_PARAMS) + [OPEN_PARAM, "WPNAV_SPEED"]:
            assert (roles.suppress_write(role, "C2", param)
                    == roles.suppress_write(role, "C3", param))

    c2, c3 = conditions.summary("C2"), conditions.summary("C3")
    assert {k: v for k, v in c2.items() if k not in ("condition", "rag")} == \
           {k: v for k, v in c3.items() if k not in ("condition", "rag")}


def test_the_role_is_what_decides_whether_a_condition_applies():
    """A mission drone suppresses nothing, ever. A honeydrone suppresses only the protected
    surface, and only outside C0."""
    for cond in conditions.CONDITIONS:
        for param in conditions.PROTECTED_PARAMS:
            assert roles.suppress_write("mission", cond, param) is False
            assert roles.suppress_write("honeydrone", cond, param) is (cond != "C0")
    with pytest.raises(ValueError):
        roles.suppress_write("decoy", "C3", PROTECTED)
