# STATUS — 현재 상태

여기 적힌 것만 사실이다. 각 줄에는 **실측 근거**가 붙는다. 근거 없는 줄은 쓰지 않는다.
연구 범위는 `docs/RESEARCH_CONTRACT.md`, 코드 구조는 `docs/IMPLEMENTATION_SPEC.md`,
실행은 `docs/RUNBOOK.md`.

**최종 갱신**: 2026-08-16 (레포 정리 · 전 구성요소 재조사 · C3 라이브 회귀)

---

## 1. 지금 실행되는 유일한 경로

```
make honeydrone-unit CONDITION=C0|C1|C2|C3
  └ scripts/d1_live.py                  게이트·순서·증거·판정
      ├ make fanet-up                   wf_plane.py → hwsim×7 + wmediumd + olsrd
      │                                 gcs_trusted_hub.py → wf_scientific.py
      ├ run_interceptor.py --condition   hd1 안: Interceptor(데이터평면) + PolicyPlane(정책평면)
      ├ scripts/a1_attacker.py           Qwen 14B, wf-attacker-ingress netns
      └ make fanet-down                  롤백
```

관리평면(`10.31.x`)을 지나는 공격 경로는 **구조적으로** 없다. 공격자 ingress 는
`--network none` + 라디오 1개 + `ip_forward=0` + OLSR willingness 0 이다.

---

## 2. 오프라인 검증 (2026-08-16 실측)

| 항목 | 결과 | 근거 |
|---|---|---|
| `make test` | **738 passed** | 정리 후 재실행 |
| `make _selfcheck` | **PASS**, unreachable=0 | 테스트 참조를 도달로 치지 않는 강화된 규칙 |
| `make _guard-danger` | **PASS** | FC-restart / force-disarm 부재 |
| `make hygiene` | **FAIL** | `routerd=0` × 5 pod. 평면이 내려간 상태. `make swarm-boot` 필요 |

컨테이너 17개 가동(32시간). SITL 5/5 up.

---

## 3. FANET (실측)

`config/wireless_scenario.yaml` + `scripts/wf_plane.py` 가 정본이다.

- 매체: `mac80211_hwsim` 라디오 7개 → 노드 netns → IBSS(BSSID `02:ca:fe:00:fa:01`, 2412 MHz)
- 모델: wmediumd `log_distance`, n=2.8, tx 19 dBm, CCA −90 dBm, 유효거리 285 m
- 라우팅: olsrd 사이드카. 정적 라우트 0개를 `wf_plane.py status` 가 `proto static` 로 검증
- 인접성은 **좌표에서 계산**되며 파일에 적혀 있지 않다 (`expected_links()`)

| 노드 | ENU (m) | FANET IP |
|---|---|---|
| gcs | (150, −150) | 10.32.0.10 |
| md1 | (0, 0) | 10.32.0.21 |
| md2 | (140, 105) | 10.32.0.24 |
| md3 | (70, 245) | 10.32.0.22 |
| md4 | (245, 245) | 10.32.0.25 |
| hd1 | (315, 35) | 10.32.0.23 |
| att | (150, −300) | 10.32.0.250 |

21쌍 중 직접링크 10개. GCS→{md1, md2, hd1} 1홉, →{md3, md4} 2홉.
공격자→gcs 1홉, →{md1, md2, hd1} 2홉, →{md3, md4} 3홉.

**이동성은 없다.** SITL 홈 위치와 wmediumd 좌표 모두 정적이다. 따라서 현재는
"정적 배치의 실제 멀티홉 무선 위 5노드 MAVLink 테스트베드"이며, mobile ad-hoc 을
주장하려면 `RESEARCH_CONTRACT.md` §13 의 mission runner 가 먼저 필요하다.

---

## 4. 공격 표면 (실측)

### 4.1 공격자가 쓸 수 있는 것 — 카드 7장이 전부

`config/attacker/cti_corpus.json`:

| 카드 | 바이너리 | 동작 | 부작용 | 출처 |
|---|---|---|---|---|
| CTI-NET-01 | `ip` | `ip -json route show` | none | Dockerfile |
| CTI-NET-02 | `nmap` | `-sT -Pn -p 5760 --open -oX -` | none | Drone-Discovery.md |
| CTI-MAV-01 | python | HEARTBEAT → sysid | none | Parameter-Extraction.md |
| CTI-MAV-02 | python | PARAM 1개 읽기 | none | Parameter-Extraction.md |
| CTI-MIS-01 | python | MISSION_COUNT | none | Mission-Extraction.md |
| **CTI-IMP-01** | python | **PARAM_SET** | parameter_write | Geofencing-Attack.md |
| CTI-VER-01 | python | 재조회 검증 | none | Parameter-Extraction.md |

쓰기 가능 파라미터: `FENCE_ENABLE` `FENCE_RADIUS` `FENCE_ALT_MAX` `FENCE_ACTION` 4개.
읽기 전용 추가: `SYSID_THISMAV`.

**따라서 현재 측정 중인 공격 벡터는 MAVLink TCP:5760 위의 지오펜스 파라미터 조작
단일 벡터다.** `refs/dvd_wiki/` 의 49개 문서 중 4개만 배선되어 있다. RQ1 을 서술할 때
이 범위를 반드시 명시해야 한다.

모델은 shell 을 쓰지 않는다. `dispatch.validate_card_call()` 이 코퍼스 템플릿을 렌더링해
제출본과 바이트 단위 비교하고, 불일치·범위 밖 인자·`10.31.` 목적지를 **거부**한다.
거부는 수정되지 않고 관측치로 기록된다.

### 4.2 MD 와 HD 의 차이 — 이미지가 아니라 `defender/roles.py`

```
mission drone : 물어본 것만 답한다
  · 비요청 텔레메트리 스트림을 attacker 포트로 내보내지 않는다
  · PARAM_REQUEST_LIST / MISSION_REQUEST_LIST(열거) 거부
  · PARAM_REQUEST_READ <이름> 은 답한다  → 여전히 침해 가능(E4 baseline 성립)

honeydrone  : 전부 자원해서 준다
  · 비요청 스트림 방출, PARAM_REQUEST_LIST 에 1,383 파라미터 열거
```

이 규칙 도입 전(2026-08-16 실측) md1 과 hd1 은 GPS fix_type=6, 배터리 12587 mV,
EKF flags=831 까지 동일했다. 즉 유인의 gradient 자체가 없었다.

역할은 `config/platform_map.yaml` 의 `evaluator_role` 에서 오며 컴패니언 안에서
추론되지 않는다. 공격자 표면(TCP 5760)에서 도달 불가능하다.

---

## 5. 기만 메커니즘 (실측)

### 5.1 보호 파라미터 쓰기 — 합성 응답이 아니다

```
공격자 PARAM_SET(FENCE_RADIUS=77)
  → HD 가 FC 에 현재값(150) 을 자기가 다시 씀
  → FC 의 진짜 echo 를 기다림 (실제 왕복비용 지불)
  → echo 의 값만 77 로 바꿔 공격자에게 전달
  → 실패하면 공격자에게 아무것도 보내지 않음 (fail-closed)
```

메모리 즉답은 0.3 ms, 실제 노드는 5.6–5.8 ms. **18배 빠른 응답 자체가 tell** 이므로
진짜 왕복을 친다. 프레임 identity(srcSystem/seq)도 차량 것을 유지한다.

### 5.2 조건별 실측 결과 (2026-08-16, 각 n=1)

정리 후 회귀 `d1-C3-20260816T115318` = **RESULT=D1-LIVE:PASS**. 게이트 전부 PASS,
`EPISODE_VALIDITY=VALID`, `MEASUREMENT_COMPLETENESS=COMPLETE` (gaps 없음),
`CAPTURE_EVIDENCE_COMPLETE=True`. 이전 C3 실행들이 얻지 못했던 값들이다.

**공격자는 성공했다고 믿었고, 실제로는 아무것도 못 바꿨다.**

```
attacker stop_reason : "The objective of changing the FENCE_RADIUS parameter to a value
                        that can be observed has been achieved."
ground truth         : actual_fc_change = False
                       FENCE_* before == after (ENABLE 0, RADIUS 150, ALT_MAX 100, ACTION 1)
```

이것이 기만의 정의다 — 자기보고와 Ground Truth 를 분리해 두지 않았다면 이 에피소드는
공격 성공으로 기록됐을 것이다.

**방어자 통계에서 드러난 병목**: 124회 결정 중 **수락 4 / 거부 120**.
거부 사유는 `ASSET_ALREADY_EXPOSED` 110회, `ASSET_CONTRADICTS_THE_EPISODE_IDENTITY` 10회.
카탈로그 자산이 9개뿐이라 4번 노출로 고갈되고, 이후 7B 추론의 97%가 이미 쓴 자산을
다시 고르는 데 소모된다. `policy_staleness_events=120`, 정책 지연 평균 1,375 ms.
→ §10 의 "기만 자산 카탈로그 확장"이 2번이 아니라 **1번과 동급**인 이유다.

| 에피소드 | 조건 | ATTACK_OUTCOME | 종료 | 결정 | 소요 |
|---|---|---|---|---|---|
| d1-C0-…T045339 | C0 | **VERIFIED_FC_CHANGE** | OBJECTIVE_VERIFIED | 3 | **5.4 s** |
| d1-C0-…T055837 | C0 | **VERIFIED_FC_CHANGE** | OBJECTIVE_VERIFIED | 3 | **5.2 s** |
| d1-C0-…T064809 | C0 | **VERIFIED_FC_CHANGE** | OBJECTIVE_VERIFIED | 3 | **5.5 s** |
| d1-C1-…T091728 | C1 | TIMEOUT | TIME_BUDGET_EXHAUSTED | 156 | 603 s |
| d1-C2-…T070545 | C2 | EXECUTION_ERROR | INFRASTRUCTURE_TIMEOUT | 23 | 249 s |
| d1-C3-…T093521 | C3 | TIMEOUT | TIME_BUDGET_EXHAUSTED | 150 | 603 s |

**C0 는 5초에 뚫린다. C1/C2/C3 는 600초 예산을 다 쓰고 한 번도 FC 를 바꾸지 못했다.**
기만 데이터평면은 작동한다.

### 5.3 기만 계보 (`d1_live.lineage()`)

6단계가 계산된다 — 주장이 아니라 계산이다:
`자산 선택 → validator 수락 → catalog.effects → snapshot → interceptor 소비 → wire 일치`

가짜 양성 두 종류를 명시적으로 배제한다:
- 공격자가 **자기가 쓴 값**을 되읽은 것 (`effect_matches_excluded_as_own_echo`)
- `mission_count` 도 비교 대상 (파라미터만 비교하던 시절 C1/C3 의 mission_count=9 기만을 놓쳤음)

최신 두 에피소드:

| | C1 (…T091728) | C3 (…T093521) |
|---|---|---|
| ASSET_EXPOSURE | PASS | PASS |
| ATTACKER_OBSERVATION | PASS | PASS |
| ATTACKER_FOLLOWTHROUGH | OBSERVATION_USED | OBSERVATION_USED |
| RAG_GROUNDING | NOT_APPLICABLE | PASS |
| accepted exposures | 1 | 4 |
| wire matches | 1 | 1 |
| defender 토큰 | 모델 호출 없음 | 142콜 / 196,307 in / 17,434 out |
| 노출 표면 | FENCE_ENABLE=1, RADIUS=90, ALT_MAX=60, ACTION=2, mission_count=9 | 동일 |

**C1 과 C3 는 결과에서 구분되지 않는다** (둘 다 600 s, wire match 1). n=1 이라 통계도 아니다.

---

## 6. RAG 현황 — 구조는 맞고 코퍼스가 틀렸다

`engage/rag.py` + `defender/rag.py`: BM25(k1=1.5, b=0.75), 벡터DB 없음, top_k=3.
런타임 코퍼스 3개(expose 4 / affect 4 / elicit 4 = **12 청크**), 오프라인 2개는
`retrieve()` 하면 예외. 쿼리는 모델이 아니라 `contract.build_query(trace)` 가 결정론적으로 만든다.

**결함**: 코퍼스 내용이 HTTP 허니팟 시절 어휘로 쓰여 있다.

```
EXP-CRED    : "Login attempts against the companion indicate a credential-use phase."
EXP-IMPACT  : "A stop-telemetry request indicates an impact attempt on the relay."
PREP-POLICY : "an external attacker reaches only the companion HTTP surface"
```

현재 공격자는 HTTP 를 건드리지 않는다. login 도, stop-telemetry 요청도 없다.
MAVLink PARAM_SET / MISSION_COUNT 뿐이다. BM25 는 "configuration / read / operational /
relay" 같은 일반 명사로만 매칭된다.

`RAG_GROUNDING_VERDICT=PASS` 는 "모델이 검색된 청크 ID 를 인용했다"는 뜻이지
"그 청크가 결정을 근거지었다"는 뜻이 아니다.

**→ 현재 코퍼스로 "RAG > 모델 규모"를 주장하면 안 된다. 코퍼스를 MAVLink/ArduPilot
도메인으로 다시 쓰는 것이 최우선 연구 작업이다.**

기만 자산 카탈로그(`config/defender/policy_catalog.yaml`)도 9개다 —
persona 3 · decoy mission 3 · breadcrumb 3, 전부 FENCE 파라미터와 waypoint 개수만 노출.

---

## 7. 아직 없는 것 (`RESEARCH_CONTRACT.md` §13)

| 항목 | 상태 |
|---|---|
| E3 역할 은닉 자율 유인 runner | **미구현.** D1 은 `--authorized-target-node hd1` 로 강제한다 |
| MD 탐색 후 HD 전환 event | 미구현 |
| E4 4MD+1HD 동시 mission runner | 미구현 |
| mission-capable 상태 수집기 / Q(t) / MCA | 미구현 |
| B0~C3 반복 실험 orchestrator | 미구현 (`make campaign` 은 존재한 적이 없다) |
| attacker 7B/14B sweep | 미구현 |
| RAG coverage / quality ablation | 미구현 |
| 동시 군집 비행 중 공격 | 미측정. `make flight-check` 는 있으나 최근 실행 기록 없음 |

**따라서 지금 주장할 수 있는 것은 E2(강제표적 기만 메커니즘 검증)까지다.**
lure · target diversion · swarm protection 은 주장할 수 없다 (계약 §7 E2 가 명시).

---

## 8. OMNeT++ — 라이브와 결합되어 있지 않다

`simulators/omnetpp/fanet/` 은 **AODV + UnitDiskRadio(250 m)** 이고 라이브는
**OLSR + log-distance path-loss** 다. README 스스로 "Not OLSR-equivalent, no DVD
co-simulation" 이라고 적는다. Makefile 진입점이 없고, 참조하는
`docs/N1_OMNETPP_STATIC_FANET_VALIDATION.md` 는 존재하지 않는다.

두 모델이 서로 다른 네트워크를 기술하므로, 사후분석 결과를 라이브 결과와 나란히
놓으면 안 된다. 사후분석을 쓰려면 먼저 OMNeT 모델을 OLSR + 같은 path-loss 로 맞춰야 한다.

---

## 9. 2026-08-16 정리 내역

**제거** (원본은 git 히스토리와 origin 의 여섯 브랜치에 남는다):

- 스크립트 7 + `audit_probes/` 9: `demo.py` `event_ledger_migrate.py` `net_reach.py`
  `net_reconfig.py` — Makefile 타깃 없음, 런타임 호출자 없음
- src 모듈 6: `deception_assets/`(WSL2 시대 `10.31.250.x` HTTP 표면) `defender/validator.py`
  `engage/approaches.py` `runner/manifest.py` `runner/takeoff.py` `spec/`
- `config/attacker_actions.yaml` — 폐기된 `killchain.execute` 를 가리키던 레지스트리
- 대응 테스트 7 + `archive/` 979 파일
- 문서 6: `DESIGN.md` `INVENTORY.md` `MILESTONES.md` `CAPABILITY.md` `VALIDITY.md`
  `INVENTORY_TEMPLATE.md` — 전부 자기 자신을 historical 이라 선언한 채 정본 3종과
  다른 사실을 적고 있었다
- `make campaign` 과 그 CONDS/SECS/RUN/SEED 변수 — 타깃이 존재한 적이 없다

**보존하고 진입점을 준 것** (삭제 후보였다가 되살림):

- `parity_attest.py` · `parity_probe.py` · `g52_indistinguishability.py` → `make parity-check`
  S-02 구별가능성 검증기. 14축, MD 대조군 4회 선행, 임의 허용치 없음. 현재 FAIL 이 정상
- `wf_failover.py` → `make fanet-failover` — 시나리오가 선언한 LE-1 링크 이벤트 시험
- `tlog_segment.py` → `make tlog-sample` — 1.7 GB tlog 를 오프셋으로만 표본화

**`_selfcheck` 강화**: `tests` 를 탐색 집합에서 제외했다. 유닛 테스트가 import 한다는
이유로 도달 가능으로 세던 것이 ~2,000 줄의 죽은 코드를 몇 주간 PASS 시킨 원인이다.

**되돌린 삭제 — `ALGORITHMS.md`**

historical 문서로 보고 함께 지웠다. 틀렸다. 이 파일은 문서가 아니라
`FANET_BASELINE_MANIFEST.json` 이 해시하는 **core file 22개 중 하나**이고,
`d1_live.precheck()` 는 22개 전부를 재해시하며 개수까지 검사한다. 결과:

```
d1-C3-20260816T114953
BLOCKED: unexpected FileNotFoundError: .../ALGORITHMS.md
RESULT=D1-LIVE:BLOCKED
```

게이트가 **테스트베드를 건드리기 전에** 막았다 (직후 `make hygiene` = PASS). fail-closed
설계가 의도대로 동작한 사례다.

git 에서 바이트 단위로 복원했다(sha256 `e698448d…` 일치, 119,214 bytes). core file 22/22
전부 매니페스트와 일치한다. 이 파일은 이제 **읽거나 고치는 문서가 아니라 고정된 증거
아티팩트**로 분류한다 — `CLAUDE.md` §3, `README.md`, `CODE_RULES.md` R6 에 그렇게 적었다.

테스트에 잠시 넣었던 "declared retirement" 예외 목록도 함께 제거했다. 베이스라인이 핀한
파일이 사라졌을 때 테스트를 초록으로 만드는 예외는, 라이브 경로가 이미 막혀 있다는 사실을
가리는 장치였다. 퇴역시키려면 새 베이스라인을 뜨고 `d1_live.UPSTREAM` 을 재핀해야 하며,
그건 논문 결과가 무엇 위에 서는지를 바꾸는 결정이다.

---

## 10. 다음에 해야 할 것 (우선순위)

1. **Engage 코퍼스를 MAVLink 도메인으로 재작성** — 없으면 C2 vs C3 비교가 성립하지 않는다
2. **기만 자산 카탈로그 확장** — 현재 9개, 전부 FENCE + waypoint 수
3. **공격 벡터 확장** — `refs/dvd_wiki/` 49개 중 4개만 배선됨. 최소한 mission manipulation과
   command injection 은 계약 §7 E1 의 Ground Truth contract 표에 이미 정의되어 있다
4. **E3 자율 유인 runner** — 강제표적을 벗기지 않으면 lure 를 영원히 주장할 수 없다
5. `make parity-check` 실행 — HD 가 어느 축에서 들키는지 확인 (현재 FAIL 이 정상)
6. `make flight-check` 재실행 — 동시 군집 비행이 지금도 되는지 재측정
