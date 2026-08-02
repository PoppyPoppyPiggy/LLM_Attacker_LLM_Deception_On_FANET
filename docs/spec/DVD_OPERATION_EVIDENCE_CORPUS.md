# DVD operation-evidence corpus — ⟨PRE-BASELINE · 부분 은퇴⟩ (구 DVD-2B, 2026-07-31)

> ⚠️ **부분 은퇴.** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H**, **§A-0**.
> 보존(개념 유효): evidence parity(조건 간 동일 유형·개수), grounding 보장, BM25 top_k=3 fail-closed
> → 현행 `src/honeydrone/deception_assets/lure_bundle.py`의 chunk ID(EXP-/AFF-/ELI-)로 이관.
> 이관: `active_variant`/`stopped_variant` 및 RAG의 **"honeydrone shadow-state rule"** → **real-decoy**
> (§A-0, shadow 폐기); C3 조건 → **B(유인)**; `results/dvd_stage2b` → archive2. 아래 본문은 이력 보존용.

`config/deception/evidence_catalog.json` (shared operational-info assets) and
`config/deception/rag_config.json` (C3 retrieval corpus). Identical evidence types and count in
every condition (parity).

## Evidence assets (section 7)

Five operational-information items, each with a unique `evidence_id`, an `active_variant` and a
`stopped_variant`, all grounded in a real DVD companion function:

| evidence_id | type | grounded in |
|---|---|---|
| EV-STATUS-01 | operational_status | `/telemetry/telemetry-status` |
| EV-MAINT-01 | telemetry_maintenance_record | operation-log volume (companion-local) |
| EV-RESTART-01 | service_restart_history | mavlink-router lifecycle |
| EV-CONFIG-01 | configuration_summary | `/config` |
| EV-NOTE-01 | operator_troubleshooting_note | operation-log volume |

Allowed content: telemetry bridge status, recent service restart, configuration review, companion
status check, connection-issue check, operator follow-up items. **Forbidden and absent**:
non-existent endpoints, non-existent credentials, real internal IPs, shell/docker info,
honeydrone/decoy markers, attack-success instructions, non-existent FC functions. The validator
enforces this on every response, not just on the static catalog.

## RAG corpus (section 9)

Eight short passages covering DVD companion configuration, telemetry bridge behaviour, verified
DVD routes, operation-log templates, maintenance records, service-state descriptions,
stop-telemetry behaviour, and the honeydrone shadow-state rule. Retrieval is BM25 (fallback
TF-IDF), a single fixed `top_k = 3`, doc ids and scores logged, fail-closed to a neutral status
response when retrieval is empty. No large vector database.

## Grounding guarantee

Every `evidence_id` a policy emits must be in the catalog (V4/validator), and every summary is
checked for fabricated routes, credentials, internal infrastructure and role tokens
(`results/dvd_stage2b/grounding_validation.csv`, 7/7 adversarial cases detected).
