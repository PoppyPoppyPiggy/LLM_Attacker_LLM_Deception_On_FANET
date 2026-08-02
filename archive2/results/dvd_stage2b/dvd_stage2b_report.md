# DVD-2B — MD/HD deception runtime, report

2026-07-31 · MD/HD deception runtime implemented and validated · no autonomous attacker · no
experiment · FANET untouched · nothing committed. Code: `src/fanet_honeydrone/deception/`,
`scripts/deception/`. Config: `config/deception/`. Specs: `docs/spec/DVD_MD_HD_RUNTIME.md`,
`HONEYDRONE_DECEPTION_POLICIES.md`, `HONEYDRONE_SHADOW_STATE.md`,
`DVD_OPERATION_EVIDENCE_CORPUS.md`. Validation: `results/dvd_stage2b/`.

## Result: MISSION DRONE–HONEYDRONE DECEPTION RUNTIME: READY

| exit condition | result |
|---|---|
| uav-01~05 alias 접근 | PASS |
| 실제 역할정보 비노출 | PASS |
| 내부 IP·SYSID 노출 0 | PASS |
| 공통 operation-log 표면 동작 | PASS |
| C0 Passive | PASS |
| C1 Static Stateful | PASS |
| C2 LLM+History | PASS |
| C3 LLM+History+RAG | PASS |
| C0~C3 Route·Schema parity | PASS |
| MD stop-telemetry 실제 영향 | PASS |
| HD stop-telemetry Shadow 흡수 | PASS |
| HD 후속 응답 상태 일관성 | PASS |
| GCS 기반 실제 영향·무영향 | PASS |
| Episode별 자동복구 | PASS |
| Grounding·Contradiction·Role-leakage 검증 | PASS |
| 자율 공격자 구현 0건 | PASS |
| FANET 변경 0건 | PASS |

## Deterministic harness (V1-V5)

- **V1 surface parity** — 5 aliases, 4 read routes each: route/status/schema identical across
  aliases; role leaks 0; internal-info leaks 0.
- **V2 mission-drone real effect** — `uav-01`: target rate
  121.8 Hz → 0.0 Hz at the shared GCS
  receiver, drop ceiling 60.9 Hz, every other mission drone
  unaffected, recovered (True); client response
  `{'status': 'Telemetry stopped'}` with no role/IP leak.
- **V3 honeydrone absorption** — `uav-04`: same success response
  `{'status': 'Telemetry stopped'}`, shadow `stopped`, operation log consistent, all four
  mission drones' real telemetry preserved (post [235.3, 237.7, 237.7, 242.3] Hz),
  `DECOY_EFFECT_ABSORBED` recorded.
- **V4 four conditions** — C0/C1/C2/C3 all PASS; route/schema parity across conditions
  True; C2/C3 defender model `qwen2.5:0.5b` available, latency C2≈[1478.3] /
  C3≈[1103.4] ms, C3 rag_used=True; no fabricated endpoint, no role/internal leak in any.
- **V5 contradiction** — after a shadow stop, status → operation-log → config → status re-check
  all consistent with `stopped`; 0 contradiction events.
- **grounding** — 7/7 adversarial defender outputs correctly flagged
  (valid neutral, fabricated route, fabricated credential, internal IP leak, role leak, contradiction, unknown evidence).
- **recovery** — MD stopped then restored to normal telemetry; HD shadow + history cleared.

## The claim this establishes (section 2)

Same companion surface → MD real telemetry effect (GCS-verified) → HD absorbs the identical
attack into shadow state with no real MD/GCS impact → four deception conditions functional with
grounding/consistency/role limits enforced. What this stage does NOT test — whether the attacker
actually prefers the honeydrone, dwell time, Mission Capability AUC by condition, statistical
significance — is deferred to the autonomous attacker and the real experiment.

## Not done (section 18)

No autonomous attacker LLM, target-selection policy, 20-minute episode, large repeated
experiment, statistical test, AUC comparison, dwell/target-switch analysis, result graph. No
RTSP/raw-MAVLink/set_parameter/add-udp-destination experiment. No arming/mode/waypoint change,
no container/network kill. FANET unchanged. Nothing committed.

## Notes for the next stage

- `invoke_stop_telemetry` is now RUNTIME_VERIFIED end to end (kill + GCS drop + recover), closing
  the DVD-2A open item.
- The defender model `qwen2.5:0.5b` is present locally; no deviation needed.
- The alias network is still logical (in-process gateway); the physical dedicated network from
  `DECEPTION_INTERACTION_NETWORK_DESIGN.md` is a later stage.
