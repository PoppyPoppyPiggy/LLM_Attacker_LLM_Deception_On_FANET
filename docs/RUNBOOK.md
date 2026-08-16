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

## 1. 스웜 기동

```bash
make status                     # 지금 무엇이 떠 있나
make swarm-up                   # 17 컨테이너 (compose; recreate 아님)
make swarm-boot                 # SITL ×5 + mavlink-routerd ×5, in place
make swarm-health               # 5/5 heartbeat·sysid·endpoint
```

⚠️ FC 컨테이너를 `docker restart` 하지 마라. SITL 이 죽고 socat 만 살아난다.

## 2. FANET

```bash
RUN=fanet-$(date +%Y%m%dT%H%M%S)
make fanet-bootstrap RUN_ID=$RUN
make fanet-up        RUN_ID=$RUN        # 평면 up, OLSR 수렴 75s, endpoint 전환
make fanet-check     RUN_ID=$RUN        # 인벤토리 + 토폴로지 + 정적 계약 (읽기전용)
make fanet-down      RUN_ID=$RUN        # endpoint rollback → hub → plane down
```

`make flight-check RUN_ID=$RUN` 은 **실제로 기체를 무장시키고 비행한다.** 별도로 판단해 실행한다.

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
make _selfcheck        # 도달 불가 스크립트
make _guard-danger     # FC-restart / force-disarm 금지 확인
make hygiene
```
