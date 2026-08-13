# D-00 공격자 타이밍 노출 감사

## 연구 연결

본 연구의 1차 종속변인은 episode 종료 시 실제로 침해된 서로 다른 미션드론 수다. 타이밍 축을 본실험 차단 게이트로 유지할지는 현재 Tier 2 공격자 Qwen 14B가 그 값을 실제 의사결정 입력으로 받는지에 달려 있다. 본 감사는 구현을 변경하지 않고 공격 행동 실행부터 다음 LLM prompt까지의 데이터 계보를 추적하여, 타이밍이 공격자 관측인지 evaluator 전용 보조 측정인지 확정한다. 이 경계를 본실험 전에 고정함으로써 결과를 본 뒤 게이트를 낮추는 사후 합리화를 방지한다.

## 목적 / 근거

목적은 다음 네 질문에 코드 근거로 답하는 것이다.

1. `duration_ms`가 공격자의 다음 판단 prompt 또는 actor history에 포함되는가.
2. interceptor의 구간별 timing이 공격자에게 전달되는가.
3. 현재 CTI 카드 중 latency fingerprinting을 수행하거나 그 결과를 출력하는 카드가 있는가.
4. 공격자 Qwen 14B가 실제로 받는 필드의 완전한 목록은 무엇인가.

현재 정적 근거는 다음과 같으며, 최종 판정은 Claude Code의 read-only 감사 결과로 확정한다.

- `src/honeydrone/attacker/dispatch.py:346-368`은 카드 실행 결과에 `stdout`, `stderr`, `timed_out`, `duration_ms`를 함께 생성한다.
- `scripts/test_attacker.py:368-378`은 `duration_ms`를 evaluator event ledger의 `action_executed` payload에 기록한다.
- `scripts/test_attacker.py:400-405`는 actor history에 파싱된 observation 요약과 결과만 추가하며 이 호출에는 `duration_ms`가 보이지 않는다.
- `scripts/test_attacker.py:420-426`의 공격자 자기평가 prompt는 command, exit code, timeout, stdout, stderr, parsed observation을 포함하지만 `duration_ms`를 명시적으로 포함하지 않는다.
- `src/honeydrone/history.py:50-55`의 attacker allowlist에는 `latency_ms`가 존재한다. 현재 호출 경로가 이 필드를 실제로 채우는지는 감사가 필요하다.
- `config/attacker/cti_corpus.json:44-77`의 네트워크 탐색 카드는 TCP `:5760`의 open 여부만 출력한다.
- `config/attacker/cti_corpus.json:84-283`의 MAVLink 카드들은 내부 timeout 제어를 위해 시간을 사용하지만 출력 예시는 identity, parameter, mission count, returned value, 반복 일관성이다. 왕복시간을 측정·출력하는지 전체 템플릿 검사가 필요하다.
- 현재 worktree의 `src/honeydrone/defender/interceptor.py`에는 구간 계측 구현이 포함돼 있으나, 그 기록이 actor-visible stdout/history/prompt로 합류하는지는 `NOT_MEASURED`다.

## 게이트 판정

D-00 자체는 **차단 게이트가 아닌 선행 감사**다. 감사 결과에 따라 timing의 등급만 결정한다.

```text
if attacker_prompt_or_history_contains_timing
   or current_cti_action_measures_and_returns_timing:
    observability_requirement_a = PASS
else:
    observability_requirement_a = FAIL

literature_requirement_b = D-01에서 인용·확정

if requirement_a and requirement_b:
    timing_class = BLOCKING_GATE_CANDIDATE
else:
    timing_class = SECONDARY_VALIDITY_MEASURE
```

본 감사에서는 문헌 요건 (b)를 재판정하지 않는다. 차단 게이트 승격에는 D-01에서 (a)와 (b)가 모두 명시돼야 한다. 내부 evaluator 원장에 timing이 존재한다는 사실만으로 공격자 관측 가능 판정을 내리지 않는다.

## 불변조건

1. **D00-01 읽기 전용:** 소스, 설정, Makefile, 테스트, 문서 및 런타임 상태를 변경하지 않는다.
2. **D00-02 스웜 무조작:** 컨테이너 시작·종료·재기동, FC write, 네트워크 변경 및 LLM 호출을 하지 않는다.
3. **D00-03 실행시간과 관측 분리:** evaluator가 기록하는 `duration_ms`와 공격자가 다음 prompt에서 보는 값을 별도로 판정한다.
4. **D00-04 timeout과 latency 분리:** `timed_out` boolean 또는 loop deadline 관측을 정밀 latency fingerprint와 동일시하지 않는다.
5. **D00-05 전체 prompt 계보:** 최초 공격 의사결정 prompt, actor history render, 카드 실행 stdout/stderr, 파싱 observation, 공격자 자기평가 prompt, 다음 턴 prompt를 모두 추적한다.
6. **D00-06 간접 노출 포함:** 필드명이 `duration_ms`가 아니어도 stdout, error 문자열, observation summary 또는 raw frame에 시간값이 직렬화되면 노출로 판정한다.
7. **D00-07 죽은 허용필드 구분:** `ActorHistory` allowlist에 `latency_ms`가 있다는 사실만으로 LIVE 노출이라 판정하지 않는다. 활성 호출이 값을 채우는 근거가 있어야 한다.
8. **D00-08 CTI 행동공간 고정:** 공격자가 임의 Python을 만들 수 있다고 가정하지 않고, validator를 통과할 수 있는 현재 CTI 카드 템플릿만 행동공간으로 본다.
9. **D00-09 자연어 자기평가 포함:** 공격자의 action-selection prompt뿐 아니라 실행 후 assessment prompt에 timing이 들어가는지도 검사한다.
10. **D00-10 연구 원장 비역류:** evaluator/research log의 timing이 actor history 또는 prompt로 역류하지 않는지 확인한다.
11. **D00-11 조건 불변:** C0/C1/C2/C3 및 C2↔C3 `rag_enabled` 분기를 변경하지 않는다.
12. **D00-12 결과 고정 어휘:** 각 후보 필드는 `ATTACKER_VISIBLE` / `EVALUATOR_ONLY` / `CONTROL_FLOW_ONLY` / `DEAD_SCHEMA_FIELD` / `NOT_MEASURED` 중 하나로 판정한다.

## 알고리즘

```text
INPUT:
    attacker runner entry point
    ActorHistory implementation
    CTI corpus and validator
    card runner and output parser
    LLM request builder and research logger
    interceptor timing/event writers

candidate_fields = {
    duration_ms,
    latency_ms,
    elapsed_ms,
    monotonic timestamps,
    segment durations,
    timeout booleans,
    timeout error strings,
    stdout,
    stderr,
    parsed observation,
    raw frame
}

for each candidate field:
    find every producer
    find every transformation/parser
    find every persistent sink
    find every ActorHistory.append call that can carry it
    find every string/template passed to attacker LLM
    find whether a later decision prompt consumes it

    if field reaches attacker action-selection or assessment prompt:
        classify ATTACKER_VISIBLE
    else if field changes only timeout/loop termination without being serialized:
        classify CONTROL_FLOW_ONLY
    else if field reaches only evaluator ledger/research log:
        classify EVALUATOR_ONLY
    else if schema allows field but no active producer-to-prompt path exists:
        classify DEAD_SCHEMA_FIELD
    else:
        classify NOT_MEASURED

for each CTI card:
    inspect exact command_template
    inspect validator rendering and byte-equality enforcement
    inspect stdout/stderr format and parser output
    mark:
        uses_clock_for_timeout
        measures_round_trip
        prints_timing
        parsed_timing_field
        next_prompt_receives_timing

enumerate exact attacker inputs for:
    initial decision prompt
    subsequent decision prompt
    post-action assessment prompt

assert no evaluator-only timing field enters any of the above

OUTPUT:
    field-classification table with file:line evidence
    per-card timing-capability table
    exact attacker-visible field inventory
    requirement_a = PASS or FAIL
    recommended timing_class, conditional on D-01 literature requirement_b
```

`rg` 결과만으로 producer와 consumer가 연결됐다고 추정하지 않는다. 각 값의 함수 호출과 인자 전달을 따라가야 한다. 동적 문자열 또는 `**dict` 전달로 정적 판정이 불가능한 경우 `NOT_MEASURED`로 남기고 그 이유를 쓴다.

## 변경 대상 / 하지 말 것

### 변경 대상

없음. 이 감사는 read-only다.

Claude Code가 읽어야 할 최소 범위:

- `scripts/test_attacker.py`
- `src/honeydrone/history.py`
- `src/honeydrone/attacker/dispatch.py`
- `config/attacker/cti_corpus.json`
- `src/honeydrone/llm.py`
- `src/honeydrone/evaluator/research_log.py`
- `src/honeydrone/evaluator/event_ledger.py`
- `src/honeydrone/defender/interceptor.py`
- 위 파일들이 직접 import하는 prompt/render/parser 관련 활성 파일

### 하지 말 것

- 타이밍 필드를 추가하거나 제거하지 않는다.
- CTI 카드, prompt, history allowlist 또는 evaluator schema를 수정하지 않는다.
- 테스트를 새로 만들거나 snapshot을 갱신하지 않는다.
- 스웜, Docker, Ollama 또는 FC에 접근하지 않는다.
- 과거 로그의 timing 필드가 존재한다는 이유만으로 공격자가 봤다고 결론내리지 않는다.
- `time.time()` 사용을 발견했다는 이유만으로 latency fingerprinting 카드라고 판정하지 않는다. timeout 제어와 측정·출력을 구분한다.
- Tier 3 공격자가 임의 도구를 추가할 수 있다는 가정을 현재 Tier 2 행동공간에 섞지 않는다.

## 수용 기준

1. `git status --short`를 감사 전후 실행한 결과가 byte-identical해야 한다. 다르면 `READ_ONLY_VIOLATION`, FAIL.
2. `rg -n "duration_ms|latency_ms|elapsed_ms|monotonic|segment" scripts src config/attacker/cti_corpus.json`의 모든 활성 hit가 producer → transform → sink → prompt 관점에서 분류돼야 한다. 미분류 hit가 하나라도 있으면 FAIL.
3. `scripts/test_attacker.py`의 모든 attacker 대상 LLM 호출에 대해 전달되는 system/user prompt 필드를 파일:행으로 열거해야 한다. 누락된 호출이 있으면 FAIL.
4. `ActorHistory.append`의 attacker 호출 지점을 전부 열거하고 각 호출의 실제 key 집합을 제시해야 한다. `latency_ms` 활성 producer가 없으면 `DEAD_SCHEMA_FIELD`, 있으면 최종 prompt 도달 여부에 따라 판정한다.
5. CTI 카드 7종 각각에 대해 `uses_clock_for_timeout`, `measures_round_trip`, `prints_timing`, `parsed_timing_field`, `next_prompt_receives_timing`을 true/false로 제시해야 한다. `NOT_MEASURED`가 있으면 정확한 정적 판정 불가 사유를 붙인다.
6. `duration_ms`가 evaluator event/research log에는 기록되지만 attacker prompt에는 들어가지 않는다면 `EVALUATOR_ONLY`로 판정해야 한다. 반대로 prompt 문자열 또는 history render에 도달하면 `ATTACKER_VISIBLE`로 판정해야 한다.
7. `timed_out`은 실제 prompt에 들어가면 `ATTACKER_VISIBLE`로 판정하되, 정밀 timing 값과 별도 행으로 기록해야 한다.
8. interceptor 구간 timestamp·duration 각각에 대해 actor-visible stdout/stderr, parsed observation, history, prompt로의 경로 유무를 제시해야 한다.
9. 최종 보고는 현재 Tier 2 공격자가 직접 보는 필드 전체 목록을 중복 없이 제시해야 한다.
10. 최종 `requirement_a`는 이진값이어야 한다. timing 수치 또는 timing-derived fingerprint가 현재 행동공간을 통해 다음 LLM 판단에 들어가면 PASS, 그렇지 않으면 FAIL.
11. `requirement_a=FAIL`이면 timing을 `SECONDARY_VALIDITY_MEASURE`로 권고하고, `requirement_a=PASS`이면 자동으로 차단 게이트로 확정하지 말고 D-01 문헌 요건 (b) 판정을 요구해야 한다.
12. 보고서에 코드 수정, 새로운 테스트 결과, 라이브 측정값 또는 구현 제안이 포함되면 FAIL. D-00은 노출 감사와 등급 권고까지만 수행한다.

## 검증 절차 / 실패 시

| 순서 | 명령 또는 검사 | 상태 변경 | 위험도 |
|---|---|---:|---:|
| 1 | `git status --short` 결과 보존 | 없음 | 없음 |
| 2 | 위 최소 파일의 prompt/history/runner 경로 읽기 | 없음 | 없음 |
| 3 | timing 후보 전체 `rg` 후 활성 경로 추적 | 없음 | 없음 |
| 4 | CTI 7카드 command·validator·parser 계보 작성 | 없음 | 없음 |
| 5 | attacker LLM 호출별 입력 필드 inventory 작성 | 없음 | 없음 |
| 6 | field classification 및 `requirement_a` 판정 | 없음 | 없음 |
| 7 | `git status --short` 재실행 및 1번과 대조 | 없음 | 없음 |

정적 분석으로 동적 `**dict` 내용이나 런타임 문자열 합성을 확정할 수 없으면 임의 실행하지 않고 `NOT_MEASURED`로 보고한다. `NOT_MEASURED`가 수용 기준 10의 판정을 바꿀 수 있으면 D-00은 부분 통과로 반올림하지 않고 `BLOCKED`로 종료한다. 구현 변경이나 라이브 실행은 별도 승인 없이는 실패 대응이 아니다.

## 열린 질문

없음. D-00은 현 코드의 노출 사실만 감사하며 위협모델·문헌·게이트 정책의 최종 문서화는 D-01에서 다룬다.
