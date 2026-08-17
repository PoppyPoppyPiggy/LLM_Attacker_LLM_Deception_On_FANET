# RUNBOOK — 실행과 복구

명령만 기술한다. 연구 범위는 `RESEARCH_CONTRACT.md`, 코드 구조는 `IMPLEMENTATION_SPEC.md`.

모든 환경 조작은 Makefile 타깃으로만 한다. `make help` 가 public 표면 전부다.

---

## 0. 사전 준비 (호스트 1회)

`mac80211_hwsim` 이 7개 가상 라디오를 만들어야 하고, 재부팅 후에도 그래야 한다.

```bash
sudo install -m 0644 -o root -g root ops/hwsim/mac80211_hwsim.conf   /etc/modprobe.d/mac80211_hwsim.conf
sudo install -m 0644 -o root -g root ops/hwsim/fanet-hwsim.modules   /etc/modules-load.d/fanet-hwsim.conf
sudo modprobe mac80211_hwsim radios=7
```

확인: `make fanet-bootstrap RUN_ID=<id>` → `STATE = READY`.
저장소에 파일이 있다는 것과 `/etc` 에 설치됐다는 것은 다른 사실이다.

## 1. 기동 — 한 줄

```bash
RUN=fanet-$(date +%Y%m%dT%H%M%S)
make up RUN_ID=$RUN
```

이 하나가 순서대로 한다: 라디오 상태 분류 → compose 생성 → **recreate 거부 가드** →
컨테이너 up → SITL ×5 + mavlink-routerd ×5 (in place) → 무선평면 + OLSR 수렴 →
F1 + F2 + 토폴로지 읽기전용 검사. `SKIP_CHECK=1` 로 마지막 단계를 뺄 수 있다.

⚠️ FC 컨테이너를 `docker restart` 하지 마라. SITL 이 죽고 socat 만 살아난다.
`make up` 은 compose 가 컨테이너를 **recreate 하려 하면 비zero 로 멈춘다** — 예전에는
`docker compose up -d --dry-run` 을 손으로 쳐서 확인하라고만 적혀 있었다.

낱개로 필요하면:
```bash
make status          # 지금 무엇이 떠 있나
make swarm-boot      # SITL + 라우터만 다시
make swarm-health    # 5/5 heartbeat·sysid·endpoint
make fanet-status RUN_ID=$RUN
make fanet-down   RUN_ID=$RUN        # endpoint rollback → hub → plane down
```

## 2. FANET 단위시험

```bash
make fanet-check RUN_ID=$RUN    # 읽기전용: F1(GCS 통제) + F2(MAVLink 경로) + 토폴로지
make fanet-test  RUN_ID=$RUN    # F1 → F2 → F3. 첫 실패에서 정지. **기체를 날린다**
make flight-check RUN_ID=$RUN [PHASE=single|sequential|concurrent|all]   # F3 단독
```

`fanet-check` 는 게이트다 — 실험 전에 돌린다. `fanet-test` 와 `flight-check` 는
**실제로 무장하고 비행한다.** 별도로 판단해 실행한다.

## 3. 단위시험

```bash
# A1 — 공격자. FANET 이 올라와 있어야 한다.
make attacker-unit EPISODE_ID=a1-$(date +%Y%m%dT%H%M%S)

# D1 — 허니드론. 평면이 내려가 있어야 한다 (스스로 올리고 내린다).
make honeydrone-unit CONDITION=C3 DRY_RUN=1     # 게이트만. 표적 상태 불변
make honeydrone-unit CONDITION=C3               # 실제 episode 1회
```

`CONDITION`: `C0` pass-through · `C1` 고정 정책 · `C2` 7B, RAG 없음 · `C3` 7B + Engage RAG.

**유효한 episode 를 재실행하지 마라.** 결과가 나쁜 것도 결과다.

## 4. 지표

```bash
make metrics RUN=<episode-id>                    # stdout 으로 JSON
make metrics RUN=<episode-id> OUT=metrics.json   # 파일로. 덮어쓰기 거부
```

결정론적이다. 모델을 부르지 않는다. 계산할 수 없는 값은 사유와 함께 `null` 이다.

## 5. 복구

```bash
make restore RUN_ID=<id>        # endpoint → management, hub 복귀, 평면 down
make fanet-bootstrap RUN_ID=<id>
```

**GCS 를 재기동하기 전에 반드시** `make fanet-tlog RUN_ID=<id> TLOG_CMD=preserve` 를 먼저
실행한다. MAVProxy 는 열 때 `/mav.tlog` 를 truncate 하며, 이 순서를 빠뜨려 2026-08-13 과
2026-08-15 에 각각 2.3 GB · 1.6 GB 를 잃었다. inode 검사는 이 사건을 통과시킨다.

컨테이너를 recreate 하는지 먼저 확인:
```bash
docker compose -p kali-swarm -f dvd/compose/kali-swarm.generated.yaml up -d --dry-run
```
`Recreate` 가 보이면 멈춘다. `Starting` 만 보여야 한다.

## 6. 검증

```bash
make test              # unit + offline contract
make _selfcheck        # 도달 불가 스크립트 (테스트 참조는 도달로 치지 않는다)
make _guard-danger     # FC-restart / force-disarm 금지 확인
make hygiene           # 컨테이너·SITL·routerd·armed 상태
```

## 7. 보조 측정

```bash
make hd-stack       COND=C3                       # hd1 데이터평면을 기만 조건으로. 에피소드 아님.
                                                  #   swarm-boot 는 모든 노드를 C0 로 남긴다
make parity-check   COND=C3 [R=40] [CONTROLS=1]   # S-02 HD/MD 구별가능성 14축. ~35분.
                                                  #   hd-stack 을 먼저 돌려야 한다 (C0 는 거부됨)
                                                  #   현재 FAIL 이 정상 — 알려진 tell 이 남아있다
make fanet-failover RUN_ID=$RUN                   # LE-1: OLSR 이 쓰는 relay 를 내리고 재수렴 측정
make tlog-sample    [SECS=20] [LABEL=x]           # sysid 별 텔레메트리 rate, 오프셋 표본화
make fanet-contract RUN_ID=$RUN                   # 정적 환경 계약
make llm-check      MODE=layers|concurrency|warmup|evidence
```

## 8. 알려진 문서 불일치

`wf_plane.py` · `wf_scientific.py` · `wf_gate.py` · `wf_failover.py` · `wf_lifecycle.sh` ·
`gcs_trusted_hub.py` · `fanet_contract.py` 의 모듈 docstring 은 `make wf-up`, `wf-sci`,
`wf-gate`, `wf-fail`, `wf-lifecycle`, `gcs-hub`, `net-snapshot` 같은 **존재하지 않는 타깃**을
가리킨다. 일곱 파일 모두 `FANET_BASELINE_MANIFEST.json` 이 해시하는 core file 이라
주석 한 줄만 고쳐도 매 에피소드가 재검증하는 베이스라인이 깨진다. 실제 진입점은
`make help` 다. 다음 베이스라인을 뜰 때 함께 고친다.
