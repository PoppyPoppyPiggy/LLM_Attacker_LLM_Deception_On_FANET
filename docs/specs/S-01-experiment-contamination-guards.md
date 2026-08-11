# S-01 실험 오염 차단 불변조건

## 목적

`run_type=experiment`라는 표지만으로 불완전하거나 선행 게이트를 통과하지 않은 episode가 논문 데이터에 포함되는 것을 막는다. 실행 진입점, ground-truth 수집, 원장 기록, 집계의 네 경계에서 fail-closed를 적용하여 600초가 아닌 실행, 유효한 G5-2 증거가 없는 실행, 부분 snapshot, 비정상 종료 episode가 결과표에 조용히 들어갈 수 없게 한다. 이 명세는 기만 기작이나 G5-2 판정식을 변경하지 않고 데이터 적격성만 정의한다.

## 근거

- `Makefile:183-185`에서 기본값은 `SECS=180`, `RUN=smoke`이다. `Makefile:227-230`은 `RUN=experiment`일 때 600초를 안내할 뿐 실패시키지 않는다.
- 직접 실행 경로도 `scripts/test_attacker.py:81-86`에서 `--seconds` 기본값이 60초이고, `run_type=experiment`와 600초의 결합을 검증하지 않는다.
- `Makefile:214-217`의 `gates`에는 G5-2가 없고, `Makefile:226-247`의 `campaign`도 `g52-check`를 호출하거나 기존 PASS 증거를 검증하지 않는다.
- 최신 피험자 증거 `logs/evaluator/g52_indistinguishability-20260810T075417.json`은 `verdict=false`이며 write와 verify 위반을 기록한다. 통제 증거 `logs/evaluator/g52_indistinguishability-20260810T075315.json`은 `md_only=true`, `verdict=true`이다. 따라서 현재 experiment 진입은 차단되어야 한다.
- `src/honeydrone/evaluator/ledger.py:27-28`은 감시 파라미터 여섯 개를 정의하지만, `src/honeydrone/evaluator/ledger.py:63-71`은 개별 `PARAM_VALUE` 또는 `MISSION_COUNT` timeout을 예외로 승격하지 않고 누락된 Snapshot을 반환한다.
- `scripts/test_attacker.py:127-134`와 `scripts/test_attacker.py:367-378`은 불완전 Snapshot도 기록한다. 특히 delta 계산은 after에 존재하고 before에도 존재하는 키만 비교하므로 누락된 키의 침해를 검출할 수 없다.
- `src/honeydrone/evaluator/event_ledger.py:32-35`는 새 원장을 `logs/evaluator/events.jsonl`에 쓰지만, 과거 `results/evaluator/events.jsonl`도 존재한다. 현재 실측은 각각 3,214행/23 episode와 706행/5 episode이며 전자는 `.gitignore:92`의 `logs/` 규칙에 걸린다.
- `src/honeydrone/evaluator/event_ledger.py:115-118`의 `experiment_events()`는 `run_type == "experiment"`만 검사한다. `episode_end`, snapshot 완전성, restore 결과, gate attestation을 검사하지 않는다.
- `scripts/campaign_report.py:61-66`은 `episode_end` 없는 episode를 화면에 표시만 하고 건너뛴다. 이는 보고서 표시 동작이지 논문 데이터 reader의 quarantine 보증이 아니다.
- 현재 두 원장 모두 `run_type=experiment` 행은 0이다. 따라서 migration과 eligibility 규칙을 지금 적용해도 기존 논문 데이터를 재분류하지 않는다.

## 불변조건

1. **E-01 시간 고정:** `run_type=experiment`인 모든 episode의 선언 시간은 정확히 `600.0`초여야 한다. 다른 값은 원장 생성, 컨테이너 조작, LLM 호출 전에 실패한다.
2. **E-02 진입점 대칭:** `make campaign RUN=experiment`와 `make test-attacker RUN=experiment` 직접 실행 모두 동일한 preflight를 통과해야 한다. Makefile 경고만으로 통제하지 않는다.
3. **E-03 G5-2 선행 게이트:** C0을 제외하고 experiment에 포함될 각 조건은 현재 Git HEAD·generated compose·핵심 설정·실행 이미지와 결합된 유효한 G5-2 PASS attestation을 가져야 한다. 같은 환경의 네 MD leave-one-out 통제도 모두 PASS여야 한다. attestation 부재, FAIL, 조건·HEAD·hash 불일치는 모두 실행 전 실패다.
4. **E-04 C0 의미 보존:** C0은 동일한 외형과 경로를 갖되 보호·기만 기능이 비활성화된 sham 조건이다. C0에는 허니드론 기만 표면 G5-2를 적용하지 않지만, 시간·snapshot·원장 완전성 규칙은 동일하게 적용한다.
5. **E-05 Snapshot 완전성:** 각 노드의 before와 after는 각각 `ledger.WATCHED`의 정확한 키 집합을 가지며 `mission_count`가 `None`이 아니어야 한다. 다섯 노드 중 하나라도 실패하면 해당 episode는 논문 데이터로 부적격이다.
6. **E-06 불완전 before 차단:** before가 불완전하면 첫 CTI retrieval, 공격자 LLM 호출, T0 설정, 공격 행동 전에 중단한다. 실제 공격 기회를 소비해서는 안 된다.
7. **E-07 불완전 after 무효화:** after가 불완전하면 침해 수를 계산하거나 `actual_compromise`를 생성하지 않는다. 가능한 범위에서 baseline 복원과 종료 기록은 수행하되 episode 상태를 `invalid`로 남긴다.
8. **E-08 원장 보존:** raw 이벤트는 append-only로 보존한다. quarantine은 행 삭제나 파일 이동이 아니라 episode 적격성 판정으로 구현한다.
9. **E-09 단일 canonical 원장:** 모든 writer, reader, report, migration 도구는 하나의 상수에서 canonical event ledger 경로를 얻는다. 코드나 명령에 두 번째 활성 경로를 하드코딩하지 않는다.
10. **E-10 중복 없는 migration:** legacy 원장을 canonical 원장으로 합칠 경우 `event_id`를 1차 키로 사용한다. 같은 `event_id`의 byte-normalized JSON 내용이 같으면 한 번만 보존하고, 내용이 다르면 충돌로 실패한다. `episode_id`가 같지만 서로 다른 이벤트 집합이면 자동 병합하지 않고 충돌 보고서에 남긴다.
11. **E-11 완결 episode:** 논문 데이터 적격 episode는 정확히 하나의 `episode_start`와 정확히 하나의 `episode_end`를 가져야 하며, 모든 행의 `run_type`, `condition`, `episode_id`가 일치해야 한다.
12. **E-12 유효 종료:** 적격 `episode_end.payload`에는 `valid=true`, 빈 `invalid_reasons`, 빈 `restore_failures`가 있어야 한다. C1~C3에서 `hd_fc_changed=true`인 episode는 부적격이다.
13. **E-13 집계 fail-closed:** `experiment_events()`와 논문용 report는 단순 run-type 필터가 아니라 적격 episode의 행만 반환한다. invalid/incomplete episode가 하나 이상 있어도 유효 episode 집계를 계속할 수 있지만, quarantine 수와 이유를 반드시 함께 출력한다.
14. **E-14 Smoke 격리:** smoke와 mechanism probe는 위 적격성 여부와 무관하게 논문 데이터 reader에서 항상 제외된다.
15. **E-15 C2↔C3 내적 타당도 보존:** 본 변경은 `rag_enabled` 분기, 공격자 프롬프트, CTI 카드, 기만 카탈로그, fake-accept 조건을 변경하지 않는다.
16. **E-16 자기보고 금지:** snapshot 유효성과 실제 침해 판정은 계속 공격자가 도달할 수 없는 backplane `:5763`만 사용한다. 공격자 응답이나 `perceived_compromise`로 누락 ground truth를 보충하지 않는다.

## 알고리즘

### 1. 공통 experiment preflight

```text
function validate_experiment_request(run_type, seconds, conditions, current_head):
    if run_type != "experiment":
        return PASS

    if not finite(seconds) or float(seconds) != 600.0:
        FAIL("EXPERIMENT_SECONDS_MUST_EQUAL_600")

    for condition in conditions:
        if condition == "C0":
            continue
        attestation = load_gate_attestation(condition)
        if attestation missing:
            FAIL("G52_ATTESTATION_MISSING", condition)
        if attestation.schema_version != supported_version:
            FAIL("G52_ATTESTATION_SCHEMA_UNSUPPORTED", condition)
        if attestation.git_head != current_head:
            FAIL("G52_ATTESTATION_HEAD_MISMATCH", condition)
        verify compose, config, alias source, and image hashes against current environment
        if any differs:
            FAIL("G52_ENVIRONMENT_HASH_MISMATCH", condition)
        if attestation.condition != condition:
            FAIL("G52_ATTESTATION_CONDITION_MISMATCH", condition)
        if attestation.subject.verdict is not true:
            FAIL("G52_SUBJECT_FAILED", condition)
        if attestation.md_control.verdict is not true:
            FAIL("G52_CONTROL_FAILED", condition)
        if attestation.subject.repeats < 40 or attestation.md_control.repeats < 40:
            FAIL("G52_REPEATS_BELOW_40", condition)
        verify SHA-256 of both referenced evidence files
        if either hash differs:
            FAIL("G52_EVIDENCE_HASH_MISMATCH", condition)

    PASS
```

`load_gate_attestation`은 “가장 최근 파일을 glob으로 선택”하지 않는다. 조건별 고정 manifest가 정확한 두 증거 파일과 SHA-256, Git HEAD를 지목해야 한다. 원시 G5-2 JSON의 mtime이나 파일명만 신뢰하지 않는다.

### Attestation 계약 — 확정

- **경로:** `data/evidence/evaluator/attestations/g52-C1.json`, `g52-C2.json`, `g52-C3.json`. 파일명은 condition 대문자를 그대로 사용하며 다른 경로를 탐색하지 않는다.
- **schema version:** 문자열 `honeydrone.g52-attestation.v1`.
- **consumer:** S-01의 `scripts/experiment_preflight.py`.
- **producer:** S-02의 `scripts/parity_attest.py`. S-01 구현은 실제 attestation을 생성하지 않는다. S-02가 구현되기 전 실제 C1~C3 experiment가 `G52_ATTESTATION_MISSING`으로 막히는 것은 의도된 상태다.
- **발행 조건:** S-02 필수 축과 md1~md4 leave-one-out 통제가 전부 PASS한 경우에만 임시 파일 검증 후 원자 교체한다. FAIL 실행은 기존 PASS manifest를 덮어쓰지 않는다.
- **필수 결합값:**
  - `git_head`: `git rev-parse HEAD`
  - `compose_sha256`: `dvd/compose/kali-swarm.generated.yaml`
  - `config_sha256`: `config/swarm_nodes.yaml`, `config/attacker/cti_corpus.json`, `config/defender/policy_catalog.yaml`
  - `alias_source_sha256`: `src/honeydrone/aliases.py`
  - `image_digests`: generated compose의 모든 service가 참조하는 image별 immutable image ID 또는 RepoDigest. 태그 문자열만 기록하면 무효다.
  - `evidence_sha256`: S-02 raw parity evidence.
- **검증 규칙:** preflight는 위 값을 현재 파일 및 Docker image inspect 결과와 전부 재계산한다. 필드 부재는 `G52_ATTESTATION_FIELD_MISSING`, Docker/image 조회 불가는 `G52_ENVIRONMENT_NOT_MEASURED`, 값 불일치는 `G52_ENVIRONMENT_HASH_MISMATCH`로 실패한다. HEAD-only 검증은 허용하지 않는다.

Makefile의 `campaign` preflight는 `build`, `swarm-up`, `gates`보다 먼저 실행되어야 한다. Make prerequisite 순서에 기대어 상태 변경 뒤 검사하지 말고, `campaign`이 호출하는 별도 fail-closed 진입점에서 가장 먼저 검사한다. `test_attacker.py`도 동일 Python validator를 직접 호출해 Makefile 우회를 막는다.

### 2. Snapshot 수집

```text
EXPECTED_PARAMS = set(ledger.WATCHED)

function validate_snapshot(snapshot):
    reasons = []
    if set(snapshot.params.keys()) != EXPECTED_PARAMS:
        reasons += missing and unexpected key details
    if snapshot.mission_count is None:
        reasons += "MISSION_COUNT_MISSING"
    return reasons

function collect_all(phase, nodes):
    snapshots = {}
    failures = []
    for node in nodes:
        try:
            snap = ledger.read(node, fc_ip[node])
            reasons = validate_snapshot(snap)
        except EvaluatorUnavailable as error:
            reasons = [normalized error code]
            snap = no value
        if reasons:
            failures += {node, phase, reasons}
        else:
            snapshots[node] = snap
    return snapshots, failures
```

before 실패 시에는 `episode_start`와 invalid `episode_end`만 canonical raw ledger에 남길 수 있다. 이 경우 `valid=false`, `invalid_reasons`에 노드·phase·누락 필드를 기록하고 공격자 행동을 시작하지 않는다.

after 실패 시에는 부분 delta를 만들지 않는다. 확보된 before를 이용해 실제 변경 가능성이 있는 감시 파라미터의 복원을 시도하되, “변경되지 않은 것으로 추정”하지 않는다. 안전한 복원 범위는 기존 baseline 복원 계약을 따르며, 복원 불확실성도 invalid reason으로 남긴다.

### 3. Episode 적격성

```text
function classify_episode(rows):
    reasons = []
    require exactly 1 episode_start
    require exactly 1 episode_end
    require one episode_id, run_type, condition across all rows

    if run_type != "experiment":
        return NON_PAPER

    require episode_start.payload.seconds == 600.0
    require episode_start.payload.preflight.valid == true
    require preflight git_head and evidence hashes still parse correctly
    require exactly one complete fc_state_before for each of 5 nodes
    require exactly one complete fc_state_after for each of 5 nodes
    require episode_end.payload.valid == true
    require episode_end.payload.invalid_reasons == []
    require episode_end.payload.restore_failures == []
    if condition in C1..C3:
        require episode_end.payload.hd_fc_changed == false

    if reasons:
        return QUARANTINED(reasons)
    return ELIGIBLE
```

`experiment_events()`는 먼저 canonical 원장을 episode별로 묶고 `classify_episode`가 `ELIGIBLE`인 episode의 행만 반환한다. 원시 `run_type=experiment` 행 수와 eligible 행 수를 서로 다른 이름으로 제공한다.

### 4. Canonical migration

```text
acquire exclusive migration lock
read canonical file if present
read each declared legacy source exactly once
parse every non-empty line; invalid JSON causes whole migration FAIL
index by event_id
for each legacy event:
    absent event_id -> append to merged set
    same event_id and same canonical JSON -> deduplicate
    same event_id and different canonical JSON -> FAIL, write no destination
group by episode_id and detect metadata conflicts
write candidate to temporary file
fsync candidate
re-read and validate row count, hashes, and JSON
atomic replace canonical destination
write migration manifest with source path, SHA-256, row count,
destination SHA-256, dedup count, conflict count, timestamp, git_head
never delete source automatically
release lock
```

이전 원장은 자동 삭제하지 않는다. 선택된 보존 정책에 따라 read-only archive로 이동하거나 legacy source로 남기되, 활성 writer와 reader는 canonical 경로만 사용한다.

### 5. Quarantine 보고

```text
paper_report():
    raw_experiment_episodes = all run_type=experiment episode ids
    eligible, quarantined = classify each
    print eligible count
    print quarantined count
    print each quarantined episode id and stable reason codes
    calculate paper metrics from eligible only
    return nonzero only when caller requested strict mode and quarantined > 0
```

Quarantine은 raw 증거 삭제가 아니다. 원장은 사실 기록이고, 적격성 함수가 결과 포함 여부를 결정한다.

## 변경 대상

- `docs/specs/S-01-experiment-contamination-guards.md` — 신규, 본 명세.
- `.gitignore` — 구현 대상. canonical `data/evidence/`가 상위 ignore 규칙에 다시 걸리지 않도록 명시적 추적 예외를 둔다.
- `Makefile` — 구현 대상. experiment preflight를 모든 상태 변경보다 앞에 배치하고, 직접 campaign 경로를 차단한다.
- `scripts/test_attacker.py` — 구현 대상. 직접 실행 우회를 막는 공통 preflight, snapshot 완전성 검사, valid/invalid 종료 기록을 연결한다.
- `scripts/campaign_report.py` — 구현 대상. eligible과 quarantined를 분리하고 이유를 출력한다.
- `scripts/experiment_preflight.py` — 신규 구현 대상. 시간·조건·HEAD·G5-2 attestation을 검증하는 단일 CLI.
- `scripts/event_ledger_migrate.py` — 신규 구현 대상. dry-run 기본의 원자적 migration 도구.
- `src/honeydrone/paths.py` — 구현 대상. `data/evidence/evaluator/events.jsonl` canonical 경로의 유일한 상수를 제공한다.
- `src/honeydrone/evaluator/event_ledger.py` — 구현 대상. canonical 경로 단일화, episode 적격성 함수, eligible-only `experiment_events()`.
- `src/honeydrone/evaluator/ledger.py` — 구현 대상. Snapshot 완전성 validator 또는 완전성 메타데이터 제공. 부분 응답을 정상 Snapshot으로 취급하지 않는다.
- `tests/unit/test_experiment_guards.py` — 신규 구현 대상. 시간, attestation, snapshot, quarantine 반례.
- `tests/unit/test_event_ledger_migration.py` — 신규 구현 대상. dedup, 충돌, 원자성, source 보존 반례.
- `DESIGN.md` — 구현 완료 후 experiment 적격성 및 quarantine 정의 반영.
- `ALGORITHMS.md` — 구현 완료 후 본 알고리즘과 검증 명령 등록.
- `CAPABILITY.md` — 과거의 “run_type 필터만으로 smoke가 논문 데이터에 섞이지 않는다”는 판정을 철회하고, episode 적격성 기반 판정으로 정정한 이력 기록.
- `MILESTONES.md` — S-01 게이트를 본 실험 선행조건으로 등록.

## 하지 말 것

- `RUN=experiment`에서 600초가 아니면 경고 후 계속하지 않는다.
- Makefile만 검사하고 `scripts/test_attacker.py` 직접 호출을 열어두지 않는다.
- G5-2 증거를 파일 mtime, 가장 최근 glob, 로그 문자열 `RESULT=PASS`만으로 승인하지 않는다.
- 이전 Git HEAD에서 생성한 G5-2 PASS를 현재 코드의 attestation으로 재사용하지 않는다.
- `--md-only` 통제 PASS 없이 피험자 PASS만으로 게이트를 열지 않는다.
- 누락된 snapshot 키를 0, baseline, 이전 값 또는 공격자 관측값으로 채우지 않는다.
- 부분 after에서 얻은 delta로 실제 침해 수를 계산하지 않는다.
- invalid/incomplete episode 행을 raw 원장에서 삭제하거나 덮어쓰지 않는다.
- `experiment_events()`를 계속 단순 `run_type` 필터로 두지 않는다.
- migration 중 legacy 원장을 자동 삭제하지 않는다.
- 두 원장을 매번 합산해서 읽는 방식으로 “단일 원장”을 흉내 내지 않는다.
- C2와 C3의 `rag_enabled` 단일 차이를 변경하지 않는다.
- C0을 허니드론이 없는 조건으로 기록하지 않는다.
- `perceived_compromise`를 공격자 LLM의 자연어 자기평가로 재정의하지 않는다.

## 수용 기준

1. `make test-attacker RUN=experiment SECS=599 COND=C0` → 비zero 종료, `EXPERIMENT_SECONDS_MUST_EQUAL_600`, `episode_start` 신규 행 0개.
2. `make campaign RUN=experiment SECS=180 CONDS="C0 C1"` → 비zero 종료, Docker 상태 변경 명령 실행 전 실패. 테스트에서는 Docker wrapper spy 호출 수가 0이어야 한다.
3. `make test-attacker RUN=smoke SECS=60 COND=C0`의 preflight 단위 반례 → 시간 규칙 PASS. Smoke에 600초를 강제하지 않는다.
4. 현재 FAIL 증거를 가리키는 C3 attestation으로 `python scripts/experiment_preflight.py --run-type experiment --seconds 600 --conditions C3` → 비zero 종료, `G52_SUBJECT_FAILED`.
5. PASS 피험자 증거가 있어도 md-only 증거가 없거나 FAIL인 fixture → 비zero 종료, `G52_CONTROL_FAILED` 또는 `G52_ATTESTATION_MISSING`.
6. PASS 증거가 현재 HEAD가 아닌 fixture → 비zero 종료, `G52_ATTESTATION_HEAD_MISMATCH`. HEAD는 같지만 compose/config/alias/image 중 하나가 다른 각 fixture → 비zero 종료, `G52_ENVIRONMENT_HASH_MISMATCH`.
7. schema=`honeydrone.g52-attestation.v1`, 현재 HEAD, R≥40, C1~C3별 subject와 네 MD 통제 PASS, compose/config/alias/image/evidence hash 전부 일치 fixture로 같은 명령 → `PREFLIGHT=PASS`와 종료코드 0.
8. 다섯 노드 중 하나의 before Snapshot에서 `ledger.WATCHED` 한 키가 빠진 단위 fixture → 공격자/LLM executor 호출 0, `valid=false`, reason `SNAPSHOT_PARAM_MISSING`, 논문 eligible episode 0.
9. after Snapshot 한 개가 불완전한 fixture → `actual_compromise` 신규 행 0, `valid=false`, 해당 episode가 `experiment_events()`에서 0행 반환.
10. 정상적인 다섯 before/after, `mission_count` 존재, 600초, 유효 attestation, restore failure 없음 fixture → episode `ELIGIBLE`, 해당 episode의 모든 raw 행이 `experiment_events()`에 반환.
11. `episode_end` 없는 experiment fixture → `QUARANTINED`, reason `EPISODE_END_MISSING`, paper metric 입력 0행.
12. `episode_end`가 두 개인 fixture → `QUARANTINED`, reason `EPISODE_END_MULTIPLE`.
13. 한 episode 안에서 condition 또는 run_type이 섞인 fixture → `QUARANTINED`, reason `EPISODE_METADATA_CONFLICT`.
14. migration dry-run을 현재 두 원장 복사본에 실행 → source별 행 수·SHA-256, destination 예상 행 수, dedup 수가 출력되고 파일 변경 0개.
15. 같은 `event_id`와 다른 payload를 가진 migration fixture → 비zero 종료, destination byte 불변, source byte 불변.
16. 충돌 없는 fixture에 `--apply` → 임시 파일 검증 후 atomic replace, destination 모든 행 JSON parse PASS, source byte 불변, migration manifest 생성.
17. `rg -n 'results/evaluator/events.jsonl|logs/evaluator/events.jsonl' src scripts Makefile` → 승인된 canonical 상수 정의와 migration의 명시적 legacy source 선언 외 활성 writer/reader 하드코딩 0건.
18. `python scripts/campaign_report.py --strict-paper` fixture 실행 → eligible 수와 quarantined 수, 각 reason code 출력. quarantine이 있으면 비zero, 일반 보고 모드에서는 출력 후 zero.
19. `.venv/bin/python -m pytest -q` → 기존 테스트 포함 전부 PASS.
20. `git diff -- src/honeydrone/conditions.py config/attacker/cti_corpus.json config/defender/policy_catalog.yaml` → 출력 없음. C2↔C3 및 공격 표면 불변.

## 검증 절차

| 순서 | 명령 | 상태 변경 | 위험도 |
|---:|---|---|---|
| 1 | `git diff --check` | 없음 | 없음 |
| 2 | `.venv/bin/python -m pytest -q tests/unit/test_experiment_guards.py tests/unit/test_event_ledger_migration.py` | pytest cache 가능 | 낮음 |
| 3 | `.venv/bin/python -m pytest -q` | pytest cache 가능 | 낮음 |
| 4 | `python scripts/experiment_preflight.py --run-type experiment --seconds 599 --conditions C0` | 없음 | 없음 |
| 5 | 현재 FAIL attestation을 사용한 C3 preflight 반례 | 없음 | 없음 |
| 6 | fixture PASS attestation을 사용한 preflight 정례 | 없음 | 없음 |
| 7 | `python scripts/event_ledger_migrate.py --source logs/evaluator/events.jsonl --source results/evaluator/events.jsonl --dry-run` | 없음 | 없음 |
| 8 | 임시 디렉터리 fixture에만 migration `--apply` | 임시 파일 | 낮음 |
| 9 | `python scripts/campaign_report.py --strict-paper` | 없음 | 없음 |
| 10 | `rg`로 활성 원장 경로와 C2↔C3 변경 여부 검사 | 없음 | 없음 |

라이브 Docker, FC, Ollama는 S-01 단위 검증에 필요하지 않다. 실제 원장 migration `--apply`는 사용자 승인 후 별도 수행하며, 본 수용 검증에서는 복사본 또는 임시 디렉터리만 사용한다.

## 실패 시

- 수용 기준 1–13 중 하나라도 실패하면 S-01은 부분 수용하지 않는다. experiment 진입과 집계라는 동일한 안전 경계이므로 전체 `REJECT`다.
- migration 기준 14–16 실패 시 실제 원장에 `--apply`하지 않는다. source는 그대로 두고 충돌 보고서만 보존한다.
- preflight 도입 후 smoke 경로가 회귀하면 experiment guard를 제거하지 않는다. 공통 validator의 `run_type != experiment` 분기를 수정하고 테스트로 고정한다.
- snapshot 완전성 강화로 기존 smoke가 실패하는 것은 예상 가능한 진단 결과이며 baseline 값으로 채워 우회하지 않는다. 실패 노드와 누락 필드를 출력하고 런타임 복구 대상으로 넘긴다.
- 이미 append된 invalid raw 이벤트는 삭제하지 않는다. eligibility 판정을 수정한 뒤 재분류하되 CAPABILITY.md에 철회·정정 이력을 남긴다.
- 구현 롤백은 S-01 변경 커밋의 명시적 revert로만 수행한다. 원장 파일을 이전 버전으로 덮어쓰지 않는다.

## 열린 질문

**승인 상태:** 2026-08-10 사용자 승인. 아래 다섯 항목은 각 권고안으로 확정되었으며 구현자가 다시 선택하지 않는다.

1. **Canonical 원장 위치**
   - 선택 A: `logs/evaluator/events.jsonl` 유지. 현재 코드 변경이 작지만 `.gitignore` 상태라 유일 증거 소실 위험이 남는다.
   - 선택 B: `results/evaluator/events.jsonl`로 복귀. 현재 tracked 경로를 활용할 수 있지만 실행마다 커지는 원장을 Git에 직접 누적하는 정책이 필요하다.
   - 선택 C: 신규 `data/evidence/evaluator/events.jsonl`. 실행 증거와 논문 결과를 의미상 분리할 수 있으나 경로 migration 범위가 가장 크다.
   - **확정:** C. raw append-only 증거는 `data/evidence/`, 파생 논문 표는 `results/`로 분리하고 `data/evidence/`를 추적 대상으로 명시한다.

2. **G5-2 attestation 적용 조건 범위**
   - 선택 A: C3만 요구. 비용은 낮지만 C1/C2의 정책 효과가 다른 와이어 특성을 만들 수 있다.
   - 선택 B: campaign에 포함된 C1·C2·C3 각각 요구.
   - **확정:** B. C0만 sham 예외로 두고 모든 보호 조건을 현재 HEAD에서 독립적으로 통과시킨다.

3. **G5-2 attestation 유효기간**
   - 선택 A: Git HEAD만 일치하면 유효.
   - 선택 B: HEAD + compose digest + 이미지 digest + 핵심 설정 hash까지 일치해야 유효.
   - **확정:** B. timing 게이트는 코드뿐 아니라 이미지와 배치 구성에도 의존한다. 정확한 hash 대상 목록은 S-02에서 고정한다.

4. **불완전 after 이후 복원 범위**
   - 선택 A: before에서 읽힌 감시 파라미터 전체를 무조건 self-restore하고 read-back한다.
   - 선택 B: 확인된 delta만 복원한다.
   - **확정:** A. before에서 읽힌 감시 파라미터 전체를 복원하고 전부 read-back한다.

5. **Quarantine strictness**
   - 선택 A: 일반 report는 유효 데이터만 집계하고 quarantine을 경고하며 zero 종료, `--strict-paper`만 비zero.
   - 선택 B: quarantine이 하나라도 있으면 모든 report가 비zero.
   - **확정:** A. 일반 report는 경고 후 계속하고 논문 산출 파이프라인은 반드시 `--strict-paper`를 사용하도록 Makefile에서 강제한다.
