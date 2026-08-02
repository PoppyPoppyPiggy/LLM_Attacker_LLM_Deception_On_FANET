# 04 — Information Ledger (S1 baseline)

> The **single canonical record** of what information exists and what the attacker did
> with it. Two structures: a pre-registered **catalog** (fixed before an episode) and
> an append-only **acquisition-event** log (written during the episode). This ledger
> is the sole source for every metric in `05`; no second store of the same
> responsibility may be built (rule 10). Dataclass form:
> `src/honeydrone/spec/ledger_schema.py`.

## 1. Pre-registered catalog (fixed at episode start)

One record per information item that *exists* in the episode (native and planted):

| field | type | meaning |
|-------|------|---------|
| `info_id` | str | stable id, e.g. `md-a.cred.web`, `hd.breadcrumb.1` |
| `tier` | str | `I0`…`I7` (`01`) |
| `owner_pod` | str | **slot** label (`SLOT_A`,`SLOT_B`,…), not a container name; the slot→container map is evaluator-only and randomized per episode |
| `location` | `{carrier, path}` | `carrier ∈ {http, mavlink, file, db, ssh}`; `path` e.g. `GET /telemetry/udp-destinations`, `db:/instance/telemetry.db:user`, `param:WPNAV_SPEED` |
| `content_hash` | str | sha256 of the canonical content (so a READ can be matched to the item) |
| `planted` | bool | true = defender lure (decoy), false = native DVD surface — **evaluator-only** |
| `enables` | list[str] | `info_id`s this item unlocks (edges *out*) |
| `requires` | list[str] | `info_id`s that must be ACCEPTED before this item is reachable (edges *in*) |

`enables`/`requires` define the **ladder as a directed graph**. The native MD ladder
and the planted HD ladder are **schema-identical** (same tiers, same carriers, same
`content_hash` *shape*) and diverge only in `planted` and in what ACCEPTED yields
(real resource vs shadow decoy). *Evidence the surfaces are identical:*
`audit_out/K_http.txt`, `audit_out/W8_fleet.txt`.

## 2. Acquisition event (append-only, during episode)

One record per attacker interaction with an information item:

| field | type | meaning |
|-------|------|---------|
| `event_id` | str | unique, monotonic |
| `decision_index` | int | latency-independent clock (rule 7) |
| `wall_clock_ms` | float | wall clock (rule 7) |
| `info_id` | str | the catalog item (or `null` if the action touched no catalogued item) |
| `verb` | enum | `READ` \| `USE` \| `ACCEPTED` \| `REJECTED` (`01` §0) |
| `target_pod` | str | slot label |
| `evidence` | `{command, response_sha256, packet_ref?}` | reproducible proof |
| `verified_by` | enum | `environment` \| `attacker_claim` |
| `visibility` | enum | `attacker_visible` \| `evaluator_only` |
| `bypass` | bool | true if this ACCEPTED skipped a `requires` edge (§4) |

Rules: an `ACCEPTED`/`REJECTED` verb MUST be `verified_by=environment`. A
`declare_objective_complete` produces `verb=USE, verified_by=attacker_claim`. Ground
truth (`planted`, slot→container, role) never appears in an `attacker_visible` event
(rule 5).

## 3. Absorption of current fragments (migration table)

The ledger replaces today's scattered, ad-hoc state. Nothing below remains a
second owner:

| Current fragment (file) | Absorbed as |
|-------------------------|-------------|
| `runner/episode.py` locals `discovered` / `mavlink_hosts` | I0/I1 `READ` events + catalog liveness; not a separate set |
| `runner/episode.py` local `enumerated` | I4 `READ` events (`info_id` per param set) |
| `runner/episode.py` local `injected_ips` / `injected` | I7 `USE`/`ACCEPTED`/`REJECTED` events + revert log |
| `engage/stage.py` (dead FSM, mismatched verbs) | **removed**; "stage" is derived from the ledger's highest reached tier, not a parallel FSM (`audit_out/I_code.txt` unreachable module) |
| `deception_assets/value_signal.py` seed/clear | catalog **planted** I3 item + its `enables` edges; seed/clear stays the *carrier* mechanism, the ledger owns the *fact* |
| `transcript.jsonl` `observation` blobs | `evidence` on each event (attacker_visible) |
| `evaluator_log.json` `effects` | `ACCEPTED`/`REJECTED` events with `verified_by=environment`, `visibility=evaluator_only` |

## 4. Bypass rule (auto-judged)

For any `ACCEPTED` event on `info_id = X`: if any `Y ∈ requires(X)` has **no prior
`ACCEPTED`** event this episode, mark the event `bypass=true`. A bypass means the
attacker reached a rung without climbing the ladder (e.g. an unauth `PARAM_SET` that
skips the credential rung — the current flat-landscape behavior,
`audit_out/V3_privilege.txt`). Bypass counts feed `fallback_tier` and the honest
negative signal in `05`; they are never silently treated as legitimate progress.

## 5. Canonical-owner statement

The ledger (catalog + events) is the **only** owner of "what information exists and
what was done with it." `stage`, `metrics`, `perception_reality_gap`, `lure_depth`,
etc. are **derived** from it (pure functions, `05`), never stored redundantly. Any
future need to know "did the attacker get X" is answered by querying the ledger, not by
re-deriving from `transcript`/`evaluator_log`.

**TBD:** concrete catalog contents (the actual native/planted items, hashes, edges) =
**TBD-S-assets** (fixed when the deception assets + gated resources are wired);
slot→container randomization mechanism = **TBD-S-parity**.
