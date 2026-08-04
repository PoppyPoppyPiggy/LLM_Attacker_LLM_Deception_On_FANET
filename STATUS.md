# STATUS — 마일스톤 현재 상태 (2026-08-04)

각 항목은 **실측 근거** 또는 `NOT_VERIFIED`. 과거 스캐폴딩·모의 위 결과는 달성이 아니다.
데이터가 실행됐다는 사실(`per_episode.jsonl`, S13/S14 등)과 그 데이터가 현 설계의
마일스톤을 **달성**했다는 것은 다르다 — 대부분 폐기된 credential-ladder 설계 산출이다.

상태 값: `진행중` / `NOT_STARTED` / `NOT_VERIFIED` / `차단`.

## M0 — 정리·구조화·규약 : 진행중

- Stage 0(환경 위생) 커밋 c63ee59: clean-ads/_selfcheck/audit-suspicious 타깃, LOGDIR=logs.
- Stage 1(인벤토리) 커밋 d8723c2: INVENTORY.md 125 파일 분류, CAPABILITY 네트워크 실측.
- Stage 2(격리) 진행중: 보존(d7074a3) + DROP/ORPHAN/legacy/docs 격리 완료.
  **미완**: 참조 재배선(Makefile 타깃·import) — M0 잔여, 재배선 단계에서 처리.
- 게이트: G0-1 PASS(INVENTORY). G0-2 격리 완료이나 참조 잔존>0(재배선 전). G0-4 도달불가
  스크립트 재검 필요. G0-6 회귀검증 이번 단계. **G0 전체 PASS 아님.**
- 미결(§9): MILESTONES.md G0-3 정의가 plan과 불일치(6 md vs 10+README, ACTION_SPACE 부재,
  G0-1~7 vs G0-1~10) — 사용자 확정 필요.

## M1 — 네트워크·도달성 : NOT_STARTED (부분 실측 있음)

- 실측(2026-08-04): companion→FC HEARTBEAT 수신, md1 sysid=1 열거(G1-2 부분).
  FC는 backplane 전용(G1-4 근거). bootstrap-mgmt 1홉 스타.
- **NOT_VERIFIED**: 5기 전체 sysid 열거(G1-2), 노드별 고유값(G1-3), 도달성 매트릭스(G1-1).
- 차단/미결: FANET 다중 홉 미구현(§9a/c), 공격자 진입점·GCS 역할 미결(§9a/b). → M1 A-01 결정.

## M2 — 미션 적재 : NOT_VERIFIED

- mission_load.py = KEEP(정본). 적재 미션 항목 수·MISSION_ACK·노드별 차등 미측정.

## M3 — 공격자 K1~K2 : NOT_STARTED

- attacker_actions.yaml = 정본이나 코드 미구현(implemented:false). actions.py는 구 설계
  (이름 불일치, §7 토큰 사슬 119-134 포함) → M3에서 YAML대로 재구현 + 토큰 사슬 제거.
- network_executor.py:186-226 bearer 사슬 제거 예정(이번 세션 미변경).

## M4 — 공격자 K3~K5 : NOT_STARTED

## M5 — 허니드론 : NOT_STARTED

- defender/{policy,rag,validator} + engage 골격 = KEEP. 기만자산 하드코딩분 격리(§9d).
- 기만자산 배치 경로 부재: episode.py의 lure_bundle + credential_ladder의 config_deploy/
  build_lure 제거됨(M0 Stage 2). D-1 확정 후 shadow state + LLM 표현으로 신규(스텁 금지).
- parity baseline(MD/HD 동일 operational_note 사전설정) 상실: config_deploy 제거로 사라짐.
  원래 구현 축을 동일화해 공정한 MD/HD 비교를 만든 실험통제 — M3 MAVLink 러너 재작성 시 재설계.
- 차단: DESIGN D-1(허니드론 LLM 생성물) 미결 — 확정 전 M5 착수 금지.

## M6 — RQ1·RQ2 (판별) : NOT_STARTED

- per_episode.jsonl(7b 6-seed) 존재하나 폐기 설계(credential-ladder) 산출 → M6 달성 아님.

## M7 — 유인·RQ4 : NOT_STARTED

- S13/S14/S15 실행 데이터 존재하나 폐기 설계 산출 → 달성 아님. 유인 지표 미산출.

## M8 — 네트워크 평가 (FANET) : NOT_STARTED

- 실 pcap 7개 보존(data/valid/pcap/) = G8-1 기판 존재.
- 차단: FANET 다중 홉 미구현(§9c) — PDR·link-broken·경로단절 지표의 대상 부재.
  upstream 단일드론이라 never-built. → M1에서 네트워크 구성 결정 후 가능.

---

## 데이터 보존 위치 (판정은 INVENTORY §6, 위치는 중립)

- `data/valid/pcap/` — 검증된 실 캡처 7개 (건드리지 않음).
- `data/results/` — per_episode.jsonl, attacker_observed_surface.
- `data/audit_out/` — S6_5~S17 실행 산출 + 감사 프로브 출력 (폴더명은 유효성 무주장).
- `refs/dvd_wiki/` — DVD 공식 위키 레퍼런스.
- `archive/2026-08-04/` — code(DROP/ORPHAN) · docs-old · results-old · legacy(구 archive2).
