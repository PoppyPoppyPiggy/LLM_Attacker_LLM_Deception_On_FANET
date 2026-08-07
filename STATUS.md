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
- 게이트: **G0-1~G0-10 전체 PASS (M0 완료)**. G0-3 = 루트 md 11개 + README(VALIDITY 포함),
  ACTION_SPACE 미생성(config/*.yaml 주석이 자체문서화). M1 중 diff 로 정확 일치 확인.

## ⚠️ 2026-08-07 — 호스트 이관 (WSL2 → Kali). M1 이하 전 게이트 무효

`CLAUDE.md` §2: 이전 세션의 결론을 기억으로 인용하지 마라. **환경이 바뀌었으므로 아래
M1 의 PASS 는 이 호스트의 근거가 아니다.** 오진이 아니라 범위 소멸이다.

- 새 호스트: Kali GNU/Linux Rolling, 6.19.14+kali-amd64, VMware 게스트, 8 core / 31Gi.
- 옮겨온 것 = git 레포뿐. Docker·컨테이너·이미지·`data/valid/pcap/`(7개)·`refs/dvd_wiki/`(48 md)
  는 **오지 않았다.** pcap 과 wiki 는 gitignore 라 git 으로 복구 불가 — 구 머신에만 존재.
- LLM 은 off-board 정상: Windows 호스트 `192.168.91.1:11434`, GPU 100% 오프로드,
  14b+7b 동시 상주(16.06GB VRAM). 단 **모델 적재 직후 첫 추론은 이후와 다른 출력**
  (seed 고정에도) → warm-up 1회 폐기 필요. V-1 에 반영할 것.

**Kali 신규 실측으로 확보한 것** (`make swarm-all`, 상세는 CAPABILITY §3):
컨테이너 16/16 · SITL 5/5 · sysid `[1..5]` 고유(반례 통과) · home 5개 상이 ·
FC 격리(swarm-gcs → backplane :5762 전부 도달 불가) · 검증채널 5762/5763 · capture-image.

**확보하지 못한 것 (M1 재달성 아님)**: 다중 홉 · 공격자 vantage · A-01 · A-02 · A-03.

## M1 — 네트워크·도달성 : `[WSL2]` 완료였음 / Kali 미달성 (아래 표는 구 환경 기록)

- 네트워크 M1: 정적 2홉 구축(seg_attacker→엣지→seg_internal, docker `--internal` + md1 라우터).
  실제 IP 홉, TTL 63, topology.yaml 단일소스. 단 **내부 노드끼리 1홉(2계층 star, mesh 아님)** →
  경로선택·재수렴·링크단절 원리적 부재.
- **M1.6 FANET 실체화 진행 중 (계획, 미구현 — "확보" 아님)**: mesh 링크분리 + 라우팅데몬
  (olsrd/batman-adv) + OMNeT 이동성 트레이스 → netem. 프로브 → 설계 승인 → 구현 순서.
- A-01 도달성(net_reach) VERIFIED: 매트릭스+홉수, 공격자→mgmt/FC NO_ROUTE(격리), 반례
  md1 ip_forward=0→내부 TIMEOUT(우회부재 증명).
- A-02 sysid 열거(net_sysid) VERIFIED: {1,2,3,4,5} 고유/노드, HEARTBEAT 전용(자기보고 없음),
  반례 routerd kill→sysid drop.
- A-03 pcap 탭(net_capture) VERIFIED: V-2 양끝 탭 A·B, 같은 프레임 TTL 64↔63.
- D-A/D-B/D-C DESIGN 반영. D-B=G2 확정(GCS 정찰대상, heartbeat 255, 격리 유지). D-1=(나) 확정.
- CAPABILITY §1 K1/K2 실측(NOT_MEASURED 0), 채널 필터표(:5760 K4 차단→M4 전제). §3 도달=가능.
- 롤백 G1-11 검증(net-snapshot/restore/verify). mission-load 재확인 PASS.
- verifier 에이전트 A-01/A-02/A-03 일괄 VERIFIED.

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

- 실 pcap 7개 보존(data/valid/pcap/) + M1 캡처(A-03) = G8-1 기판 존재.
- M1.6에서 FANET 실체화(mesh + 라우팅데몬 + OMNeT 이동성 트레이스) 후 M8 지표:
  **PDR · link-broken · 경로 재수렴/단절 · 지연 · 노드별 트래픽 점유율 · 조건별(C0/C1/C2) 비교**.
  이동성 = OMNeT 트레이스 기반 링크 동역학(실 비행 아님), pcap 이 실측 근거. OMNeT=트레이스 생성기.

---

## 데이터 보존 위치 (판정은 INVENTORY §6, 위치는 중립)

- `data/valid/pcap/` — **`[WSL2 전용, 회수 불가]`** (2026-08-07).
  7개 캡처는 `.gitignore` 의 `*.pcap` + `data/valid/pcap/` 에 걸려 **한 번도 커밋된 적이 없고**,
  따라서 구 WSL2 머신 디스크에만 존재했다. WSL2 를 사용하지 않기로 결정했으므로 회수 경로가 없다.

  **`DESIGN.md` §8 "유효 실험 데이터 절대 폐기 금지" 와의 관계**: 폐기가 아니라 **환경 소멸로
  인한 접근 불가**다. 우리가 지운 것이 아니며, 판단이 바뀐 것도 아니다.

  **치명적이지 않은 이유**: 그 캡처는 WSL2 구 토폴로지(seg_attacker/seg_internal 2홉) 산출이라
  Kali·무선 환경 결과와 **비교 대상이 아니다.** M8 기판은 Kali 에서 새로 캡처한다
  (`make capture-image` 는 이미 PASS).

  **재발 방지 (조치 완료)**: `.gitignore` 에서 `data/valid/pcap/` 를 negate 했다. 재생성 불가
  데이터의 유일한 사본을 git 밖에 두는 것이 이번 손실의 직접 원인이었다. `refs/dvd_wiki/` 도
  같은 이유로 추적 대상으로 전환(내용 벤더링 + `refs/DVD_WIKI_PIN.txt` 에 커밋 핀 기록).
  ※ 위키는 재클론으로 복구했으나 **49개 md 로 상류가 변해 있었다**(구 머신 48개) — 재생성
  가능하다는 것과 재현 가능하다는 것은 다르다는 실증.
- `data/results/` — per_episode.jsonl, attacker_observed_surface.
- `data/audit_out/` — S6_5~S17 실행 산출 + 감사 프로브 출력 (폴더명은 유효성 무주장).
- `refs/dvd_wiki/` — DVD 공식 위키 레퍼런스.
- `archive/2026-08-04/` — code(DROP/ORPHAN) · docs-old · results-old · legacy(구 archive2).
