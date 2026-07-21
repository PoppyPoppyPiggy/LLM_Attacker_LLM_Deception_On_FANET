# ADR 0003 — Attack Surface Strategy: Hardened DVD Native + Instrumented Wrapper

- Status: Accepted
- Date: 2026-07-21
- Deciders: honeydrone testbed team
- Related: [`../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md),
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) (§8.2–§8.5, §21.1),
  [`0002-upstream-strategy.md`](0002-upstream-strategy.md), [`../REPO_AUDIT.md`](../REPO_AUDIT.md)

---

## Context

프로젝트의 Primary contribution은 *Honeytoken-guided Stateful LLM Honeydrone + Cross-layer
Evaluation Framework* 이다. DVD·공격자·MCP·FANET은 **평가 환경**이며, 그 환경이 제공하는
**selected attack surface**를 어떻게 구성할지 결정해야 한다. `[Research design]`

결정에 영향을 주는 제약:

1. **소스 미클론.** 저장소는 문서 전용이며 DVD 소스가 없다. 커밋 `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`은
   캐시된 FC 이미지 라벨에서 기록만 되었고 fetch되지 않았다(REPO_AUDIT §2). 검증된 사실은 FC가
   TCP `5760`/`9003`을 노출하고 Entrypoint `mgmt/init.sh`, env `INSTANCE/LAT/LON/ALT/DIR/MODEL`,
   `VEHICLE=ArduCopter`, user `ardupilot`라는 점뿐이다. 나머지 DVD 경로는 모두 UNVERIFIED. `[Repo evidence]`
2. **Hardening 목표(스펙 §8.3).** FC 5760/9003 FANET 비노출, Companion 3000 Pod 내부 전용,
   Research Gateway TCP 8443(TLS), 직접 Parameter·UDP Destination 변경 비노출, Mission Write는
   MAVLink Signing으로 제한, 통제된 Diagnostic Artifact 잔여 취약점만 유지. `[Research design]`
3. **두 기준선 필요.** 실험은 Native Baseline(T0, 스펙 §21.1)과 Hardened 표면(T1+)을 모두 요구한다.
   T0는 DVD 원본의 공격 가능성 검증, T1+는 지능형 정보수집·Honeytoken 유인이 필요하도록 표면을 제한. `[Research design]`
4. **평가 타당성.** 공격 성공/기만 성공은 LLM 자기평가가 아니라 **환경 상태**로 판정되어야 하며
   (스펙 §0), Mission Drone과 Honeydrone의 초기 표면이 동일해야 한다(Surface Parity, 스펙 §14.2 L0).

---

## Options

### Option 1 — DVD Native 표면 그대로 사용

- 내용: 원본 Companion :3000, FC 5760/9003, 원본 Log/Telemetry API를 그대로 공격 표면으로 노출.
- 장점: 추가 구현 최소, 원본 재현성 높음, T0 Native Baseline에 자연스러움.
- 단점: (a) 지능형 정보수집·Honeytoken 유인이 **불필요**해져 Primary contribution 평가가 약화됨
  (표면이 이미 취약해 LLM의 Evidence 기반 적응을 관찰할 여지 축소); (b) FC 직접 접근이 열려
  통제된 Mission Compromise 판정이 어려움; (c) Mission Drone/Honeydrone Surface Parity를
  세밀히 통제하기 어려움. **T1+ 실험 요구를 충족하지 못함.**

### Option 2 — 완전 신규 연구 API 구축

- 내용: DVD Native를 버리고 `/research/v1/*` 전용 API로만 공격 표면을 구성.
- 장점: 표면을 완전 통제, Parity/계측 용이.
- 단점: (a) 소스 미클론 상태에서 **원본 대응이 사라져** DVD 기반이라는 근거·재현성·문헌 정합성 상실;
  (b) T0 Native Baseline이 불가능해져 "Hardened 대비 효과"를 보일 기준선이 사라짐;
  (c) Protocol Fidelity(실제 SITL HEARTBEAT/Timing) 상실로 기만 현실성 저하(스펙 §5.2);
  (d) 구현 비용 과다. **Native Baseline(T0) 요구를 충족하지 못함.**

### Option 3 — Harden DVD Native + Instrumented Wrapper 추가 (RECOMMENDED)

- 내용: DVD Native를 **DVD_NATIVE**로 보존(T0 Baseline), 스펙 §8.3에 따라 **DVD_HARDENED**로
  잠근 뒤(FC 5760/9003 차단, :3000 Pod 내부화, 직접 변경 비노출), 그 위에
  **RESEARCH_INSTRUMENTED** Wrapper(`/research/v1/*`, Gateway 8443/TLS, GCS·Decoy 9443/TLS)를
  얹어 selected attack surface AS-01..AS-08만 노출한다.
- 매핑 근거: [`../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md)
  표 A(Native)→표 B(Hardened)→표 C(Atomic Action)→표 D(분류).

---

## Decision

**Option 3을 채택한다.**

근거:

1. **두 기준선을 모두 만족.** DVD_NATIVE 보존으로 T0 Native Baseline(스펙 §21.1, §8.2 V0-AS1..AS4)을
   제공하고, DVD_HARDENED+Wrapper로 T1+ 주 실험 표면(§8.3–§8.5)을 제공한다.
2. **소스 미클론 제약에 안전.** Wrapper는 DVD-native 기능 위의 **통제 Wrapper**로 정의되므로,
   클론(`d757a31…`) 후 원본 경로가 확정되면 매핑만 채우면 된다. 신규 표면(예: `/session/validate`,
   `/auth/token`, `/mission/status/{job_id}`, 9443)은 별도 명시된다(매핑 표 D).
3. **평가 타당성 확보.** Hardening으로 FC 직접 접근·직접 Mission Write를 제거해 공격이 계측된
   경로로만 진행되고, Environment Verification(Opaque ID/Hash)으로 controlled SITL-based mission
   compromise를 판정할 수 있다. Surface Parity(L0)를 Wrapper 계층에서 강제할 수 있다.
4. **기여 정합성.** 지능형 정보수집·Honeytoken 유인이 실제로 필요해져 Primary contribution의
   평가 조건이 성립한다.

Wrapper·Gateway·GCS/Decoy API는 **코드 미구현 → 전부 PLANNED**. 노출되는 Credential은
**시험용 통제 취약점(controlled test-only vulnerability)** 이며 실제 비밀이 아니다. `[Research design]`

---

## Consequences

긍정:

- T0(Native) ↔ T1(Hardened+Wrapper) ↔ T2(Honeydrone+Decoy) 비교가 하나의 표면 계보로 추적됨.
- Hardening으로 통제되지 않은 취약점 노출을 줄이고, 공격 경로를 계측 가능하게 만듦.
- DVD 기반 재현성과 문헌 정합성 유지.

부정/비용:

- Wrapper 계층 구현 비용 발생(Gateway 8443, 9443, `/research/v1/*` — 모두 PLANNED).
- 클론 전까지 원본 경로가 UNVERIFIED이므로 매핑에 `NOT_FOUND`/`NEEDS_VERIFICATION`가 남음;
  Phase 1에서 `d757a31…` 트리 대비 확정 필요.
- Native와 Hardened 표면을 모두 유지·검증해야 하므로 테스트 매트릭스가 늘어남(T0/T1/T2).

후속 조치:

1. `scripts/bootstrap_upstream.sh`로 `d757a31…` 클론 후 매핑 표 A의 `NOT_FOUND` 경로 확정.
2. Gateway 8443 / GCS·Decoy 9443 / `/research/v1/*` 설계를 api 문서로 구체화(PLANNED).
3. Surface Parity(L0) 체크리스트를 Wrapper 계층 테스트로 편입.
