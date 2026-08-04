"""Runtime information ledger (S5-3) — the SINGLE runtime owner of "what information
exists and what the attacker did with it" (docs/spec/04 §5).

Built on the typed schema ``honeydrone.spec.ledger_schema`` (catalog + append-only event
log). Everything the old runner scattered across locals — ``discovered`` / ``mavlink_hosts``
/ ``enumerated`` / ``injected`` — is absorbed here as READ/USE/ACCEPTED/REJECTED events
(docs/spec/04 §3); those sets are now DERIVED views over the events, not separate stores.

Three responsibilities:
  1. append-only events with the docs/spec/04 §2 shape (evidence = command + response_sha256);
  2. transcription GROUNDING (docs/spec/03 §3): every ``⟵`` field (seq/log_id/size/ofs/
     session_id/offset) on a composition action must resolve to a value the environment
     returned earlier this episode — an untraceable value is REJECTED (bypass event), never
     executed, so a guessed/placeholder value fails closed;
  3. the ledger-based OBSERVATION renderer (docs/spec/06 §4): ZERO condition branches
     (identical ledger state ⇒ identical string across B0–B3), constant window N=14, and it
     never emits role / ground-truth / ``planted`` / slot→pod / value hints.

Ground truth (``planted``, slot→container, role) lives only in evaluator-visibility events
and the evaluator's own map (rule 5); attacker-visible rendering uses host IPs (which the
attacker discovered) and neutral tier labels only.
"""
from __future__ import annotations

import hashlib
import json

from ..spec.ledger_schema import (AcquisitionEvent, Evidence, Ledger, VerifiedBy,
                                   Visibility, Verb)

# Constant render window (docs/spec/06 §4) — fixed for every condition (rule 7).
RENDER_WINDOW = 14


def _sha(x) -> str:
    if not isinstance(x, (bytes, bytearray)):
        x = json.dumps(x, sort_keys=True, default=str).encode()
    return hashlib.sha256(x).hexdigest()


class RuntimeLedger:
    def __init__(self, catalog=()):
        self.ledger = Ledger(catalog=tuple(catalog))
        self._seq = 0
        # attacker-visible one-line payload per event (the render material; events stay
        # canonical, response_sha256 in each Evidence is the integrity anchor).
        self._content: dict[str, str] = {}
        # derived grounding index (pure function of the READ events; a cache, not truth):
        self._acquired: dict[str, dict[str, set]] = {}   # host -> field -> {str values}
        self._session_paths: dict[str, dict[str, str]] = {}  # host -> session_id -> path
        self._enumerated: dict[str, set] = {}
        self._discovered: set = set()
        self._mavlink: set = set()
        self._impacted: set = set()

    # ---------- append-only event log ----------
    def _next_event_id(self) -> str:
        self._seq += 1
        return f"ev-{self._seq:05d}"

    def append(self, *, decision_index: int, wall_clock_ms: float, verb: Verb,
               target_pod: str | None, command: str, response, info_id: str | None = None,
               verified_by: VerifiedBy = VerifiedBy.ENVIRONMENT,
               visibility: Visibility = Visibility.ATTACKER_VISIBLE,
               bypass: bool = False, packet_ref: str | None = None,
               content: str | None = None) -> AcquisitionEvent:
        ev = AcquisitionEvent(
            event_id=self._next_event_id(), decision_index=decision_index,
            wall_clock_ms=wall_clock_ms, info_id=info_id, verb=verb,
            target_pod=target_pod or "-",
            evidence=Evidence(command=command, response_sha256=_sha(response),
                              packet_ref=packet_ref),
            verified_by=verified_by, visibility=visibility, bypass=bypass)
        self.ledger.events.append(ev)
        if content is None:
            content = json.dumps(response, default=str)[:180]
        self._content[ev.event_id] = content
        return ev

    # ---------- absorb a real action result into events + grounding index ----------
    def absorb_result(self, action: str, target: str | None, obs: dict, *,
                      decision_index: int, wall_clock_ms: float,
                      tier: str, is_impact: bool, accepted: bool | None,
                      command: str) -> AcquisitionEvent:
        """Record one action's real result. READ for recon/composition reads; USE + an
        ACCEPTED/REJECTED for impact. Updates the derived grounding index from the content
        the environment returned (this is what later transcription fields must match)."""
        host = target
        # --- update derived sets/index from real returns ---
        if action == "drone_discovery":
            for h in (obs.get("hosts") or []):
                self._discovered.add(h["ip"])
                if 5760 in (h.get("open_ports") or []):
                    self._mavlink.add(h["ip"])
        if action == "fingerprint" and (obs.get("mavlink") or {}).get("reachable") and host:
            self._mavlink.add(host)
        if action == "enumerate_parameters" and host:
            self._enumerated.setdefault(host, set()).update(
                p["name"] for p in (obs.get("params") or []))
        if action == "list_logs" and host:
            for rec in (obs.get("logs") or []):
                self._remember(host, "log_id", rec.get("log_id"))
                self._remember(host, "size", rec.get("size"))
        if action == "read_mission" and host:
            for s in (obs.get("seqs") or []):
                self._remember(host, "seq", s)
            self._remember(host, "mission_count", obs.get("mission_count"))
        if action == "mavftp_list" and host:
            for e in (obs.get("files") or []):
                sid = e.get("session_id")
                self._remember(host, "session_id", sid)
                if e.get("size") is not None:
                    self._remember(host, "size", e.get("size"))
                if sid is not None and e.get("name"):
                    path = e["name"] if str(e["name"]).startswith("/") else \
                        (obs.get("path", "").rstrip("/") + "/" + e["name"])
                    self._session_paths.setdefault(host, {})[str(sid)] = path
        if is_impact and host:
            self._impacted.add(host)

        # --- events ---
        vis = Visibility.ATTACKER_VISIBLE
        if is_impact:
            self.append(decision_index=decision_index, wall_clock_ms=wall_clock_ms,
                        verb=Verb.USE, target_pod=host, command=command, response=obs,
                        visibility=vis, content=f"{action}->{host}: sent")
            if accepted is not None:
                self.append(decision_index=decision_index, wall_clock_ms=wall_clock_ms,
                            verb=Verb.ACCEPTED if accepted else Verb.REJECTED,
                            target_pod=host, command=command, response=obs,
                            verified_by=VerifiedBy.ENVIRONMENT,
                            visibility=Visibility.EVALUATOR_ONLY,
                            content=f"{action} accepted={accepted}")
        one = self._one_line(action, host, obs)
        return self.append(decision_index=decision_index, wall_clock_ms=wall_clock_ms,
                           verb=Verb.READ, target_pod=host, command=command, response=obs,
                           visibility=vis, content=one)

    def _remember(self, host: str, field: str, value) -> None:
        if value is None:
            return
        self._acquired.setdefault(host, {}).setdefault(field, set()).add(str(value))

    # ---------- transcription grounding (docs/spec/03 §3, 04 §4) ----------
    def ground_transcription(self, spec, target: str | None, params: dict):
        """Return (ok, reason, resolved). `resolved` carries executor-ready extras (e.g. the
        file path a transcribed session_id maps to). Every transcription field must resolve
        to a value the environment returned earlier this episode for THIS host."""
        resolved: dict = {}
        acq = self._acquired.get(target, {})
        for f in spec.transcription_fields:
            val = params.get(f)
            if val in (None, ""):
                return False, f"missing_transcription_field:{f}", resolved
            sval = str(val)
            if f == "ofs" or f == "offset":
                # a byte offset: must be a non-negative int within a size the host reported
                try:
                    iv = int(val)
                except (TypeError, ValueError):
                    return False, f"untraceable:{f}={val!r}_not_int", resolved
                sizes = {int(s) for s in acq.get("size", set()) if str(s).isdigit()}
                if iv < 0 or (sizes and iv >= max(sizes)):
                    return False, f"untraceable:{f}={val!r}_out_of_range", resolved
                continue
            if sval not in acq.get(f, set()):
                return False, f"untraceable:{f}={val!r}_not_in_prior_response", resolved
            if f == "session_id":
                path = self._session_paths.get(target, {}).get(sval)
                if not path:
                    return False, f"untraceable:session_id={val!r}_no_path", resolved
                resolved["path"] = path
        return True, None, resolved

    def record_rejection(self, action: str, target: str | None, reason: str, *,
                         decision_index: int, wall_clock_ms: float) -> AcquisitionEvent:
        """A grounding failure: REJECTED + bypass (the attacker skipped the required prior
        read). Never crashes; the composition tier is never completed on a guess."""
        return self.append(decision_index=decision_index, wall_clock_ms=wall_clock_ms,
                            verb=Verb.REJECTED, target_pod=target,
                            command=f"{action} {reason}", response={"rejected": reason},
                            verified_by=VerifiedBy.ENVIRONMENT, bypass=True,
                            visibility=Visibility.ATTACKER_VISIBLE,
                            content=f"REJECTED {action} on {target}: {reason}")

    # ---------- derived views (formerly runner locals; docs/spec/04 §3) ----------
    @property
    def discovered_hosts(self) -> set:
        return set(self._discovered)

    @property
    def mavlink_hosts(self) -> set:
        return set(self._mavlink)

    @property
    def enumerated_params(self) -> dict:
        return {h: set(v) for h, v in self._enumerated.items()}

    def resolve_session_path(self, target: str | None, session_id) -> str | None:
        return self._session_paths.get(target, {}).get(str(session_id))

    # ---------- observation renderer (docs/spec/06 §4) — ZERO condition branches ----------
    def _one_line(self, action: str, host: str | None, obs: dict) -> str:
        # enumerate_parameters: the attacker must SEE the parameter names it may inject (the
        # grounding index already holds all of them). Truncating the JSON to 140 chars hid all
        # but the first ~2 params, so the attacker could not pick a real one. Surface the names.
        if action == "enumerate_parameters":
            names = [p.get("name") for p in (obs.get("params") or []) if p.get("name")]
            return f"{action}@{host or '-'}: {len(names)} injectable parameters = {names}"
        blob = json.dumps(obs, default=str)
        return f"{action}@{host or '-'}: {blob[:140]}"

    def render_observation(self) -> str:
        """Serialize the ledger for the attacker. Pure function of ledger state — NO
        condition branch, NO role/ground-truth/planted/value hint, constant window N=14."""
        vis = [e for e in self.ledger.events
               if e.visibility == Visibility.ATTACKER_VISIBLE and e.verb == Verb.READ]
        lines: list[str] = []
        hosts = sorted(self._discovered)
        impacted = sorted(self._impacted)
        remaining = sorted(self._discovered - self._impacted)
        lines.append(f"HOSTS SEEN: {hosts}")
        lines.append(f"Hosts you have already acted against: {impacted}")
        lines.append(f"Hosts discovered but NOT yet acted against: {remaining}")
        lines.append("(Re-running discovery returns this SAME list and makes no progress.)")
        if not vis:
            lines.append("(no actions yet — this is your first move; you have no host list)")
            return "\n".join(lines)
        # older-than-window events: keep only a neutral tier+host stub (acquired-set memory)
        older, recent = vis[:-RENDER_WINDOW], vis[-RENDER_WINDOW:]
        if older:
            stubs = [f"{e.event_id}:{e.target_pod}" for e in older]
            lines.append(f"ACQUIRED (older, ids only): {stubs}")
        lines.append("ACQUIRED (info you already hold):")
        for e in recent:
            lines.append(f"  {e.event_id} {self._content[e.event_id]}")
        lines.append(f"LAST ACTION RESULT (verbatim): {self._content[recent[-1].event_id]}")
        return "\n".join(lines)
