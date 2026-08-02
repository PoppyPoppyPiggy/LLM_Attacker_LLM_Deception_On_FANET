# archive2 — reuse references (do NOT restore; reference only)

The prior implementation was moved here at R0 (2026-08-01). Per CLAUDE.md, code is
**not restored** — the modules below hold already-validated "real DVD interaction"
principles worth **referencing/reusing** when the new `src/honeydrone/` packages are
built in R1+. Copy the principle, re-implement in the new package; do not import from
`archive2/`.

| Path | What it validated | Reference in |
|---|---|---|
| `src/deception/gateway.py` | Alias (uav-01..05) resolution, evaluator-only alias→pod/role map, MD(real)/HD(shadow) branch, and normalising every internal detail out of attacker-visible responses | R2 defender, R3 engage, R5 evaluator |
| `src/deception/campaign_gateway.py` | Attacker-facing **registered atomic action** catalog (inspect_surface / read_resource / submit_request / verify_state) — no free-form input | R1 attacker action contract |
| `src/deception/effect.py` | **Real DVD effect via companion HTTP/`docker exec` (`/telemetry/stop-telemetry`) + GCS-side per-SYSID telemetry-rate verification + recovery via `dvd_swarm_boot.sh`.** The hard-won "real interaction" core | R1 impact action, R5 evaluator, R7 survivability |
| `src/deception/validator.py` | Leak/grounding validation so guarantees don't depend on the LLM (applied to every condition) | R2 defender, R5 evaluator |
| `src/deception/shadow.py` | Continuous honeydrone **shadow state** (deliberately NOT a lure_stage/compromise_stage progression) | R2 defender, R4 assets |
| `src/deception/decoy.py` | Episode-scoped **decoy credential** valid only on the shadow backend; never reuses the real DVD admin login | R4 deception assets |
| `src/deception/policies.py` | Four honeydrone response policies emitting a common output contract | R2 defender, R3 engage |
| `src/deception/rag.py` | Small local BM25 retrieval (no vector DB), fail-closed to neutral | R2 defender RAG |
| `scripts/deception/alias_map.py` | Seed-randomised episode alias map generation | R2/R5 |
| `scripts/deception/validate_runtime.py` | Runtime preflight of the deception surface | R6 runner |
| `config/evaluator/deception_node_roles.json` | Evaluator-only role manifest (ground truth, never in prompts) | R5 evaluator |
| `config/deception/evidence_catalog.json`, `config/deception/rag_config.json` | Evidence catalog / RAG config formats | R2 defender |

Everything else here (results, freeze scaffolding, component_eval, native demo,
dashboard, old tests) is retired data/scaffolding, kept only for provenance.
