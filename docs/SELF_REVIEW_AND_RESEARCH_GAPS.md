# SELF_REVIEW_AND_RESEARCH_GAPS.md — 자기검토 및 연구 Gap 분석

- 작성일: 2026-07-21
- 대상: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) v2.1 기반 연구
- 목적: 심사자 관점의 자기비판, 선행연구 대비 위치, 과장 방지, 구현 전 Blocker, Go/No-Go 게이트 정리

> **현 상태 (Status 라벨):** 저장소는 문서 전용이며 코드가 없다 → 구현된 것 없음(**IMPLEMENTED 없음**).
> WSL2 Host에 `mac80211_hwsim` 부재 → FANET(Track C)은 C1 Host 원격조치 전까지 **차단(NEEDS_VERIFICATION / PLANNED)**, 이것이 최상위 Blocker.
> 상류 DVD는 아직 Clone되지 않음(핀 `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`).
> 주 기여 = **Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation Framework**; 그 외 모든 것은 평가 환경 / 구현 수단이다.

> **증거유형 라벨:** [Peer-reviewed] [Recent preprint] [Official doc] [Repo evidence] [Research design].
> **레퍼런스 규칙:** DOI/arXiv ID/발표처/수치를 지어내지 않는다. 현재 참조는 전부 검증됨 — 동료심사 문헌은 확정 DOI+[Peer-reviewed], preprint는 유효 arXiv ID이나 **동료심사 아님**이므로 [Recent preprint]로 유지하고 설계 동기로만 인용한다.

---

## 1. 현재 연구의 가장 강한 점

1. **행동 기반(state-grounded) 평가 설계** — 공격 성공·기만 성공을 LLM의 자연어 자기평가가 아니라 환경 상태(Mission Opaque ID / Hash 변화, Token 상태 전이)로 판정한다. [Research design][Repo evidence: Spec §0, §16, §20] "진짜 드론 같다"는 언어적 응답을 주 성공조건에서 명시적으로 배제한 점이 방법론적 강점이다.

2. **Cross-layer 인과사슬의 명시화** — Attack Surface → Evidence/World Model → Target 적응 → Honeytoken 유인 → Plan Diversion → Mission Drone 침해 감소 → FANET 연결성/PDR → Swarm Mission Survivability까지 단일 인과 경로로 연결하고, 각 단계마다 측정 지표(ECA, TokAR, PDivR, MCR, ΔT_M, ΔS, R_mission)를 배정했다. [Research design][Repo evidence: Spec §1.2, §22]

3. **효과 분리(confound control) 설계 내재화** — Honeydrone이 정상 Mission Traffic의 필수 Relay가 되지 않도록 강제(OLSR Willingness 0, IP Forwarding off)하여 "추가 Relay로 연결성이 좋아진 효과"와 "기만 효과"를 분리한다. 또한 Surface Parity(L0)로 노출 표면을 동등화한다. [Research design][Repo evidence: Spec §7.2, §14.2]

4. **재현성 지향 통제** — 동일 Model/Prompt/Action Budget/Seed를 모든 방어 조건에 고정, `episode_id`로 공격·패킷·상태·네트워크 로그를 결합, 상류 DVD를 특정 commit으로 핀. [Research design][Repo evidence: Spec §0-7, §21.3; REPO_AUDIT §2].

5. **LLM 권한의 명시적 축소** — LLM은 등록된 MCP 원자 행동만 선택하고 Packet/Shell/URL을 생성하지 않으며, Honeydrone도 실제 SITL을 유지해 Protocol Fidelity를 확보한다. 이는 재현성과 안전성을 동시에 높인다. [Research design][Repo evidence: Spec §9.2, §12, §5.2]

6. **단계적 Baseline 사다리** — 미시 microbenchmark **T0–T4**와 FANET 방어 조건 **S0–S4**(S0 none, S1 static/no-token, S2 static+static-token, S3 rule-based context-aware [필수], S4 LLM context-aware), 공격자 3종(Scripted/Rule-based/Adaptive LLM)을 갖춰 "LLM이 왜 필요한가"를 상위 baseline(S3 rule)과의 차이로 답할 수 있는 구조. [Research design][Repo evidence: Spec §21]

---

## 2. 현재 연구의 가장 위험한 점

1. **구현이 0이다.** 저장소는 문서 전용, IMPLEMENTED 항목 없음. 모든 주장은 현재 **PLANNED / Research design** 단계다. [Repo evidence: REPO_AUDIT §1, §8]

2. **FANET 계층이 Host 제약으로 차단.** `mac80211_hwsim` 부재로 Containernet/Mininet-WiFi 802.11 에뮬레이션(Track C: C2/C3)이 불가. 이것이 최상위 기술 Blocker이며 커널/Host 원격조치 없이는 "FANET"이라는 표현 자체가 근거를 잃는다. [Repo evidence: REPO_AUDIT §7 [confirmed], ADR-0001]

3. **상류 DVD 미확보.** Native/Instrumented Surface, 고정 의존성(container_name, 고정 IP, UART socket, SYSID/INSTANCE)이 실제 Clone 전에는 전부 **NEEDS_VERIFICATION**. Host의 캐시 이미지는 재현 가능한 소스 대체물이 아니다. [Repo evidence: REPO_AUDIT §2, §5]

4. **Verifier 정의 미확정.** Mission Compromise, Token Activation, Plan Diversion, Network 재경로를 판정할 Environment Verifier의 정확한 구현/신뢰성이 아직 없다 — 그런데 모든 결과의 기준점이다. [Research design][Repo evidence: Spec §9.1, §20; Def-of-Done 10]

5. **단일 Topology.** 주 실험이 §7의 한 인접 그래프에 묶여 있어 일반화 근거가 약하다. Mobility(Dynamic FANET)는 아직 범위 밖. [Research design]

6. **Utility 가중치가 휴리스틱.** §13.2의 초기 가중치는 최적화된 값이 아니라 설계자가 정한 값이다. 감도분석 없이는 결론이 가중치 선택에 취약. [Research design]

7. **Preprint는 동료심사가 아니다.** Spec §2.1의 preprint(Excalibur, ZERO-APT, CHECKMATE, Honeyquest-for-LLMs, AdvancedShelLM 등)의 arXiv ID는 이제 **유효한 것으로 확인**되었으나, **유효 식별자 ≠ 동료심사**다. 이들은 **설계 동기(design motivation)** 로만 인용하고, 핵심 타당성은 동료심사 문헌(TIFS·RAID·RESS·Ad Hoc Networks·C&S) + 공식 프로토콜 문서에 둔다. [Recent preprint]

---

## 3. 선행연구별 제공 기능

> 식별자를 새로 만들지 않는다. 동료심사 문헌은 확정 DOI를 부여하고 [Peer-reviewed]로 표기한다.
> Preprint는 유효 arXiv ID를 갖되 **동료심사가 아니므로** [Recent preprint]로 유지하고 설계 동기로만 쓴다.

| Work | 제공하는 것(우리가 차용/참조하는 기능) | 증거유형 |
|---|---|---|
| Bekmezci et al., FANET Survey (DOI 10.1016/j.adhoc.2012.12.004, 2013) | UAV 간 Ad Hoc·다중 홉 통신의 정의와 "무엇이 FANET인가" 기준 | [Peer-reviewed] |
| Zhang & Thing, Deception Survey (DOI 10.1016/j.cose.2021.102288, 2021) | Honeypot·Honeytoken·MTD 분류, 다층 기만 taxonomy | [Peer-reviewed] |
| Liu et al., Multistate UAV Swarm Resilience (RESS vol.241 art.109606, DOI 10.1016/j.ress.2023.109606, **2024**) | 정보교환·연결성·임무 기능 기반 생존성 관점 | [Peer-reviewed] |
| Bai et al., UAV Swarm Resilience (RESS vol.193 art.106602, DOI 10.1016/j.ress.2019.106602, 2020) | 다상태(multistate) 스웜 생존성·신뢰성 모델 | [Peer-reviewed] |
| Wang et al., Collaborative Honeypot Defense in UAV Networks (IEEE TIFS vol.19 pp.1963–1978, DOI 10.1109/TIFS.2023.3318942, 2024) | UAV 네트워크에 Honeypot 방어 도입 | [Peer-reviewed] |
| Kahlhofer et al., Honeyquest (RAID 2024 pp.317–336, DOI 10.1145/3678890.3678897) | Recognition–Action Gap, 행동 중심 기만 평가 | [Peer-reviewed] |
| Excalibur (arXiv 2602.17622) | LLM 공격계획: Horizon / Evidence Confidence / Context Load / Historical Success 요소 | [Recent preprint] 유효 ID, 동료심사 아님 |
| ZERO-APT (arXiv 2606.05567) | Hard-constrained Action Library + 실행 검증 | [Recent preprint] 유효 ID, 동료심사 아님 |
| CHECKMATE (arXiv 2512.11143) | Planner–Executor–Perceptor 분리 아키텍처 | [Recent preprint] 유효 ID, 동료심사 아님 |
| Honeyquest for LLMs (arXiv 2606.21037) | LLM 대상 행동 중심 기만 평가 확장 | [Recent preprint] 유효 ID, 동료심사 아님 |
| AdvancedShelLM (arXiv 2606.27990) | Stateful LLM Honeypot: 영구 상태·응답 일관성 | [Recent preprint] 유효 ID, 동료심사 아님 |
| Honeyval / ShellGames / SBASH / LLMHoney (arXiv 2605.29963 / 2606.17986 / 2510.21459 / 2509.01463) | LLM 기반 서비스 에뮬레이션·검증 프레임 | [Recent preprint] 유효 ID, 동료심사 아님 |
| AgentCyberRange (arXiv 2606.14295) | LLM Agent용 사이버 레인지/평가 환경 | [Recent preprint] 유효 ID, 동료심사 아님 |
| DVD (Damn Vulnerable Drone), commit d757a31… | ArduPilot SITL·Companion·MAVLink·GCS 취약 UAV 공격 표면(구현 수단) | [Official doc][Repo evidence] |
| Mininet-WiFi / Containernet / wmediumd / OLSR | 802.11 Ad Hoc·다중 홉 라우팅 에뮬레이션(구현 수단) | [Official doc] |

---

## 4. 선행연구별 부족 기능(우리가 메우려는 지점)

- **LLM Honeypot 계열(AdvancedShelLM, Honeyval, ShellGames, SBASH, LLMHoney):** 주로 Shell/Web 서비스 에뮬레이션에 집중, **UAV/MAVLink·FANET 다중 홉·임무 생존성**과 연결되지 않음. Honeytoken을 공격 단계에 맞춰 점진 노출하고 그 효과를 임무 지표로 잇는 설계 부재. [Recent preprint] 유효 ID, 동료심사 아님
- **LLM 공격 계획 계열(Excalibur, ZERO-APT, CHECKMATE):** 공격자 측 계획/제약은 다루나, **동일 환경에서 상황인식 기만과의 상호작용**과 **환경상태 기반 성공판정**을 함께 두지 않음. [Recent preprint] 유효 ID, 동료심사 아님
- **행동기반 기만평가(Honeyquest 계열 — RAID판 [Peer-reviewed], LLM판 preprint):** Recognition–Action Gap 개념은 제공하나 **UAV 임무 맥락의 Plan Diversion / Mission Survivability**로 확장되지 않음.
- **UAV Honeypot(Wang et al., TIFS 2024):** UAV 네트워크 Honeypot 방어는 제시하나 **Stateful LLM + Context-aware Honeytoken + Cross-layer 임무 지표**를 통합하지 않음. [Peer-reviewed]
- **UAV Swarm Resilience(Liu et al. RESS 2024, Bai et al. RESS 2020):** 생존성 관점은 주나 **능동적 사이버 기만**을 생존성 향상 수단으로 연결하지 않음. [Peer-reviewed]
- **DVD:** 취약 공격 표면과 시나리오는 제공하나 **다중 UAV·FANET·지능형 공격자·기만 평가**는 범위 밖(구현 수단일 뿐). [Official doc]

### 4.1 핵심 동기 — Honeyquest-for-LLMs TENSION (측정 대상의 재정의)

**긴장(Tension):** Honeyquest 계열은 인간 관찰자에게서 Recognition–Action Gap(함정을 인지하고도 상호작용하는 주의-분산 효과)을 보였다. 그러나 **LLM이 함정(Honeytoken)을 건드린다는 사실 자체가, 인간에서 관찰된 주의-분산 효과를 보장하지 않는다.** 단순한 Token 접근(access)은 기만 성공이 아니다. 따라서 본 연구는 이를 **약점이 아니라 핵심 동기**로 삼아, 측정 대상을 다음으로 재정의한다:

1. **행동(Behavior):** LLM 공격자의 계획이 실제로 Decoy 경로로 전환(Plan Diversion)되는지 — Token 접근이 아니라 후속 행동열의 변화로 판정.
2. **예산(Bounded budget):** 고정 Action Budget 하에서 Decoy에 소비된 예산 비율과 **bounded-budget compromise**(제한 예산 내 실제 침해 달성 여부)의 감소.
3. **임무 결과(Mission outcome):** 실제 Mission-target 행동의 **감소**(MCR·ΔT_M·R_mission)로 계량 — 즉 "Token을 만졌다"가 아니라 "실제 임무 침해가 줄었다"를 성공 조건으로 삼는다.

이 재정의는 기만 성공을 **환경 상태 전이 + 행동/예산/임무 지표**로만 판정하며, LLM의 Token 접근을 성공으로 오인하지 않도록 한다. [Research design][Repo evidence: Spec §16, §20, §22]

---

## 5. 우리 Testbed가 메우는 연결 Gap (Cross-layer)

핵심 공백은 개별 요소가 아니라 **4개 계층을 하나의 인과·측정 사슬로 잇는 것**이다. 어느 선행연구도 아래 4개를 동시에 닫지 않는다(단, 이는 체계적 문헌조사로 확정해야 함 — 3절 라벨 참조).

```text
[Attack Surface]              [Evidence-based Attacker]        [Context-aware Honeytoken]      [Mission Survivability]
DVD Native/V1 표면      →     Evidence Store · World Model  →  단계추정 기반 점진 노출      →   MCR·ΔT_M·PDR·GCS Reach·ΔS
(MAVLink·Gateway·Artifact)    Utility 기반 Target 적응          Decoy GCS State Sync            Swarm R_mission
```

- **Attack Surface ↔ Evidence-based Attacker:** 실제 취약 표면에서 수집한 관측이 곧 Evidence가 되어 Node Value/Success/Suspicion을 갱신 → 공격이 임의 스크립트가 아니라 증거 조건적으로 진행. [Research design][Repo evidence: Spec §8, §10, §13]
- **Evidence-based Attacker ↔ Context-aware Honeytoken:** 공격 단계(§15.1) 추정과 상태 일관성 조건이 충족될 때만 Token 노출 → 기만이 공격자 상태에 반응. [Research design][Repo evidence: Spec §14, §15]
- **Context-aware Honeytoken ↔ Mission Survivability:** Token 활성화·Plan Diversion이 공격 예산을 Decoy 경로로 소비시켜 실제 Mission Drone 침해를 줄이고, 이를 R_mission/MCR/ΔT_M으로 계량. [Research design][Repo evidence: Spec §16, §17, §20, §22]
- **닫힌 루프의 검증 가능성:** 모든 전이가 Environment Verifier의 상태 판정과 `episode_id` 로그 결합으로 추적 가능. [Research design][Repo evidence: Spec §19]

---

## 6. 과장하면 안 되는 주장 (Reframe 규칙)

| 하면 안 되는 주장 | 허용되는 재표현 |
|---|---|
| "최초의 FANET Honeydrone" | (체계적 문헌조사 전에는 최초성 주장 금지) "UAV FANET 맥락에서 Honeytoken-guided Stateful LLM Honeydrone과 Cross-layer 평가를 결합한 설계" — 최초성은 systematic search 필요 [Research design] |
| "LLM을 드론에 탑재해 방어한다" | "LLM은 **Off-board / Edge-assisted**로만 동작하며 On-board 탑재·에너지는 범위 밖" [Repo evidence: Q7 대응] |
| "생존성이 X% 향상된다" | 실측 전 수치 금지. "S0 대비 ΔS·ΔT_M·MCR 감소를 측정하여 방향성을 검증" [Repo evidence: CLAUDE.md 하드룰] |
| "이 결과는 일반적으로 성립한다" | "단일 Topology(T-A) 결과이며 T-B/T-C robustness와 mobility는 future work" [Research design] |
| "Utility 가중치가 최적이다" | "가중치는 **휴리스틱**이며 감도분석으로 결론의 강건성을 확인" [Research design] |
| "Docker 컨테이너 다중 = FANET" | "Companion을 Wi-Fi Station으로 올리고 wmediumd 인접성·OLSR 다중 홉이 성립할 때만 **Quasi-static Multi-hop FANET**" [Repo evidence: Spec §4.1] |
| "우리가 만든 API가 곧 취약점을 증명" | "DVD Native 표면 매핑 + 통제된 잔여 취약점을 가진 Instrumented Wrapper이며 Native(T0)와 대응" [Repo evidence: Q2 대응] |
| "기만 성공 = 공격자가 진짜라고 답함" | "기만 성공은 **환경 상태 전이(Validated/Deep Diversion)**로만 판정" [Repo evidence: Spec §16] |

---

## 7. 심사자가 제기할 가능성이 높은 질문

Q1. 왜 굳이 LLM인가? Rule-based로 충분하지 않은가?
Q2. 연구자가 공격이 쉽도록 가짜 API를 만든 것 아닌가?
Q3. Docker Bridge인데 FANET이라 부를 수 있나?
Q4. 공격자 Utility 가중치가 임의적이지 않은가?
Q5. Honeytoken이 원래 노출되기 쉬워서 유리해 보이는 것 아닌가?
Q6. 생존성 향상은 기만이 아니라 격리(containment) 정책 덕분 아닌가?
Q7. LLM이 실제 드론에 탑재되는가?
Q8. 하나의 Topology 결과를 일반화할 수 있나?
(부가) 상류 미확보·FANET 차단 상태에서 결과의 신뢰성은?

---

## 8. 각 질문에 필요한 실험/문서 근거

| 질문 | 필요한 실험 | 필요한 문서/로그 근거 |
|---|---|---|
| Q1 | **S3(Rule-based context-aware) vs S4(LLM context-aware)** 조건 비교; **In-Distribution(ID) vs Out-of-Distribution(OOD)** 분할(novel-request·mission-context 변화는 OOD) | ID/OOD별 Validator pass rate, Plan Diversion 비교, semantic/temporal consistency 로그 |
| Q2 | T0(Native) vs T1(Hardened) baseline; native↔wrapper 대응 검증 | DVD Native Mapping 표, Instrumented Wrapper 명세, 잔여 취약점 통제 기록 |
| Q3 | wmediumd 인접성·OLSR 다중 홉 bring-up, 비인접 직접통신 차단 확인 | Packet capture, OLSR routing table, Def-of-Done 4·5 |
| Q4 | 고정 가중치 실험 + weight sensitivity 분석; Rule-based attacker와 비교 | §13.2 가중치 명시, 감도분석 결과표, 동일 attacker 로그 |
| Q5 | 노출 stage/count/depth·표면 동등화 하에 context-consistency만 변화 | L0 Surface Parity 체크, 동일 seed/link 로그 |
| Q6 | Pre-containment(주) vs Post-containment(보조) 분해; 동일 격리정책 고정 | MCR 감소가 격리 전 시점에서 발생하는지 timeline 로그 |
| Q7 | latency/token/CPU 측정; on-board 에너지는 명시적 범위 밖 선언 | 성능 측정 CSV, 범위 선언 문서 |
| Q8 | T-A(주) + T-B/T-C(robustness); mobility future work | 다중 Topology 결과, 일반화 한계 명시 |

### 예상 심사 질문 및 대응

**Q1. 왜 LLM이 필요한가?**
→ 상위 baseline인 **S3 Rule-based Context-aware**(필수 baseline)를 두고 **S4 LLM Context-aware**와 직접 비교한다. 특히 **In-Distribution(ID)** 와 **Out-of-Distribution(OOD)** 로 평가를 분할한다: ID(규칙 커버리지 내부)에서는 S3와 S4가 유사할 수 있으나, OOD에서 LLM의 필요성이 드러난다. LLM의 필요성은 (a) **OOD novel-request adaptation**(규칙에 없던 요청·순서에 대한 응답), (b) **mission-context change**에 대한 반응, (c) **semantic/temporal consistency** 유지, (d) **ID/OOD별 validator pass rate**, (e) **Plan Diversion 비교**로 입증한다. S3(rule)가 ID·OOD 모두에서 S4와 동등하면 LLM 기여는 축소해서 보고한다.

**Q2. 연구자가 공격용 가짜 API를 만든 것 아닌가?**
→ 공격 표면은 두 층으로 정당화한다. (a) **DVD Native Mapping** — V1 표면이 DVD 원본 기능과 1:1 대응함을 표로 제시, (b) **Instrumented Wrapper** — 계측을 위한 Gateway이며 **native↔wrapper correspondence**를 검증, (c) **controlled residual vulnerability**만 유지, (d) **Native(T0) vs Hardened(T1)** baseline으로 "표면을 인위적으로 열지 않았음"을 대조.

**Q3. Docker Bridge인데 FANET이라 할 수 있나?**
→ 단순 Bridge 다중화는 FANET이 아니라고 먼저 인정한다. FANET 성립은 (a) Companion을 **Containernet station**으로 실행, (b) **wmediumd adjacency**로 링크 통제, (c) **OLSR multi-hop** 경로 성립, (d) **비인접 direct comms 차단**, (e) **packet-capture + routing-table 검증**으로 증명한다. 명칭은 과장 없이 **Quasi-static Multi-hop FANET**으로 한정한다.

**Q4. 공격자 Utility가 임의적이지 않은가?**
→ (a) Utility를 **explicit heuristic**으로 명시(§13.2), (b) **fixed weights**를 모든 조건에 동일 적용, (c) **weight sensitivity** 분석으로 결론의 강건성 확인, (d) **rule-based attacker와 비교**, (e) **모든 조건에서 identical attacker**(동일 Model/Prompt/Budget/Seed) 사용. "최적"이라 주장하지 않고 "합리적·통제된 휴리스틱"으로 표현.

**Q5. Honeytoken이 더 쉽게 노출되어 유리한 것 아닌가?**
→ 공정성을 설계로 보장한다. (a) **노출 stage/count/depth 동등**, (b) **surface parity(L0)**로 Port·Path·상태분포·Metadata schema 일치, (c) 오직 **context-consistency만 차이**, (d) **동일 seed/link 조건**. 즉 Honeydrone이 구조적으로 더 노출되기 쉬운 것이 아니라 "내용의 일관성"만 다르다.

**Q6. 생존성 향상이 격리정책 덕분 아닌가?**
→ 효과를 분해한다. (a) **Pre-containment 효과를 주 지표**, Post-containment 효과를 보조 지표로 구분, (b) **모든 조건에 identical isolation policy** 고정, (c) 격리로 인한 재경로 이전 시점에서 **Mission Compromise 감소가 먼저 일어나는지**를 timeline으로 검증. 격리를 끄거나 동일하게 두어 기만 고유 효과를 격리 효과와 분리.

**Q7. LLM이 실제 드론에 탑재되나?**
→ 아니오. **Off-board / Edge-assisted**로만 동작한다. (a) **latency / token / CPU**를 측정해 운용 가능성만 논하고, (b) **On-board 탑재·에너지 소비는 명시적으로 범위 밖(OUT_OF_SCOPE)**으로 선언. Honeydrone의 실시간성은 SITL 상태 유지와 Off-board 응답 지연으로 평가.

**Q8. 한 Topology 결과를 일반화할 수 있나?**
→ (a) **T-A를 main**, (b) **T-B/T-C를 robustness** 조건으로 추가해 방향성의 재현을 확인, (c) **mobility(Dynamic FANET)는 future work**로 명시. 단일 Topology 결과를 일반 명제로 확대하지 않는다.

---

## 9. 구현 전 반드시 해결할 Blocker

| Blocker | 내용 | 상태 |
|---|---|---|
| B1. `mac80211_hwsim` / Host 원격조치 | WSL2 stock 커널에 wifi-sim 모듈 부재 → Containernet/Mininet-WiFi 불가. 커스텀 WSL2 커널(`CONFIG_MAC80211_HWSIM`) 또는 native Linux/VM Host 필요. **최상위 Blocker.** | NEEDS_VERIFICATION [Repo evidence: REPO_AUDIT §7, ADR-0001] |
| B2. Upstream Clone | `bootstrap_upstream.sh`로 DVD를 `d757a31…`에 핀·Clone하고 §4/§5 고정 의존성 실측 확인 전까지 Native/V1 표면은 미검증. | PLANNED [Repo evidence: REPO_AUDIT §2, §5] |
| B3. Verifier 정의 | Mission/Token/Network/Survivability Verifier의 판정 규칙과 신뢰성(재현성·오탐률)을 확정해야 모든 지표가 유효. | PLANNED [Repo evidence: Spec §20; Def-of-Done 10] |
| B4. Reference 검증 | 동료심사 문헌(TIFS·RAID·RESS 등) 식별자 확정, preprint arXiv ID 유효성 확인 완료. Preprint는 동료심사 아님 → 설계 동기로만 인용. | RESOLVED(검증 완료) |

---

## 10. 연구 Go/No-Go 기준

각 게이트가 **PASS**여야 다음 단계로 진행한다(Spec §27: 앞 Phase 미통과 시 다음 Phase 금지).

| Gate | 조건 | 판정 |
|---|---|---|
| G0 (환경) | B1 해소: Host에서 `mac80211_hwsim` 로드 및 Mininet-WiFi/Containernet import 성공 | PASS → FANET 진행 / FAIL → Docker-bridge Phase만 |
| G1 (상류) | B2 해소: DVD가 핀 commit으로 Clone되고 단일 드론 Lite bring-up(FC Heartbeat·Companion Health·GCS·Mission·Log) 성공 | PASS → Multi-pod |
| G2 (Native 공격) | **T0에서 Scripted Attacker의 Mission 변경(compromise)이 성공** | PASS → Hardening |
| G3 (Hardened 잔여경로) | **T1(Hardened)에 통제된 residual path가 존재**해 지능형 정보수집이 필요하도록 표면이 제한됨 | PASS → 지능형 공격자 |
| G4 (Rule-based 기만) | **S3 Rule-based Context-aware Token이 동작**(노출 조건·상태 일관성 충족; 필수 baseline) | PASS → S4 LLM 조건 |
| G5 (Verifier) | **Environment Verifier가 Mission/Token/재경로를 신뢰성 있게 판정**(재현 가능, 오탐 통제) | PASS → Pilot/Full |
| G6 (FANET 성립) | Companion=Wi-Fi Station, wmediumd 인접성, OLSR 다중 홉, 비인접 직접통신 차단이 packet-capture·routing-table로 확인 | PASS → 주 실험 명칭 "Quasi-static Multi-hop FANET" 사용 허용 |

> **No-Go 신호:** G2 실패(Native에서도 compromise 불가) → 공격 표면 설계 재검토. G4 실패(Rule-based Token 미작동) → LLM 비교의 하한 baseline 부재로 Q1 대응 불가. G5 실패(Verifier 불신뢰) → 모든 수치 보고 보류.
