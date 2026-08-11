# S-01A 실험 게이트 폐쇄 보완

## 목적

S-01 구현 커밋 `224870f`에서 발견된 세 가지 fail-open 가능성을 닫는다. 과거 quarantine이 새 campaign을 영구 차단하는 범위 오류, build 이후 compose hash가 바뀌는 TOCTOU, `tail`이 하위 episode 실패를 숨기는 pipeline 오류를 수정한다. 동시에 테스트베드 내부 용어를 논문 원고가 아니라 실험 적격성 책임에 맞게 정리한다.

## 근거

- `scripts/campaign_report.py:123`은 `--since`로 표시할 episode를 골라도 `eligibility_report(path)`에는 scope를 전달하지 않는다. 따라서 strict 판정은 canonical 원장의 과거 experiment 전체를 검사한다.
- `Makefile:233-241`은 전체 preflight 뒤 `make build`로 compose를 재생성한 다음 별도 hash 재검증 없이 `swarm-up`을 실행한다. attestation이 결합한 compose와 실제 실행 compose가 달라질 수 있다.
- `Makefile:247`의 `$(MAKE) ... test-attacker ... | tail -12 || exit 1`은 파이프라인 마지막 명령인 `tail`의 성공으로 하위 Make 실패를 숨길 수 있다.
- S-01은 raw evidence 삭제를 금지하므로 과거 incomplete episode를 제거해 strict 판정을 회복하는 방식은 허용되지 않는다.
- S-01 구현은 `config_sha256`을 `{path: sha256}`, `md_controls`를 `{md1..md4: object}`로 사용한다. 이 형식은 S-02 producer 계약으로 확정됐다.

## 불변조건

1. 새 campaign의 strict 판정은 정확히 그 campaign에 속한 episode만 대상으로 한다.
2. campaign 귀속은 부분 문자열이나 시간 추정이 아니라 생성된 `campaign_id` exact match로 판정한다.
3. 과거 quarantine은 전체 감사에는 계속 표시되지만 새 campaign의 성공 여부를 바꾸지 않는다.
4. strict scope에 experiment episode가 0개면 FAIL한다.
5. 모든 campaign episode는 동일한 `campaign_id`를 원장에 기록한다.
6. 직접 실행한 단일 experiment는 자기 `episode_id`를 strict scope로 사용할 수 있다.
7. 상태 변경 전 request preflight와 build 후·swarm-up 전 environment preflight를 모두 통과해야 한다.
8. environment preflight가 검증한 compose bytes는 이후 swarm-up 전까지 변경되지 않아야 한다.
9. 하위 `test-attacker`의 nonzero 종료는 `tail`, `tee` 또는 shell pipeline에 의해 zero로 바뀌지 않는다.
10. S-01의 canonical ledger, snapshot 완전성, attestation schema와 C2↔C3 단일 차이는 유지한다.

## 알고리즘

### Campaign scope

```text
campaign_id = "campaign-" + UTC basic timestamp + "-" + 12 hex random suffix
export/pass campaign_id explicitly to every test-attacker invocation
episode_start.payload.campaign_id = campaign_id
episode_end.payload.campaign_id = campaign_id

eligibility_report(path, campaign_id=None, episode_id=None):
    reject simultaneous campaign_id and episode_id
    raw experiment episodes = exact scope match
    classify only scoped episodes for strict verdict
    separately return global_quarantine_count for audit display
```

모든 이벤트 행에 campaign_id를 새 top-level 필드로 추가하지 않는다. 기존 고정 event schema를 불필요하게 깨지 않도록 `episode_start`와 `episode_end` payload에 기록하고, 둘의 exact equality를 적격성 조건으로 추가한다.

### Two-phase preflight

```text
request preflight (첫 recipe, 상태 변경 전):
    validate RUN, SECS, CONDS
    for experiment: validate manifest presence, schema, condition, verdict structure

make build

environment preflight (swarm-up 전):
    recompute HEAD
    hash generated compose
    hash config and alias source
    inspect immutable image digests
    hash raw parity evidence
    compare every value with manifest
    PASS only if all match

make swarm-up
```

CLI는 `--phase request|environment`를 명시적으로 요구한다. 기존 단일 호출 호환 모드는 두 phase를 모두 수행하되 campaign에서는 사용하지 않는다. Environment phase 이후 swarm-up 전에는 build나 compose writer를 호출하지 않는다.

### Pipeline status

```text
run test-attacker while preserving its exit status
capture/display last 12 lines only after status is known
if child_status != 0:
    print captured tail
    exit child_status
continue only on zero
```

Bash를 사용하면 `PIPESTATUS[0]`을 같은 shell recipe 안에서 즉시 저장한다. 별도 recipe line이나 subshell 밖에서 읽지 않는다.

### 용어

코드·CLI 신규 정본은 `experiment`를 사용한다.

- `--strict-experiment` 정본
- `--strict-paper`는 한 release 동안 deprecated alias로 허용하되 경고 출력
- 출력: `eligible experiment data`, `experiment results pipeline`
- 기존 함수 `experiment_events()`는 호환성을 위해 유지 가능

## 변경 대상

- `docs/specs/S-01A-experiment-gate-closure.md` — 신규.
- `Makefile` — campaign_id 생성·전달, 2단계 preflight, pipeline status 보존, strict 명칭.
- `scripts/experiment_preflight.py` — request/environment phase 분리.
- `scripts/test_attacker.py` — `--campaign-id`, start/end payload 기록.
- `src/honeydrone/evaluator/event_ledger.py` — exact campaign/episode scope 적격성.
- `scripts/campaign_report.py` — `--campaign-id`, `--episode-id`, `--strict-experiment`, global audit와 scoped verdict 분리.
- `tests/unit/test_experiment_guards.py` — scope, TOCTOU, pipeline 반례 추가.
- `ALGORITHMS.md`, `DESIGN.md`, `CAPABILITY.md`, `MILESTONES.md` — S-01과 S-01A 구현을 합친 초안만 제시하고 승인 전 직접 수정하지 않는다.

## 하지 말 것

- `SINCE` 부분 문자열을 strict 적격성 scope로 사용하지 않는다.
- 과거 quarantine 행을 삭제하거나 archive로 옮겨 새 campaign을 통과시키지 않는다.
- build 전 compose hash만 검사하고 실제 실행 artifact 검증이라고 주장하지 않는다.
- environment preflight 뒤 compose를 다시 생성하지 않는다.
- `|| true`, `tail`, `tee`로 child status를 잃지 않는다.
- S-02 attestation producer를 이 보완에서 구현하지 않는다.
- `paper` 용어를 테스트베드 구성요소나 연구효과 판정으로 확대하지 않는다.

## 수용 기준

1. 과거 quarantined experiment 1개와 현재 valid campaign 1개 fixture에서 `campaign_report --strict-experiment --campaign-id <current>` → exit 0, scoped quarantine=0, global quarantine=1.
2. 같은 fixture를 과거 campaign_id로 실행 → nonzero, 정확한 reason code 출력.
3. 존재하지 않는 campaign_id strict 실행 → nonzero, `EXPERIMENT_SCOPE_EMPTY`.
4. campaign_id 부분 문자열만 일치하는 fixture → 0개로 판정하고 FAIL; substring match 금지.
5. episode_start/end campaign_id 불일치 → quarantine `CAMPAIGN_ID_MISMATCH`.
6. 직접 experiment의 exact episode scope 정례 → 해당 episode만 판정.
7. request preflight에서 `SECS=599` → build/Docker spy 호출 0.
8. request PASS 후 build가 compose를 변경하고 environment manifest가 구 hash인 fixture → `G52_ENVIRONMENT_HASH_MISMATCH`, swarm-up spy 호출 0.
9. build 산출물과 모든 hash가 일치 → environment preflight PASS.
10. environment preflight 뒤 compose writer 호출이 campaign command graph에 없음.
11. test-attacker child exit 7 + tail exit 0 반례 → campaign은 nonzero로 종료하고 로그에 `test-attacker <condition> exited 7`을 보존하며 다음 조건 실행 0회. GNU make 최상위 종료코드가 2로 정규화되는 것은 허용하되 하위 실패코드 7을 성공으로 바꾸거나 증거에서 잃으면 FAIL.
12. test-attacker child exit 0 → 다음 조건 실행 가능.
13. `--strict-paper` 사용 → deprecated 경고와 동일 판정; `--strict-experiment`는 경고 없음.
14. 기존 S-01 테스트와 전체 pytest 전부 PASS.
15. 보호 파일 `conditions.py`, CTI corpus, policy catalog diff 없음.

## 검증 절차

| 순서 | 명령 | 상태 변경 | 위험도 |
|---:|---|---|---|
| 1 | S-01A 신규 단위테스트 | pytest cache 가능 | 낮음 |
| 2 | 기존 S-01 단위테스트 | pytest cache 가능 | 낮음 |
| 3 | 전체 pytest | pytest cache 가능 | 낮음 |
| 4 | Docker wrapper spy campaign 반례 | 임시 로그 | 낮음 |
| 5 | fixture report scope 정례·반례 | 없음 | 없음 |
| 6 | `git diff --check` 및 보호 파일 diff | 없음 | 없음 |

라이브 스웜은 필요하지 않다. 실제 experiment와 migration apply는 실행하지 않는다.

## 실패 시

- 기준 1~12 중 하나라도 실패하면 REJECT하며 S-02 구현으로 넘어가지 않는다.
- 기존 S-01 적격 episode가 새 scope 로직에서 달라지면 원인을 출력하고 자동 migration하지 않는다.
- pipeline status 수정이 smoke campaign을 깨면 status 보존을 제거하지 말고 shell 경계를 수정한다.
- raw 원장은 수정·삭제하지 않는다.

## 열린 질문

없음. campaign_id exact scope, 2단계 preflight, pipeline status 보존, experiment 용어는 본 명세로 확정한다.
