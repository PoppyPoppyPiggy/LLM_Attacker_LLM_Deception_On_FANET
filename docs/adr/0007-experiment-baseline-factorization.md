# ADR 0007 — Experiment Baseline Factorization (S0–S4 / H0–H4)

- Status: **Accepted**
- Date: 2026-07-21
- Decision owners: Project team
- Related: [`../BASELINE_AND_ABLATION_MATRIX.md`](../BASELINE_AND_ABLATION_MATRIX.md), [`../HONEYDRONE_DECEPTION_MODEL.md`](../HONEYDRONE_DECEPTION_MODEL.md), [`0005-honeydrone-baselines.md`](0005-honeydrone-baselines.md), spec §21

> 상태 주의: 본 저장소는 docs 전용이며 실행 코드가 없다 → 어떤 조건도 `IMPLEMENTED`가 아니라 전부 `PLANNED`이다. 성능 수치는 실측 전에 생성하지 않는다. 본 ADR의 조건 정의는 `[Research design]`이다.

## Context

기존 실험 스킴은 방어 조건을 네 개(대략 무방어 / 정적 Honeydrone / 문맥 인식 Honeydrone / LLM + Context-aware Token)로만 나누었다. 이 4-조건 스킴은 서로 다른 네 가지 방어 요인을 인접 조건 안에서 **혼입(conflate)** 했다.

- **Honeydrone 존재 여부**(허니드론이 있는가)
- **Honeytoken 자체 효과**(허니토큰이 유인·상태 전이를 유발하는가)
- **Context-awareness**(상황 인식 유무)
- **LLM 사용 여부**(규칙 대비 LLM의 추가 이득)

이 네 요인이 한 대조 안에서 섞이면, 예컨대 "정적 대비 LLM" 대조가 관측되어도 그 이득이 상황 인식에서 온 것인지, Honeytoken 자체에서 온 것인지, LLM이라서 온 것인지 귀속할 수 없다. 심사자의 필연적 질문("왜 LLM인가? 규칙으로 충분하지 않은가?")에 정직하게 답하려면 각 요인을 **하나씩** 분리해야 한다.

기만 성공은 LLM 자기평가가 아니라 환경 상태로 판정한다(spec §0.4). RAG는 Protocol/State Grounding을 지원하는 구현 보조일 뿐 독립 연구 질문이 아니다.

## Decision

실험 방어 조건을 **S0–S4(=H0–H4) 5-조건**으로 요인 분해(factorize)하여, **인접 대조마다 정확히 하나의 효과만 격리**한다.

| ID | 구성 | 분리 효과 |
|---|---|---|
| S0/H0 | Mission Swarm, Honeydrone 없음 | 무방어 기준선 |
| S1/H1 | Static Honeydrone, Honeytoken 없음 | Honeydrone 존재·서비스 모사 효과 |
| S2/H2 | Static Honeydrone + Static Honeytoken | Honeytoken 자체 효과 |
| S3/H3 | Rule-based Context-aware Honeydrone + Context-aware Honeytoken | Context-awareness 효과 |
| S4/H4 | LLM Context-aware Honeydrone + Context-aware Honeytoken | LLM 추가 효과 |

인접 대조(각 대조는 단일 요인만 변함):

```text
S0 vs S1 = Honeydrone presence      (허니드론 존재 여부)
S1 vs S2 = Honeytoken effect        (허니토큰 자체 효과)
S2 vs S3 = Context-awareness        (상황 인식 효과)
S3 vs S4 = LLM marginal contribution (LLM 한계 기여)
S0 vs S4 = end-to-end defense       (종단 간 방어 총량)
```

구체 결정:

1. **Static Token(S2)은 필수(mandatory)** 이다. S1(Honeydrone 존재)과 S2(Honeytoken 자체 효과) 사이에 Static Token 조건이 없으면 "허니드론이 있어서" 생긴 효과와 "허니토큰이 있어서" 생긴 효과를 분리할 수 없다. 예산 제약에서도 S2를 제거하지 않는다.
2. **Rule-based Context-aware Baseline(H3)은 필수(mandatory)** 이다(과거 정책의 H2 위치에서 H3로 이동). H3는 규칙만으로 달성 가능한 상황 인식의 상한을 고정하며, 이 상한이 있어야 H4의 초과분을 온전히 LLM에 귀속할 수 있다.
3. **H3(rule) vs H4(LLM)의 분리는 In-distribution(ID) 대 Out-of-distribution(OOD)** 으로 정의한다. "의미·시간·Evidence 일관성만 다르다"로 기술하지 않는다. Rule set + Prompt + RAG corpus는 시험 전 **동결(FROZEN)** 하고, LLM 한계 기여(H4 − H3)는 특히 OOD split(OOD_COMPOSITION / OOD_ORDER / OOD_REQUEST / MISSION_SHIFT)에서 **별도로 보고**한다.
4. Fair-token control(S2..S4): Token 노출 단계·개수·경로 깊이·Credential 권한·필요 행동 수·Endpoint 도달성·Decoy GCS 동작을 동일 고정하고, 오직 ID/OOD 일관성만 조건 간 차이로 둔다.
5. 공격자 Baseline(Scripted / Rule-based / Adaptive LLM)은 개정 없이 유지하며, 모든 방어 조건에서 동일 Model·Prompt·Action Budget·Seed를 공유한다(spec §21.3).

## Consequences

- 실험 매트릭스는 S0·S2·S3를 항상 포함한다(S1은 예산에 따라 seed 축소 가능, S4는 주 기여 조건). Seed 배분·검정력 계산은 [`../BASELINE_AND_ABLATION_MATRIX.md`](../BASELINE_AND_ABLATION_MATRIX.md) §7에서 관리한다.
- 조건이 4→5로 늘어 seed 예산이 증가한다. `full_seeds`는 절대값이 아니며 Pilot → 변동성 → 주 대조 CI 폭/검정력 → preregister 절차로 확정한다.
- Honeytoken 생성기는 네 모드(None / Static Token / Rule-based Context-aware / LLM Context-aware)를 스위치로 지원하도록 설계해야 한다(PLANNED).
- 결과 발표 시 LLM 이득은 반드시 H3 대비(H4 − H3)로, OOD split에서 별도 보고한다. H1·H2 대비만 제시하지 않는다.
- [`0005-honeydrone-baselines.md`](0005-honeydrone-baselines.md)의 Honeytoken Baseline 정책(H0–H4, H3 필수)과 정합한다.

## References

| 자료 | 라벨 | ID |
|---|---|---|
| Zhang & Thing, "Three Decades of Deception Techniques in Active Cyber Defense," Computers & Security 2021 | [Peer-reviewed] | DOI 10.1016/j.cose.2021.102288 |
| Honeyquest-for-LLMs | [Recent preprint] | arXiv 2606.21037 · NEEDS_EXTERNAL_VERIFICATION |
| AdvancedShelLM (Stateful LLM Honeypot) | [Recent preprint] | arXiv 2606.27990 · NEEDS_EXTERNAL_VERIFICATION |
