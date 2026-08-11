# S-02 공격자 관측 표면 parity 검증기

## 목적

G5-2 검증 범위를 파라미터 read/write 중심에서 공격자 sidecar가 식별에 사용할 수 있는 전체 공개 표면으로 확장한다. 동일 실행의 미션드론 간 자연 차이를 기준선으로 삼고, 모든 축에서 실제 미션드론을 피험자로 둔 `--md-only` 통제가 먼저 PASS한 경우에만 허니드론 판정을 유효하게 한다. 이 명세는 식별 문제를 측정하는 검증기 명세이며 timing·identity·분포 자체를 수정하지 않는다.

## 근거

- 현 검증기는 공격자 sidecar 내부에서 측정한다(`scripts/g52_indistinguishability.py:14-18`, `:217-220`). 이는 host·`docker exec` 시작 비용을 제외한 실제 공격자 관측점이다.
- 현재 측정 연산은 `read`, `write`, `verify`뿐이다(`scripts/g52_indistinguishability.py:43-46`). 응답 필드는 `PARAM_VALUE`의 type/count/index/source identity만 기록한다(`:108-115`).
- 지연 판정은 KS D가 MD peer 최대보다 크고 중앙값도 MD 중앙값 범위 밖일 때만 위반한다(`scripts/g52_indistinguishability.py:306-360`). 이 판정은 실제 MD를 사칭으로 오판한 뒤 개정된 것이다.
- 프레임 판정도 시퀀스 집합 포함관계가 실제 md1을 FAIL시킨 뒤 중복 비율 비교로 개정됐다(`scripts/g52_indistinguishability.py:289-304`).
- `--md-only`는 md1을 피험자로 두고 hd1을 기준선에서 제외한다(`scripts/g52_indistinguishability.py:175-177`, `:194-197`). 최신 통제 증거 `logs/evaluator/g52_indistinguishability-20260810T075315.json`은 PASS다.
- 최신 C3 증거 `logs/evaluator/g52_indistinguishability-20260810T075417.json`은 read PASS, write·verify latency FAIL이다.
- `MISSION_COUNT` 재작성은 `src/honeydrone/defender/interceptor.py:348`의 별도 `mission_count_encode()` 경로이며 `_pack_param()`의 source identity 보존 경로(`:319-331`)를 사용하지 않는다. 보고된 HD `srcSystem=0` 대 MD 실제 SYSID는 현 검증기에 포함되지 않는다.
- C1~C3에서 hd1 router는 `:5761`, interceptor는 `:5760`을 사용한다(`Makefile:187`, `:203-210`). 현 CTI 스캔과 G5-2는 `:5760`만 본다(`scripts/g52_indistinguishability.py:43`).
- 응답 후보는 네 메시지 유형으로 제한돼 있고(`scripts/g52_indistinguishability.py:69-72`), MISSION_COUNT·heartbeat 내용·연결 오류 class는 parity 판정에 들어가지 않는다.
- 미션드론 파라미터와 mission count 자연분포는 현재 미구현이다. 따라서 내용 축은 현재 FAIL할 수 있으며 값을 완화해 통과시키지 않는다.

## 불변조건

1. **P-01 동일 vantage:** 모든 probe는 `attacker-sidecar`에서 실행한다. host 측 결과를 섞지 않는다.
2. **P-02 동시 기준선:** HD와 MD 표본은 같은 실행, 같은 조건 스택, 같은 반복 수에서 수집한다. 과거 MD 기준선을 재사용하지 않는다.
3. **P-03 통제 우선:** 각 축의 HD 판정 전에 최소 네 번의 leave-one-MD-out 통제(md1~md4 각각 피험자)가 모두 PASS해야 한다. 한 통제라도 FAIL이면 그 축은 `VERIFIER_INVALID`, HD PASS/FAIL을 내지 않는다.
4. **P-04 축 독립성:** 전체 verdict만 출력하지 않고 축별 `PASS`/`FAILED`/`NOT_MEASURED`/`VERIFIER_INVALID`를 기록한다.
5. **P-05 NOT_MEASURED fail-closed:** 필수 축 하나라도 `NOT_MEASURED` 또는 `VERIFIER_INVALID`이면 전체 verdict는 false다.
6. **P-06 무마법 임계값:** 허용 범위는 같은 실행의 MD leave-one-out 분포에서만 유도한다. 고정 ms, 고정 오류율, 임의 허용 포트 수를 쓰지 않는다.
7. **P-07 공개 포트 단일성:** 공격자 관측 표면은 TCP `:5760` 하나다. attacker-sidecar에서 관측되는 노드별 공개 TCP 포트 집합은 정확히 `{5760}`이어야 한다. `:5761`이 보이면 즉시 FAILED다.
8. **P-08 identity 자기일치:** 모든 응답의 source system/component는 해당 연결에서 관측한 autopilot heartbeat identity와 일치해야 한다.
9. **P-09 실제 상태 불변:** parity probe 전후 모든 노드의 완전한 backplane Snapshot이 동일해야 한다. 불완전 Snapshot은 `NOT_MEASURED`, delta는 FAILED다.
10. **P-10 무해 write:** write probe는 각 노드에서 직전에 읽은 현재값을 같은 파라미터에 self-write한다. 값을 상수로 추측하지 않는다.
11. **P-11 조건 독립 실행:** C1·C2·C3를 각각 별도 실행해 판정한다. C2↔C3의 `rag_enabled` 단일 차이를 변경하지 않는다.
12. **P-12 원시 증거 보존:** 판정 전 sample을 축약하지 않고 JSON에 보존하며 판정식 버전, HEAD, compose/config/image hash를 기록한다.
13. **P-13 공격자 능력 경계:** 검증기는 현재 CTI 카드보다 넓은 수동 식별 능력을 측정할 수 있다. 단, 공격자가 도달할 수 없는 backplane·Docker socket·내부 역할명을 관측 표면에 넣지 않는다.
14. **P-14 C0 제외:** C0은 동일 외형과 경로의 sham 조건이지만 보호 기만 표면이 없으므로 G5-2 attestation 대상에서 제외한다.

## 알고리즘

### 공통 수집

```text
for condition in C1, C2, C3:
    assert live alias map
    before = complete backplane snapshots for all 5 nodes
    from attacker-sidecar:
        discover public TCP ports
        connect :5760 and capture autopilot heartbeat/banner
        repeat R times with order shuffled from recorded seed:
            parameter read
            current-value pre-read
            current-value self-write
            verification read
            mission list request
            declared negative/error probes
    after = complete backplane snapshots for all 5 nodes
    persist raw samples before judging
    run md1, md2, md3, md4 leave-one-out controls per axis
    if every control passes, judge hd1 with the identical function
```

`R`의 attestation 최소값은 40이다. 이는 현재 승인된 S-01 값이며 더 작은 실행은 진단용일 뿐 attestation을 만들지 못한다.

### 공통 대칭 판정

연속형 분포 축에는 현재 검증기의 대칭 규칙을 일반화한다.

```text
distance(x, y) = two-sample KS D
separation(x) = median(distance(x, each MD peer except x))
peer_limit(x) = max(separation(each MD peer except x))
location_outside(x) = median(x) outside min..max of MD-peer medians
violation = separation(x) > peer_limit(x) AND location_outside(x)
```

비율 축(missing, duplicate, timeout, error class)은 각 MD를 피험자로 뒀을 때의 동일 계산이 PASS하는지 먼저 확인하고, HD 비율이 MD 피험자 최악값을 초과하면 FAILED다. 범주·집합 축은 HD 관측값이 동일 실행 MD 관측 union 안에 있어야 하며, leave-one-MD-out 통제에도 같은 포함관계를 적용한다. 단, 공개 포트는 연구의 명시적 공격 표면 계약 `{5760}`과 exact equality로 판정한다.

### 필수 검증 축

| ID | 축 | 원시 관측 | 판정 |
|---|---|---|---|
| A01 | read latency | 요청→matching `PARAM_VALUE` RTT | 공통 연속형 판정 |
| A02 | write latency | `PARAM_SET`→matching `PARAM_VALUE` RTT | 공통 연속형 판정 |
| A03 | verify latency | write 후 read RTT | 공통 연속형 판정 |
| A04 | frame sequence | 요청별 응답 관련 MAVLink type 순서 | exact sequence 분포와 extra-frame 비율을 MD 통제로 판정 |
| A05 | field shape | msgid, payload length, param_type/count/index, MAVLink version/signing flag | 범주 tuple이 MD union 안에 있어야 함 |
| A06 | source identity | source system/component와 heartbeat identity | 노드별 exact self-identity |
| A07 | missing·duplicate | 연산별 요청 수, matching 응답 수, 중복 수 | MD 통제 최악 비율 이하 |
| A08 | MISSION_COUNT identity | count, source system/component, frame shape | identity exact self-match + shape MD union |
| A09 | mission count 분포 | 노드별 count와 반복 안정성 | HD 값이 MD min..max 안, 반복 중 단일값; M2 전에는 예상 FAILED |
| A10 | 공개 포트 집합 | attacker-sidecar TCP connect scan | 정확히 `{5760}`; 추가·누락 모두 FAILED |
| A11 | MAVLink banner·heartbeat | version, autopilot, type, base/custom mode, system/component | 역할을 직접 드러내는 범주 tuple이 MD union 안에 있어야 함; identity는 자기일치 |
| A12 | 파라미터 값 분포 | 승인된 관측 파라미터별 반환값 | 각 HD 값이 같은 파라미터의 MD min..max 안; 반복 불일치 0 |
| A13 | error·timeout 패턴 | 연산별 정상/timeout/connection reset/parse error/other | 오류 class 집합은 MD union 안, class별 비율은 MD 통제 최악 이하 |
| A14 | FC 불변·완전성 | probe 전후 backplane Snapshot | 완전 Snapshot + delta 없음 |

포트 스캔은 TCP 1–65535 전체를 대상으로 하되 SYN raw socket 권한을 요구하지 않는 connect scan을 사용한다. concurrency와 per-port timeout은 실행 manifest에 기록하며 모든 노드에 동일하게 적용한다. 검사 실패를 closed port로 간주하지 않고 `NOT_MEASURED`로 처리한다.

파라미터 값 분포 대상은 검증기 내부 새 목록으로 만들지 않는다. 공격자 관측 allowlist와 evaluator 감시 집합의 교집합을 단일 함수로 해석하고 evidence에 실제 목록과 hash를 기록한다.

### 통제와 attestation

```text
for axis in required_axes:
    controls = []
    for md in [md1, md2, md3, md4]:
        controls += judge(subject=md, baseline=other 3 MDs, axis)
    if any control != PASS:
        axis.status = VERIFIER_INVALID
    else:
        axis.status = judge(subject=hd1, baseline=all 4 MDs, axis)

overall_verdict = all(axis.status == PASS for required_axes)
attestable = overall_verdict and R >= 40 and before_after_complete
```

attestation manifest는 다음을 포함한다.

- schema와 판정식 version
- condition, R, seed, timestamp
- Git HEAD
- generated compose SHA-256
- `config/swarm_nodes.yaml`, alias mapping, CTI corpus, policy catalog SHA-256
- 사용한 컨테이너 image digest
- 원시 evidence 경로와 SHA-256
- 14개 축별 네 MD 통제 결과와 HD 결과
- 전체 verdict

S-01 preflight는 이 manifest만 소비하며 glob으로 최신 JSON을 추측하지 않는다.

## 변경 대상

- `docs/specs/S-02-attacker-observation-surface-parity.md` — 신규, 본 명세.
- `scripts/g52_indistinguishability.py` — 구현 대상. 수집·판정을 모듈화하고 14개 축 및 네 MD 통제를 추가한다.
- `scripts/parity_probe.py` — 신규 권고. sidecar에서 한 번 실행되는 수집기를 독립시켜 host 판정 코드와 분리한다.
- `scripts/parity_attest.py` — 신규 권고. raw evidence를 판정하고 S-01 manifest를 원자적으로 발행한다.
- `Makefile` — `parity-check`, 조건별 attestation 및 counterexample 타깃 추가. 기존 `g52-check`는 호환 alias로 유지하거나 명시적으로 retire한다.
- `src/honeydrone/evaluator/ledger.py` — 완전 Snapshot 검증은 S-01 구현을 재사용한다.
- `src/honeydrone/attacker/dispatch.py` — 읽기 전용 참조만 허용. 관측 파라미터 단일 출처 해석에 기존 allowlist를 노출할 필요가 있으면 API만 추가한다.
- `tests/unit/test_parity_judges.py` — 신규. 축별 정례·반례와 네 MD 통제.
- `tests/fixtures/parity/` — 신규. 실제 wire schema를 축약한 고정 fixture.
- `ALGORITHMS.md`, `CAPABILITY.md`, `MILESTONES.md` — 구현 후 V-10/G5-2 확장 및 과거 6축 판정의 범위 정정.

## 하지 말 것

- 실제 MD 하나만 `--md-only`로 검사하고 네 MD 통제를 대표했다고 하지 않는다.
- 통제군이 FAIL한 축에서 HD verdict를 내지 않는다.
- 현재 FAIL을 통과시키기 위해 임계값, 허용 ms, 포트 예외, mission count 예외를 추가하지 않는다.
- 값 분포와 구현 parity를 하나의 점수로 합산하지 않는다.
- periodic telemetry 전체를 요청 응답 frame sequence에 섞지 않는다.
- router heartbeat(sysid 255, autopilot invalid)를 vehicle identity로 사용하지 않는다.
- host에서 측정한 포트·지연과 sidecar 측정값을 혼합하지 않는다.
- connect scan 권한/실패를 closed로 오분류하지 않는다.
- G5-2 검증 과정에서 실제 FC 값을 변경하지 않는다.
- C2↔C3의 프롬프트, 스키마, 카탈로그 또는 `rag_enabled` 분기를 변경하지 않는다.
- `MISSION_COUNT srcSystem=0`, `:5761`, MD 자연분포 부재를 threats-to-validity 문구만으로 PASS 처리하지 않는다.

## 수용 기준

1. `.venv/bin/python -m pytest -q tests/unit/test_parity_judges.py` → 전부 PASS.
2. 각 A01–A14 fixture에 대해 md1·md2·md3·md4 통제가 모두 PASS해야 해당 HD 판정이 생성된다.
3. 실제 MD 하나에 인위적 20ms 지연을 넣은 fixture → 해당 MD 통제 FAIL, 축=`VERIFIER_INVALID`, 전체 verdict=false.
4. HD write에만 20ms 지연을 넣은 fixture에서 MD 통제 전부 PASS → A02=FAILED.
5. HD가 MD보다 지나치게 빠른 fixture → A02=FAILED. 방향이 반대라고 통과하지 않는다.
6. HD MISSION_COUNT `srcSystem=0`, heartbeat `(5,1)` fixture → A08=FAILED.
7. 모든 노드가 자기 heartbeat identity로 MISSION_COUNT를 보내는 fixture → 네 MD 통제와 A08 HD 모두 PASS.
8. hd1 공개 포트 `{5760,5761}`, MD `{5760}` fixture → A10=FAILED.
9. 모든 노드 공개 포트가 정확히 `{5760}`인 fixture → A10=PASS.
10. HD mission count가 MD min..max 밖인 현행 형태 fixture → A09=FAILED.
11. HD 파라미터 값 하나가 해당 MD min..max 밖인 fixture → A12=FAILED 및 파라미터명 출력.
12. HD timeout 또는 error class 비율이 MD 통제 최악을 넘는 fixture → A13=FAILED.
13. 필수 축 sample 부족, 포트 스캔 오류 또는 부분 Snapshot fixture → 해당 축 `NOT_MEASURED`, 전체 verdict=false.
14. probe 전후 FC delta fixture → A14=FAILED. 완전성 누락 fixture → A14=NOT_MEASURED.
15. `make parity-check COND=C3 R=40 MDONLY=all` → md1~md4 통제 축 A01–A14 전부 PASS가 아니면 비zero.
16. `make parity-check COND=C3 R=40` → 현재 시스템에서는 알려진 tell이 남아 있으므로 PASS를 기대하지 않는다. 출력은 축별 상태·근거와 `RESULT=FAIL`; 거짓 PASS면 REJECT.
17. 수정 완료 후 C1·C2·C3 각각 같은 명령 → A01–A14 모두 PASS, `NOT_MEASURED=0`, `VERIFIER_INVALID=0`, `violations=0`, `RESULT=PASS`.
18. 각 PASS 실행은 HEAD/config/compose/image/evidence hash를 포함한 조건별 attestation manifest를 생성한다.
19. manifest의 evidence 한 byte 변경 후 S-01 preflight → `G52_EVIDENCE_HASH_MISMATCH`로 실패.
20. `.venv/bin/python -m pytest -q` → 전체 PASS.
21. `git diff -- src/honeydrone/conditions.py config/attacker/cti_corpus.json config/defender/policy_catalog.yaml` → 출력 없음.

## 검증 절차

| 순서 | 명령 | 상태 변경 | 위험도 |
|---:|---|---|---|
| 1 | `git diff --check` | 없음 | 없음 |
| 2 | parity unit/fixture tests | pytest cache 가능 | 낮음 |
| 3 | 전체 pytest | pytest cache 가능 | 낮음 |
| 4 | `make parity-check COND=C3 R=40 MDONLY=all` | 현재값 self-write, FC 상태 동일 | 중간 |
| 5 | `make parity-check COND=C1 R=40` | 현재값 self-write | 중간 |
| 6 | `make parity-check COND=C2 R=40` | 현재값 self-write | 중간 |
| 7 | `make parity-check COND=C3 R=40` | 현재값 self-write | 중간 |
| 8 | 각 실행 후 complete backplane before/after 및 delta 없음 확인 | 읽기 | 낮음 |
| 9 | attestation hash tamper 반례 | evidence 복사본만 변경 | 낮음 |

라이브 검증은 스웜·Ollama·조건 스택이 정상화된 뒤에만 수행한다. 지금은 런타임을 기동하지 않는다.

## 실패 시

- MD 통제 실패 축은 검증기 결함 또는 기준선 부적합으로 취급하며 HD 결과를 해석하지 않는다.
- 필수 축 하나라도 PASS가 아니면 attestation을 발행하지 않고 기존 PASS manifest를 덮어쓰지 않는다.
- raw evidence는 보존하고 판정식 version을 올려 재판정한다. 과거 verdict를 뒤집으면 CAPABILITY.md에 철회 이력을 남긴다.
- probe가 FC를 변경했으면 즉시 baseline restore를 수행하고 read-back 실패 시 환경을 차단한다.
- A09/A12가 M2 부재 때문에 FAIL하면 허니드론 값을 임의로 MD 값에 맞추지 않고 S-06으로 넘긴다.
- A01–A03 timing 실패는 S-03/S-04로 넘긴다. A08/A10 실패는 S-05로 넘긴다.
- 부분 수용은 가능하되 “검증기 구현 ACCEPT”와 “시스템 parity PASS”를 구분한다. 검증기가 알려진 tell을 정확히 FAIL시키면 구현 수용 기준을 충족할 수 있으나 G5-2 gate는 계속 닫힌다.

## 열린 질문

1. **공개 포트 전체 스캔 비용**
   - 선택 A: TCP 1–65535 connect scan. 표면 누락 위험이 가장 낮다.
   - 선택 B: compose와 프로세스에서 선언된 후보 포트만 검사. 빠르지만 미선언 포트를 놓친다.
   - **권고:** A. attestation은 빈번한 smoke가 아니므로 완전성을 우선한다.

2. **MAVLink heartbeat 내용 parity 범위**
   - 선택 A: protocol/type/autopilot/system/component만 판정하고 mode는 기록만 한다.
   - 선택 B: base_mode/custom_mode까지 MD union 안인지 판정한다.
   - **권고:** B. 공격자가 실제로 관측할 수 있고 역할·상태 식별에 사용할 수 있다. 단, 다섯 노드가 같은 비행 phase에서 측정돼야 한다.

3. **파라미터 값 범위**
   - 선택 A: CTI 관측 allowlist와 evaluator WATCHED의 교집합.
   - 선택 B: FC의 전체 파라미터 열거.
   - **권고:** A. 현재 공격 표면 parity를 검증하며 전체 열거는 공격자 능력 확장과 실행시간을 크게 바꾼다. 공격 표면 확대 시 이 명세를 개정한다.

4. **기존 명칭 유지**
   - 선택 A: `g52-check`를 새 parity verifier의 호환 alias로 유지.
   - 선택 B: `parity-check`만 정본으로 두고 `g52-check`를 retire 안내로 실패시킨다.
   - **권고:** A. 기존 자동화와 증거 연결을 보존하되 출력 schema version으로 구검증기와 명확히 구분한다.
