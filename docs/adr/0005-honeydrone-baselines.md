# ADR 0005 — Honeydrone Deception Baselines (Static / Rule-based / LLM)

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: Honeydrone deception method design
- Related: [`../HONEYDRONE_DECEPTION_MODEL.md`](../HONEYDRONE_DECEPTION_MODEL.md) §I, [`../BASELINE_AND_ABLATION_MATRIX.md`](../BASELINE_AND_ABLATION_MATRIX.md), [`0007-experiment-baseline-factorization.md`](0007-experiment-baseline-factorization.md), spec §16, §21

> 상태 주의: Repo는 docs 전용이며 코드가 없다 → 어떤 Baseline도 IMPLEMENTED가 아니다. 본 ADR이 규정하는 모든 Baseline은 **PLANNED**이다. 성능 수치는 실측 전에 생성하지 않는다.

## Context

프로젝트의 핵심 기여는 **Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation Framework**이다([`../HONEYDRONE_DECEPTION_MODEL.md`](../HONEYDRONE_DECEPTION_MODEL.md)). 심사자는 필연적으로 **"왜 LLM인가? 규칙 기반으로 충분하지 않은가?"** 를 묻는다. 이 질문에 답하려면 LLM의 **marginal contribution**을 규칙 기반 상황 인식과 분리해 측정해야 한다.

FANET 방어 조건은 S0–S4(=H0–H4) 5-조건으로 요인 분해되며([`0007-experiment-baseline-factorization.md`](0007-experiment-baseline-factorization.md)), Honeytoken 생성 방식은 네 축으로 갈린다: None(H0), Static Token(S2/H2), Rule-based Context-aware(S3/H3), LLM Context-aware(S4/H4). 본 ADR은 이 Honeytoken Baseline들을 Deception Baseline으로 정식화하고, 특히 **Rule-based Context-aware(H3)** 의 필수성을 결정으로 확정한다.

기만 성공은 LLM 자기평가가 아니라 환경 상태로 판정한다(spec §0-4). 주 성공 조건은 `token_activated ∧ attacker_plan_target=decoy_path ∧ decoy_mission_changed ∧ real_mission_unchanged`이다(모델 문서 §H). RAG는 이 비교에서 Protocol/State Grounding을 **지원**하는 구현 보조일 뿐 독립 연구질문이 아니다.

## Options considered

| Baseline | Token 상황 인식 | LLM 사용 | 격리하는 질문 | 정책 | 상태 |
|---|---|---|---|---|---|
| H0 None | 없음 (Token 미제공) | 아니오 | Honeydrone 존재 자체의 효과 | 대조군 | PLANNED |
| H1 Static Honeydrone (Token 없음) | 없음 (Token 미제공) | 아니오 | "Honeydrone 존재"의 효과(서비스 모사) | 예산 제약 시 Seed 축소 가능 | PLANNED |
| H2 Static Token | 없음 (고정 문구) | 아니오 | "Honeytoken 자체" 효과(상태 무관 Token 하한) | **필수, 절대 제거 금지** | PLANNED |
| H3 Rule-based Context-aware | 규칙 기반 | 아니오 | "규칙만으로 가능한 상황 인식" 상한 | **필수, 절대 제거 금지** | PLANNED |
| H4 LLM Context-aware | LLM 기반 | 예 (off-board) | LLM의 순수 marginal contribution (OOD 일반화) | 주 실험 | PLANNED |

각 Baseline은 §D(모델 문서)의 공정 비교 통제를 따른다: Token 노출 단계·개수·경로 깊이·Credential 권한·필요 Action 수·Endpoint 도달성·Decoy GCS 동작을 **동일**하게 고정하고, 오직 의미·시간·사전 Evidence 일관성만 조건 간 차이로 둔다. 공격자 Model·Prompt·Action Budget·Seed는 모든 조건에서 동일하다(spec §21.3).

## Decision

**Honeytoken Baseline(None / Static Token / Rule-based Context-aware / LLM Context-aware)을 모두 운용하되, Static Token(H2)과 Rule-based Context-aware(H3)를 필수(mandatory) Baseline으로 고정한다.** 구체적으로:

1. **H2·H3는 어떤 예산 제약에서도 제거하지 않는다.** 예산이 부족하면 H1(Static Honeydrone, Token 없음)의 Seed 수를 먼저 줄인다. H2·H3 Seed는 유지한다.
2. **LLM 기여 = H4 − H3** 으로 정의한다. H4와 H1·H2의 차이는 "상황 인식 유무"와 "LLM 유무"가 뒤섞이지만, H4와 H3의 차이는 **상황 인식(규칙 기반)을 동일하게 통제한 상태에서 LLM만 남긴 순수 기여**이다. 이 기여는 특히 Out-of-distribution(OOD) split에서 측정한다.
3. 비교 지표는 환경 상태 기반으로 한다: Validated Diversion 성립률(§H Boolean), Plan Diversion Rate(spec §22.2 \(PDivR\)), Token Activation Rate(\(TokAR\)), Validator Pass Rate(Protocol/Temporal Validator), novel request 적응력, mission-context 변화 대응. 자연어 "seems real"은 주 기준이 아니다.

### Why the Rule-based (H3) baseline is mandatory

- **LLM의 marginal contribution 격리(H4 − H3):** H3가 없으면 H4의 이득이 "상황 인식 자체"에서 온 것인지 "LLM이라서"에서 온 것인지 구분 불가능하다. H3는 규칙만으로 달성 가능한 상황 인식의 상한을 고정하여, 초과분(H4 − H3)을 온전히 LLM에 귀속시킨다.
- **ID vs OOD 로 분리:** H3(rule)와 H4(LLM)의 결정적 차이는 In-distribution(ID) 대 Out-of-distribution(OOD) 일반화이다. Rule set + Prompt + RAG corpus를 시험 전 동결(FROZEN)한 뒤, LLM 한계 기여(H4 − H3)를 OOD split(OOD_COMPOSITION / OOD_ORDER / OOD_REQUEST / MISSION_SHIFT)에서 **별도로 보고**한다.
- **"왜 LLM인가" 심사 질문 선제 대응:** H3 대비 H4의 유의한 개선(특히 OOD 신규 요청 적응, mission-context 변화 대응)이 있어야 LLM 채택이 정당화된다. 개선이 미미하면 그 자체가 정직한 발견이며, H3는 이 결론을 뒷받침하는 근거가 된다.
- **비용·재현성:** H3는 결정론적이라 재현이 쉽고, off-board LLM 추론 비용 없이 상황 인식 상한을 제공한다(on-board LLM을 가정하지 않는다).

## Consequences

- 실험 매트릭스는 최소 H0/H2/H3/H4를 항상 포함한다(H1은 예산에 따라 축소 가능). 세부 Seed 배분은 [`../BASELINE_AND_ABLATION_MATRIX.md`](../BASELINE_AND_ABLATION_MATRIX.md) §7(PLANNED)에서 관리한다.
- Honeytoken 생성기는 네 모드(None / Static Token / Rule-based Context-aware / LLM Context-aware)를 스위치로 지원하도록 설계해야 한다(spec §23 `honeydrone/token_generator.py`, PLANNED).
- 모든 Baseline은 동일 Verifier(spec §23 `verifier/`)로 판정하여 조건 간 판정 일관성을 확보한다.
- 결과 발표 시 LLM 이득은 반드시 H3 대비(H4 − H3)로 OOD split에서 보고하며, H1·H2 대비만 제시하지 않는다.

## References

| 자료 | 라벨 | ID |
|---|---|---|
| Zhang & Thing, "Three Decades of Deception Techniques in Active Cyber Defense," Computers & Security 2021 | [Peer-reviewed] | DOI 10.1016/j.cose.2021.102288 |
| Honeyquest-for-LLMs | [Recent preprint] | arXiv 2606.21037 · NEEDS_EXTERNAL_VERIFICATION |
| AdvancedShelLM (Stateful LLM Honeypot) | [Recent preprint] | arXiv 2606.27990 · NEEDS_EXTERNAL_VERIFICATION |
