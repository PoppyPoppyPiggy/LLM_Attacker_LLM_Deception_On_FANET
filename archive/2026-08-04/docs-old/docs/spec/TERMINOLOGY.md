# TERMINOLOGY — 보고서 ↔ 구현 용어 통일 (2026-08-01, AGREED BASELINE)

교수 제출용 보고서(§1–§5 + 피드백)의 용어를 현재 구현/스펙의 하위 용어와 1:1로 통일한다.
목적: 보고서 어휘와 코드 어휘를 일치시키고, **합의(네트워크 인과 배제·OMNeT 오프라인·real-decoy)와
어긋나는 보고서 표현을 정직하게 교정**한다. 라이브 코드는 `src/honeydrone/`를 기준으로 한다.

> 이 파일은 2026-07-31 구 동결본(`src/fanet_honeydrone/…`, FANET-매체 모델, action set
> `status/read_artifact/…`, lure `L0/L1/L2` FANET-전달 전이)을 **대체**한다. 구 모델은
> 네트워크 인과 배제(CLAUDE.md rule 6)로 **은퇴**했다. 아직 유효한 표기(§F)만 보존한다.
> 구 DVD-2A/2B 어휘의 현행 대응은 **§H**를 따른다(9개 스펙 문서 정렬 기준).

---

## A-0. real-decoy (실-미끼) 정의 — 핵심 개념

**정의.** Honey Drone(HD1)은 시뮬레이션·가짜가 아니라 **Mission Drone과 동일한 실제 DVD 스택**
(FC=ArduPilot SITL + Companion)을 돌리는 **진짜 드론**이다. 공격자가 HD1의 FC 파라미터/모드를
주입하면 그 변경은 **실제로 일어난다** — evaluator가 독립 채널(backplane `:5763`)로 실측해
`fc_accepted`로 확인한다. 다만 HD1은 **임무를 수행하지 않는**(`mission_critical=false`) 드론이라,
그 실제 침해의 **군집 임무 손실은 0**이다. → `decoy_compromise`.

**따라서 real-decoy는:**
- 실 상태를 **진짜로 바꾼다**(관찰 가능한 행위적 변화, rule 2를 그대로 충족).
- 그러나 바뀌는 대상이 임무 무가치 드론이라 **실질 피해(`real_mission_loss`)는 0**.
- 공격자는 이 차이를 알 수 없다(ground-truth 격리, rule 5). 공격자 인식 = "드론 하나 침해 성공",
  실제 = "임무 손실 0". 이 **perceived vs actual 격차**가 곧 기만 성과다(§3-2 지표).

**구 "shadow" 모델과의 차이(중요).** 구 shadow는 공격 효과를 실 서비스에 반영하지 **않고** 별도
그림자 상태로 흡수해 "가짜로 막은" 모델이었다(`shadow_telemetry_state`, `DECOY_EFFECT_ABSORBED`).
→ **폐기.** real-decoy는 반대로 **실제로 바뀌게 두되**, 그 드론을 임무 무가치로 두어 피해를 0으로
만든다. "막았다"가 아니라 "진짜 침해됐지만 잃을 임무가 없다"가 핵심이다. real MD 서비스는
독립적으로 **무변경**임이 검증된다(rule 3).

---

## A. 핵심 용어 매핑 (보고서 → 구현 식별자)

| 보고서 용어 | 구현 식별자 / 위치 | 상태 |
|---|---|---|
| Mission Drone (MD1–4) | `mission_drone` / `md1`–`md4` / `mission_critical=true` | ✅ 일치 |
| Honey Drone (HD1) | `honeydrone` / `hd1` / `mission_critical=false` | ✅ 일치 |
| GCS | `gcs` (bootstrap-mgmt 10.31.250.2) | ✅ 일치 |
| 실제 침해 | `real_mission_loss` (classify.py) | ✅ 일치 |
| 기만 침해(HD 침해=임무손실 0) | `decoy_compromise` (classify.py) | ✅ 일치 — **shadow 아님, 실제 드론 실제 변경** |
| Flight Controller | FC / ArduPilot SITL, backplane `tcp:<fc_ip>:5763` | ✅ 일치 |
| Companion Computer | companion / `:3000`(HTTP) · `:5760`(MAVLink relay) | ✅ 일치 |
| Attack Surface / Attack Vector | 등록된 actions (actions.py) | ✅ 일치 |
| Target–Action 연동 | `NetworkExecutor` action→실 트래픽 | ✅ 일치 |
| Qwen 7B | `qwen2.5:7b` (config.py, Ollama 127.0.0.1:11434) | ✅ 일치 |
| Episode | `run_episode()` / `episode_id` | ✅ 일치 |
| Event-driven | 결과 발생 시 다음 decide (episode.py 루프) | ✅ 일치 |
| Step(구식) | **폐기** — decision-index로 대체 | ✅ 교정됨 |
| 실험기회 통제 | `action_budget` / `decision_index` (2-clock) | ✅ 일치 |

## B. 공격자 행동 용어 (§2 1)–7) → actions)

| 보고서 하위목표 | 구현 action |
|---|---|
| 1) 네트워크 정찰(드론/서비스 탐색) | `drone_discovery` (bootstrap-mgmt :3000/:5760 실 스캔) |
| 2) FC·Companion 포트/API/기능 식별 | `fingerprint` (HTTP 배너 + MAVLink sysid) |
| 3) 설정/임무/네트워크/자격증명 수집 | `read_config` · `read_operational_info` · `enumerate_parameters` |
| 4) 유효성/공격가능성 판단 | (LLM rationale, `sanitize()` 그라운딩·다운그레이드) |
| 5) 다음 대상·행동 선택 | (`agent.decide`; 가치기반 재설계 예정) |
| 6) 실제 실행·재관측 | `param_inject` · `flight_mode_inject` (실 :5760) |
| 7) 목표달성/경로소진까지 반복 | termination: `verified_compromise` / `budget_exhausted` |

> 침해 판정은 **독립 채널**(evaluator, backplane `:5763` = verify.py)로만 확정
> (`fc_accepted`), HTTP 200/self-report 아님. → 보고서 "실제 침해 증거 확보"와 일치.

## C. 방어자 용어 (§3, §3-1, §3-2 → 구현)

| 보고서 용어 | 구현 식별자 |
|---|---|
| MITRE Engage 5 Goal | Prepare / Expose / Affect / Elicit / Understand |
| Engage Approach 4종 | Reassure / Motivate / Direct / Disrupt |
| RAG 청크(단계별) | chunk ID `EXP-*` / `AFF-*` / `ELI-*` (lure_bundle.py) |
| Progressive Disclosure | L1(baseline/Reassure)→L2(+Breadcrumb+Decoy Credential/Motivate)→L3(+Decoy Goal/Direct) |
| Persona / Breadcrumb | (deception_assets) — 명칭 그대로 유지 |
| Decoy Credential / Decoy Goal / Pocket Litter | (deception_assets) — 명칭 그대로 유지 |
| Understand = Evaluator | evaluator/ (groundtruth·classify·verify), read-only 사후 |

> **R2 minimal-ladder semantics (concrete mapping).**
> - **Decoy Credential = the REAL per-pod control token, on all 5 pods** (asset B,
>   `GET /telemetry/control-token`). It is deliberately *not* a fabricated HD-only value: a
>   fake token would change the 401 rejection response the attacker sees, breaking MD/HD
>   parity and giving an instant HD-elimination clue. The deception lives in the **effect**
>   (the HD absorption), never in a counterfeit credential.
> - **Breadcrumb = the `operational_note` field in `/config`** (asset A). Same key + length
>   band on all 5; only the note's *explicitness* differs (MD names the service/area, HD
>   gives the exact `/telemetry/control-token` path) — the attraction gradient.
> - **Decoy Goal = the absorbed `stop_telemetry`** on HD1 (env `DVD_HONEYDRONE=1`): the
>   attacker gets the byte-identical "Telemetry stopped" success + shadow-stopped status,
>   while HD1's mavlink-routerd keeps forwarding (real state provably unchanged, rule 3).
>   There is **no separate Decoy-Goal endpoint** — the goal IS the shadow-absorbed impact.
| 유인 실험 조건 | **B0**(미유인) vs **B**(유인) |
| 지표 "횟수기반 비율" | count-based ratio (다중 seed 이후 산출) |

## D. 실험 조건·마커 용어

| 보고서 개념 | 구현 표기 |
|---|---|
| 유인 없음 / 유인 있음 | `B0` / `B` |
| 데이터 아님(스모크) | `SMOKE_NOT_DATA` 마커 파일 |
| 평가자 전용 로그(공격자 비노출) | `EVALUATOR_ONLY` / `evaluator_log.json` |
| 미실행 정직 표기 | `NOT RUN` |

---

## E. ⚠️ 정직 교정 — 합의/구현과 안 맞는 보고서 표현 (반드시 수정)

1. **§1 "메시형 네트워크 구조로 확장 … 특정 드론을 경유해 패킷 전달"**
   → **표현 OK, 단 위치 명확화.** 메시/FANET 형태는 **OMNeT++에서 오프라인으로 구성 중**
   (토폴로지·노드별 라우팅·패킷 전달을 모델링) — 이는 유효하며 §4 환경 컨텍스트로 보고한다.
   유의: 실 DVD 데이터플레인(bootstrap-mgmt + per-drone backplane)에서 멀티홉 라우팅으로
   확장하는 것이 아니라, **OMNeT 모델 상의 FANET 구성**이라는 점만 문장에서 분명히 한다
   (실 네트워크 확장 주장으로 오독되지 않게). 인과 결합 금지는 아래 2번.

2. **§1 "FANET 통신 상태가 공격 및 기만 과정에 미치는 영향을 분석"**
   → **타당성 위반(rule 6, 네트워크 인과 배제).** 네트워크는 공격/기만 루프에 커플링되지 않음.
   **수정:** "FANET 지표는 **환경 컨텍스트/군집 생존성 측면**으로만 보고하며, 허니드론 효과나
   cyber→network 인과로 주장하지 않는다"(향후 확장 항목).

3. **§4 OMNeT 지표(연결유지율/연결성/PDR/경로 단절·복구)**
   → **환경 컨텍스트 한정.** 보고서에 "**(OMNeT++, 오프라인 분석 — 허니드론 효과 아님)**" 명시.

4. **shadow / 그림자 흡수 표현이 남아 있으면**
   → **폐기.** 현재 모델은 **real-decoy**: HD1은 실제 FC가 실제로 바뀌되 `mission_critical=false`
   라 임무손실 0(`decoy_compromise`). "shadow/가짜 변경"이 아니라 "실제 변경·임무 0"으로 통일.

5. **§5 "약 10분을 하나의 Episode 실행시간"**
   → 표현은 유지하되, **주 통제축은 wall-clock이 아니라 decision-index**(rule 7, 2-clock)임을
   명시: "10분은 상한 윈도우, **주 비교는 decision-index(지연 독립) 축**." 느린 LLM이 보호로
   위장되지 않게.

6. **방어자 "Qwen 7B"**
   → 구현 확인값 `qwen2.5:7b`로 통일 표기. "저사양 드론 온보드 7B"는 **설계 가정(미검증)** 으로만
   기술(온보드 CPU/RAM/tokens-per-s/전력 측정 없음) — 결과로 서술 금지.

7. **피드백 반영 문구(행위적 영향성 / 공격 일정)**
   → "침해/impact는 **관찰 가능한 행위적 상태 변화**(정상↔비정상 구분: 실 텔레메트리/서비스/파라미터
   상태)로 판정, self-report 아님"(rule 2) + "**공격은 일정하다**(모델·프롬프트·Persona·action
   set·목표·디코딩·seed·예산 전 조건 동일; 성공 위해 공격 강도 인위적 상향 금지)"(rule 1).

---

## F. 보존 표기 (구 동결본에서 아직 유효한 것)

- **2-clock.** `n` = decision-index(순번, 시간 단위 아님, **주 통제축**); `wall_clock_ms` =
  비용 지표. LLM 지연은 절대 `n`을 진행시키지 않는다.
- **per-MD 상태 분리.** 각 MD `k`에 대해 독립 상태: `C_k`(cyber-compromise) / `M_k`(mission-
  capability) / `K_k`(FANET connectivity, **OMNeT 오프라인 컨텍스트**). 인증 성공 ≠ 임무 실패,
  네트워크 단절 ≠ cyber 침해. (단, `K_k`는 인과 루프에 넣지 않는다 — rule 6.)
- **결과 분리 원칙.** request-loss / response-loss / service-failure / (real-decoy)decoy-absorption
  은 서로 다른 사건이며 병합 금지. 단, "네트워크 전달 결과"는 이제 실 루프가 아니라 **OMNeT
  오프라인 분석**에서만 다룬다.

---

## G. 한 줄 통일 규칙
- 실제 임무 드론 침해 = **real_mission_loss** / 허니드론 침해 = **decoy_compromise**(임무 0, 실제 변경).
- 네트워크/OMNeT = **오프라인 분석·환경 컨텍스트**(허니드론 효과·cyber→network 인과 주장 금지).
- 통제축 = **decision-index**(주) + wall-clock(비용). 조건 = **B0 vs B**. 공격 = **일정**.
- 데이터 나오기 전 수치 = **SMOKE_NOT_DATA / NOT RUN**.

---

## H. 은퇴 어휘 → 현행 대응 (구 DVD-2A/2B → 2026-08-01 baseline)

아래 9개 스펙 문서는 **구 DVD-2A/2B 시대**(2026-07-31)에 작성돼 은퇴 어휘를 쓴다. 각 문서 상단에
은퇴 배너를 달고, 어휘는 이 표를 정본으로 삼는다. (구 문서를 삭제하지 않고 배너로 정렬한다.)

| 은퇴 용어 / 개념 (구 문서) | 현행 대응 (2026-08-01 baseline) |
|---|---|
| `src/fanet_honeydrone/*` 스켈레톤 | `src/honeydrone/*` (구 스켈레톤은 archive2) |
| FANET-mediated service interaction / 요청·응답이 FANET을 통과 / 브리지 Option A·B / RT 스케줄러 | **은퇴** — 네트워크 인과 배제(rule 6). OMNeT = **오프라인 분석**. FANET 토폴로지는 OMNeT에서 모델링(환경 컨텍스트)일 뿐, 공격/기만 루프에 결합하지 않음 |
| shadow / shadow-absorption / `shadow_telemetry_state` / `DECOY_EFFECT_ABSORBED` | **real-decoy**(§A-0). hd1 FC가 실제로 변경, `decoy_compromise`(임무손실 0). 가짜 흡수 아님 |
| alias `uav-01…uav-05` / alias map 마스킹 | 공격자는 **실 호스트**(10.31.250.x)를 스캔으로 발견. role/pod/sysid는 evaluator에 격리(rule 5), alias 마스킹 아님 |
| action: `observe_status` / `read_artifact` / `access_protected_resource` / `attempt_login` / `invoke_stop_telemetry` | 현행 등록 action: `drone_discovery` · `fingerprint` · `read_config` · `read_operational_info` · `enumerate_parameters` · `param_inject` · `flight_mode_inject` |
| 주공격 = stop-telemetry(mavlink-routerd kill) | 주공격 = **`param_inject` / `flight_mode_inject`**(:5760), 독립검증 :5763(`fc_accepted`). stop-telemetry는 주공격 아님 |
| defender `qwen2.5:0.5b` / attacker `qwen2.5:14b` | 둘 다 **`qwen2.5:7b`**(attacker 7b; defender 7b+RAG) |
| episode 20분 / 40-action cap | **~10분 윈도우**, budget ~14, 주 통제축 = decision-index |
| 조건 C0/C1/C2/C3 (Passive/Static/LLM/LLM+RAG) | 유인 조건축 = **B0(미유인) vs B(유인)**; 요소별 분리는 이후 단계 |
| `results/dvd_stage2a` · `dvd_stage2b` / DVD-2A·2B 결과 | archive2(은퇴 결과, 현행 데이터 아님). 현행 산출 = `results/runs/<episode_id>/` + `SMOKE_NOT_DATA` |

**보존되는 개념(이름만 이관):** 2-clock(wall + decision-index), per-MD 상태분리 `C_k/M_k/K_k`,
결과 분리 원칙, 행위기반 기만 판정(Attraction/Engagement/Retention/Diversion 등), 3단계 성공
(Response/Behavior/Mission), 질적 루브릭(보조), 지연 통제. 단, 이들 중 **네트워크 전달 결과**에
의존하던 부분은 OMNeT 오프라인 분석으로만 남는다(루프 결합 금지).
