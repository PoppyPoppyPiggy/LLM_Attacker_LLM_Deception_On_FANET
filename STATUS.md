# STATUS — 마일스톤 현재 상태 (2026-08-04)

각 항목은 **실측 근거** 또는 `NOT_VERIFIED`. 과거 스캐폴딩·모의 위 결과는 달성이 아니다.
데이터가 실행됐다는 사실(`per_episode.jsonl`, S13/S14 등)과 그 데이터가 현 설계의
마일스톤을 **달성**했다는 것은 다르다 — 대부분 폐기된 credential-ladder 설계 산출이다.

상태 값: `진행중` / `NOT_STARTED` / `NOT_VERIFIED` / `차단`.

## ⚠️ 2026-08-09 — 상위 정본 채택 (`DESIGN.md` §0)

사용자가 「허니드론 연구 및 실험 정의서」를 **`DESIGN.md`·`MILESTONES.md`·`STATUS.md`·
`ALGORITHMS.md` 및 기존 설계보다 상위 정본**으로 확정했다. 문서 4종을 그에 맞춰 정정했다.
**구현 파일은 변경하지 않았다.**

**허니드론 정의가 하나로 확정됐다**: fake-accept + shadow-state, **실제 HD FC 값은 불변**.
"HD FC 도 실제로 변경되되 임무가 없어 손실 0" 은 **RETIRED**.

### 코드 정리 대상 — 현 설계의 정본이 아님 (격리는 별도 승인 사항)

| 파일 | 충돌 | 결정 |
|---|---|---|
| `src/honeydrone/evaluator/classify.py` | docstring "HD is a REAL drone whose FC really changes — there is no shadow/fakery" + `real_mission_loss`/`decoy_compromise` **role 기반 분류** | 결정 1·2·12 |
| `src/honeydrone/defender/policy.py` | docstring "it only produces text" — 방어자를 **응답 텍스트 생성기**로 규정 | 결정 4·5 |
| `src/honeydrone/defender/{responder,interceptor}.py` | `fake_accept` 를 **모델에게 질의** | 결정 3 |
| `src/honeydrone/attacker/killchain.py` `ENTRY` | K1~K5 **진입조건 강제** | 결정 7 |
| `src/honeydrone/attacker/network_executor.py` | §7 폐기된 bearer-token 사슬(186-226) 잔존 + `killchain.py` 와 기능 중복 | §7 · R1 |

⚠️ 위 파일들은 **이번 작업에서 수정하지 않았다.** 문서상 "정본 아님"으로 확정만 했다.

### 이번 정정으로 갱신된 정의

| 항목 | 이전 | 현재 (§0) |
|---|---|---|
| 조건 | C0/C1/C2 (Tularosa 유래) | **C0 pass-through sham · C1 deterministic shadow · C2 7B no-RAG · C3 7B+Engage RAG** |
| 1차 종속변인 | `S(t)` | **침해된 서로 다른 MD 수.** `S(t)` 는 보조 |
| K1~K5 | 강제 순서 | **사후 행동 분류 전용** |
| episode | 액션 수 상한 | **최초 유효 공격행동부터 최대 600초 event-driven** |
| 노드 명 | md1~md4/hd1 | 공격자에게는 **`uav-01`~`uav-05`** |
| 시스템 명칭 | FANET | **`5-node networked DVD testbed`** (multi-hop 실측 전까지) |
| task | 단일 | **A-task / H-task / S-task** |

## ⚠️ 2026-08-09 — 테스트베드 단절 복구 + 건강판정 교체 (실측)

**증상**: 5 pod 전부 `arducopter` · `mavlink-routerd` 프로세스가 살아 있는 상태에서
`make verify-build` → `observed_sysids=[]`. 즉 **프로세스는 있고 MAVLink 는 0**.

**근인 (관측)**: FC 컨테이너의 `/dev/ttyACM0` 가 사라져 있었다. 이것은 장치가 아니라 socat 이
자기가 중계하는 pty 에 걸어주는 **심볼릭 링크**이고, socat 자식은 종료할 때 그 이름을
`unlink` 한다. 새 자식이 이름을 자기 pty 로 다시 걸어둔 뒤 **묵은 자식이 나중에 죽으면 살아
있는 중계의 이름이 지워진다.** 그 결과 ArduPilot 은 serial0 이 떨어진 채
`Failed to open (/dev/ttyACM0)` 를 무한 재시도했다 (`/tmp/ArduCopter.log`).
5 pod 동시 발생 — companion 컨테이너가 13:33 에 함께 올라온 것과 시각이 일치한다.

**복구**: 컨테이너 재생성·재시작 없이 각 FC 에서 살아 있는 socat 자식이 쥔 pty
(`/proc/<pid>/fd` → `/dev/pts/0`) 로 링크를 다시 걸었다. ArduPilot 이 SITL 재시작 없이
`Opened /dev/ttyACM0` 로 스스로 복귀했다. 같은 절차를 `swarm_boot.sh` 2b 단계로 넣었고,
pty 를 유일하게 특정하지 못하면 추측하지 않고 그 pod 를 FAILED 로 보고한다.

**판정 교체 (V-05, `scripts/swarm_health.py`, `make swarm-health`)**: `swarm_boot.sh` 의
최종 판정이 `pgrep` 프로세스 존재였다 — 위 고장을 PASS 로 통과시키는 기준이다. 노드별
**왕복**(공격 sidecar → HEARTBEAT + PARAM_REQUEST_READ → PARAM_VALUE) + backplane 대조로
교체했다. 프로세스 수는 진단으로만 출력한다.

**실측 (2026-08-09 22:23, `make swarm-health PCAP=1`)**

| node | heartbeat | param read | companion endpoint | backplane | sidecar reach | pcap req/rsp |
|---|---|---|---|---|---|---|
| md1 | OK | 1.0 | OPEN | 1.0 | OK | 1/111 |
| md2 | OK | 2.0 | OPEN | 2.0 | OK | 1/58 |
| md3 | OK | 3.0 | OPEN | 3.0 | OK | 1/58 |
| md4 | OK | 4.0 | OPEN | 4.0 | OK | 1/82 |
| hd1 | OK | 5.0 | OPEN | 5.0 | OK | 1/77 |

`make verify-build` 재실행 → `observed_sysids=[1,2,3,4,5]`, `distinct_homes=5`, FC 격리 유지.
EVIDENCE=`logs/swarm-health-evidence-20260809T222347.json` + `logs/swarm-health-20260809T222347.pcap`
+ `logs/verify-build-evidence-20260809T222546.json`.

**반례 2건 (측정이 실제로 측정인지)**
1. md3 companion 의 socat 중계만 `SIGSTOP` (프로세스는 전부 존재) →
   `make swarm-health POD=md3` = FAIL(종료코드 1), `make swarm-boot POD=md3` = RESULT=FAIL.
   같은 순간 구 기준은 `sitl=up router=up booted=1/1`. `SIGCONT` 후 둘 다 PASS 복귀.
2. 아무 요청도 보내지 않고 15초 수신 → `PARAM_VALUE` **0건**(md1·hd1). 따라서 헬스체크가
   읽은 값은 지나가던 브로드캐스트가 아니라 **우리 요청에 대한 응답**이다.

## ⚠️ 2026-08-09 (2차) — 잔여 결함 2건 해소 (실측)

### (1) PTY 수명주기 경주 제거 — 이름을 socat 과 공유하지 않는다 (V-06)

1차 조치(살아 있는 pty 로 `ln -s` 재생성)는 경주를 **더 자주 이길 뿐 없애지 못했다.**
구조를 다시 읽은 결과: socat 부모가 pty 를 **한 번** 만들고 accept 된 자식들이 그것을
**상속**한다. `/proc/<pid>/fd` 로 확인 — md3 에서 부모 12 와 자식 248 이 같은 `/dev/pts/0`
을 쥔다. 그런데 socat 정리 루틴은 **어느 자식이 죽든** `link=` 이름을 unlink 한다.

→ **SITL 이 여는 이름을 `/dev/fcserial` 로 옮겼다.** socat 은 이 이름을 모르므로 지울 수
없다. `/dev/ttyACM0` 은 socat 것으로 남긴다. 5 pod 전부 동일(구현 축 차등 없음).

`scripts/fc_relay.sh` (`make fc-reconcile`) 가 불변조건을 강제한다: relay 는 listener 의
socat 자식으로 식별하고 정확히 1개일 때만 동작, pid+시작시각으로 stale 구분, 링크 교체는
임시링크→rename 으로 원자적, 이미 맞으면 아무것도 안 함. **relay 를 생성하지 않는다** —
0개거나 2개 이상이면 아무것도 시작하지 않고 non-zero 로 끝낸다. health 는 `--check-only`
로만 부른다(읽기 전용).

**반례 실측 (md3, 2026-08-09 22:51)**: 두 번째 연결을 3초간 만들었다 끊어 "늦게 죽는 형제"
를 재현. 결과 — `/dev/ttyACM0` **사라짐**(형제가 unlink), `/dev/fcserial` **유지**,
arducopter 재시작 없음, 직후 heartbeat + PARAM 왕복 PASS(`t_first=11.5ms`).
그 사이 reconcile 은 relay 가 2개인 동안 이름을 넘기지 않고 `waited_s=2` 만큼 기다렸다.
연속 3회 호출 → 전부 `relay_count=1 action=none prev=same` (idempotent).

| node | listener pid | relay pid | relay start(jiffies) | pts | link |
|---|---|---|---|---|---|
| md1 | 12 | 259 | 3307847 | /dev/pts/0 | /dev/fcserial |
| md2 | 12 | 660 | 3307848 | /dev/pts/0 | /dev/fcserial |
| md3 | 12 | 248 | 3307849 | /dev/pts/0 | /dev/fcserial |
| md4 | 11 | 245 | 3307848 | /dev/pts/0 | /dev/fcserial |
| hd1 | 12 | 249 | 3307847 | /dev/pts/0 | /dev/fcserial |

### (2) capture 경로를 Kali flat-L2 로 정정 (A-03 Kali 적용)

구 구현은 WSL2 `seg_attacker`/`seg_internal` 2홉 전제라 이 호스트에서 탭을 0개 잡았다.
`archive/2026-08-09-retired/scripts/net_capture_wsl2.py` 로 격리하고 재작성했다.
**2홉 판정(V-2, TTL 64↔63)은 축소가 아니라 부재다** — 홉이 하나뿐이라 측정 대상이 없다.

현 판정: attacker-sidecar netns eth0(자기 routing table 에서 해석) 에서 캡처하고,
`scripts/mavpcap.py` 가 pcap 을 직접 파싱해 **우리 요청(msgid 20)과 그에 대응하는
응답(msgid 22)** 을 식별한다. handshake·지나가는 heartbeat 는 증거로 세지 않는다.

**실측 (22:51:38→22:51:52)**: 5/5 matched, rsp_sysid 1~5, rtt 5.5~104.2 ms.
**반례**: 트래픽 없이 start→stop → pcap 은 비어있지 않으나(브로드캐스트) `matched=0/5` →
`RESULT=FAIL` 종료코드 1. EVIDENCE=`data/valid/pcap/kali_attacker_vantage_20260809T225138.pcap`.

### (3) 재시도·지연을 숨기지 않는다 (V-05 개정)

무한 재요청(창 25초)을 **상한 4회 × 3초**로 바꾸고 노드마다
`requests_sent · responses_received · first_response_latency_ms · total_health_latency_ms ·
retry_reason` 을 기록한다. 최종 5-node 실측: 전 노드 `1/1`, `retry=none`,
`t_first` 5.7~101.2 ms, `t_node` 0.6~1.5 s. backplane 대조 채널도 같은 상한을 쓴다.

**미해결**: 링크가 지워진 시점 자체는 여전히 로그로 특정할 수 없다(socat 은 unlink 를
기록하지 않는다). 이제 그 unlink 는 우리 이름에 닿지 않으므로 무해하지만, **원인 이벤트는
관측되지 않은 채로 남는다.**

## ⚠️ 2026-08-09 (3차) — off-board 추론 엔드포인트 구성·실측

Ollama 는 Windows 호스트, 호출자는 Kali VM · attacker-sidecar · hd1-companion 세 곳이다.
셋의 경로가 다르므로 **호출될 자리마다** 측정했다(`make llm-check`, `scripts/llm_endpoint_check.py`).

- 경로: Windows VMnet8 `192.168.91.1:11434` ← Kali `192.168.91.130/24`(gw .2, NAT)
  ← docker bridge 컨테이너(SNAT). 세 vantage 가 같은 주소를 쓴다.
- **주소를 코드에서 뺐다.** `src/honeydrone/llm.py` 가 유일 해석기이고
  `ATTACKER_/DEFENDER_OLLAMA_BASE_URL → OLLAMA_BASE_URL → OLLAMA_HOST` 순으로 env/`.env`
  에서 읽는다. 미설정이면 **추측하지 않고 `EndpointUnset` 으로 실패**(검증함).
  모델 태그도 여기 한 곳(DESIGN §4). `.env`(gitignore) 실제값 / `.env.example` placeholder.
- Ollama 0.32.0. `qwen2.5:14b` digest `bcd1eea8a713bab8…` 8.99GB Q4_K_M 14.8B /
  `qwen2.5:7b` digest `845dbda0ea48ed74…` 4.68GB Q4_K_M 7.6B. **대체·fallback 없음.**

**계층별 (2026-08-09 22:58)**: Kali host version/tags 200 · attacker-sidecar 14B generate
`done=true` (cold load 5874ms) · hd1-companion 7B generate `done=true` (cold load 3516ms) ·
컨테이너 안에서 `honeydrone.llm` 해석도 성공. Windows localhost 계층은 **NOT_MEASURED**
(Windows 쉘 없음).

**동시적재 (cold 시작 실측)**: 14B 적재(load 4189ms) → 7B 적재(load 3181ms) 후
`/api/ps` 에 **둘 다 상주**(9.47 + 6.59 = 16.06GB VRAM, 각 GPU 100%). 재호출은 120ms 대
(weight load 아님). 거의 동시 요청 2건도 둘 다 `done=true`, 503/queue 없음, eviction 없음.
→ §7 조건 충족이므로 `keep_alive=15m`(episode 600초 초과) 채택. `OLLAMA_NUM_PARALLEL`·
`num_ctx` 는 건드리지 않았다.

**방화벽 좁힌 뒤 회귀 (2026-08-09 23:35~23:36)**: 사용자가 넓은 규칙 2건을 비활성화하고
`Private / LocalAddress=192.168.91.1 / RemoteAddress=192.168.91.130 / TCP 11434 / VMnet8`
로 한정했다. 중간에 **전 vantage TIMEOUT(silent drop)** 이 한 번 관측됐다 — REFUSED 가
아니라 무응답이었고, ARP REACHABLE·source IP 일치였으므로 Ollama 가 아니라 방화벽 규칙이
매칭되지 않은 상태였다. 사용자 조치 후 재측정:

```
llm-check(layers)      B/C/D 전부 200, 14B·7B generate done=true      RESULT=PASS
llm-check(warmup)      둘 다 done=true, keep_alive=15m, wall 289.1ms  RESULT=PASS
llm-check(concurrency) cold 14B 4194.5ms → 7B 3186.5ms → 둘 다 상주   RESULT=PASS
                       warm 재호출 120~134ms · 동시요청 2건 done=true
                       503/queue/timeout 0건 · eviction 없음
```
`firewall_configuration_status=USER_VERIFIED`
`firewall_scope=192.168.91.130_to_192.168.91.1_TCP_11434`
`broad_rules_disabled=true`

**여전히 NOT_MEASURED**: Windows localhost 계층(A), GPU 모델명·총 VRAM(상주 16.06GB 는
하한선). 둘 다 Windows 쉘이 있어야 관측 가능하다.

### LLM 교환 증거 원장 (V-07, `make llm-check MODE=evidence`)

원문 보존과 격리를 동시에 요구받았고, 해법은 "덜 남기기"가 아니라 **소유자 분리**다.
원문은 evaluator 소유 경로에만 있고 실행 경로(공격자·방어자)는 그 경로를 읽지 않는다.

- 호출이 일어난 자리(attacker-sidecar / hd1-companion)에서 요청·응답 바이트를 그대로 잡고
  거기서 SHA-256 을 계산한 뒤 base64 로 옮겨, 호스트에서 재계산해 대조한다. 2교환 모두
  `origin_match(req/rsp)=True/True` — 전송 중 변형 없음.
- 파싱 전 raw 응답과 파싱 후 결과가 **같은 레코드**에 있다. `killchain.py:125` 의
  `json.loads(...).get("response","")` 가 파서 결함을 모델 행동으로 둔갑시킬 수 있는 지점이라
  둘을 분리해 두지 않는다.
- 산출: `results/evaluator/llm_evidence-<ts>.json`(원문+해시+파싱) ·
  `results/evaluator/llm_research_log.jsonl`(append-only, prompt+response 본문).
  2회 실행에 2→4 행. **일반 로그(`logs/llm-check-*.log`)에는 본문 0건**, 해시·바이트수만.
- 격리: 실행경로 16 파일 정적 검사 violations=0, evidence dir 이 reader dir 밖.

**반례 2건 실행**: ① 저장된 응답 본문 1바이트 변조 → `response_sha_ok=False`(해당 교환만),
② 실행경로에 참조를 심은 트리 → `containment ok=False`, 위반 2행 지목. 둘 다 의도대로 FAIL.

**주의(미해결)**: `honeydrone.paths.RESULTS` 는 `<repo>/results` 를 가리키는데 기존 실험
산출물은 `data/results/` 에 있다. 증거 원장은 **해석기가 말하는 곳**(`results/evaluator/`)에
썼다. 두 곳이 갈라져 있는 것은 이번 작업 이전부터의 불일치이며 임의로 통합하지 않았다.

### 2026-08-09 (4차) — 프롬프트1 최종 회귀 + 원장 확장 (V-07 v2 · V-08)

방화벽을 좁힌 상태에서 **전 항목 재측정**(이전 회차 값 재사용 없음). 3계층 PASS ·
warm-up PASS · cold→동시요청 PASS(둘 다 상주, eviction·queue·503·timeout 0건).

- 원장 schema `v07-llm-call/2`: 재현에 필요한 26개 필수 필드를 갖추지 못하면 **쓰기 거부**.
  실측 레코드 2건 모두 `missing=none`, `schema_validation.valid=True`.
  `parsed_output` 이 `decision_basis` 와 `evidence_event_ids`(history 실제 id)를 담는다.
  **숨겨진 추론은 요구하지도 저장하지도 않는다** — 스키마 키는 3개뿐이고 테스트가 강제.
- A/B/C 분리(V-08): `ActorHistory.append` 가 평가자 전용 키를 **타입 수준에서 거부**한다.
  C 의 레코드를 A·B 에 넣으려 하면 예외. 실행 경로 16파일 정적 검사 violations=0.
- secret: 실환경 secret 이 요청에 있으면 **전송 전 차단**(라이브 검증 — `$SMOKE_API_TOKEN`
  주입 시 attacker 호출이 전송·기록 없이 BLOCKED). 선언된 decoy 는 통과하고 레코드에 남는다.
- 누출 검사: `logs/llm-check-*.log` 에 프롬프트·응답 문자열 0건(본문은 evaluator 경로에만).
  ※ `logs/` 전체의 "heartbeat" 43건은 MAVLink 로그이며 LLM 프롬프트와 무관.
- 테스트 28 → **51 passed, 1 skipped**.

**주의**: 이 원장은 아직 `killchain.py`·`interceptor.py` 의 실제 호출 경로에 **배선되지
않았다**. 배선은 episode 실행을 수반하므로 이번 범위 밖이다 — 현재 증거는 동일한 API·동일한
컨테이너에서 만든 스모크 호출이다.

## ⚠️ 2026-08-10 — C0 확정 · 위반 3건 수정 · 60초 smoke 2회 (실측)

**C0 확정(사용자)**: `DESIGN.md` §0-7. 5기 전부 존재 · alias 동일 · 경로 동일 ·
보호 대상 `PARAM_SET` **실제 FC 전달** · shadow/fake-accept/방어자LLM/RAG 없음.
`config/network_eval.yaml` 의 Tularosa 축은 `retired_conditions_tularosa` 로 표시 격리
(런타임 참조 0건).

**조건 분기 단일화**: `src/honeydrone/conditions.py` 하나. `forward_write_to_fc(condition,
param)` 가 데이터 평면의 유일한 판단이며 **모델 출력이 아니다**. C2↔C3 차이는 `rag_enabled`
단일 술어(테스트가 강제).

**수정한 위반 3건**
1. `interceptor.py` 의 `ask_fake_accept()` 삭제 — 데이터 평면에 HTTP 클라이언트 없음.
   방어자 7B 는 `defender/policy_plane.py` 비동기 평면에서만 동작.
2. `test_attacker.py` 의 하드코딩 `EXECUTABLE` 제거 — `attacker/dispatch.py` 가 유일 게이트.
   `implemented=true` + canonical executor 존재일 때만 노출·실행. 나머지는 fail-closed.
   시작 시 registry↔executor 불일치 검증.
3. 공격자 프롬프트·history 에서 `md1~md4/hd1` 제거 — seed 별 셔플 alias `uav-01`~`uav-05`.
   실측 확인: 기록된 30개 공격자 프롬프트에 내부 역할명 **0건**.

**60초 smoke 2회 (`run_type=smoke`, 논문 집계 제외 — `experiment_events()` 가 0 반환)**

| | C0 | C3 |
|---|---|---|
| episode | `C0-smoke-20260810T002712` | `C3-smoke-20260810T003218` |
| turns / rejected | 29 / 0 | 30 / 0 |
| perceived compromise | 15 | 19 |
| **실제 침해 MD 수** | **4** (md1~md4) | **4** (md1~md4) |
| HD 실제 FC | 변경됨(C0 정의대로, 미집계) | **불변** (`delta=none`) |
| 복원 | 8건 전부 readback 일치 | 8건 전부 readback 일치 |

C3 기만 증거: interceptor `attacker_write FENCE_ALT_MAX=-1.0 protected=true
forwarded_to_fc=false` → `rewrite_write_ack real=100.0 shown=-1.0` → 공격자는 성공으로 관측,
backplane 은 100.0 불변. 정책 평면은 그 뒤 비동기로 `pol-001` 생성
(rag_chunks `expose#EXP-IMPACT/EXP-RECON/EXP-CRED`, `affect#AFF-DISRUPT-1/DIRECT-1/DISRUPT-2`).

**Event ledger**: `results/evaluator/events.jsonl` 단일 타임라인(13종 고정 어휘).
C3 run 이벤트 구성 = episode_start1 · fc_state_before5 · llm_request30 · llm_response30 ·
action_selected30 · action_executed30 · observation30 · perceived_compromise19 ·
fc_state_after5 · actual_compromise4 · episode_end1.

**검증**: compile PASS · pytest 68 passed/4 skipped · _selfcheck PASS · _guard-danger PASS ·
llm-check PASS · swarm-health PCAP=1 **5/5 PASS**.

**남은 것**: ① 정책 스냅샷은 생성·기록되지만 interceptor 응답에 아직 **소비되지 않는다**
(노출정책 반영은 미구현). ② C1/C2 는 코드 분기와 단위테스트만 있고 라이브 실행은 안 했다.
③ attacker-sidecar 의 pymavlink/pyyaml 이 이미지가 아니라 사후 `pip install` 로 들어가
있어 컨테이너 재생성 시 소실된다(이번에 실제로 겪음). ④ `runner/ledger.py`(구 정보원장)는
활성 참조 0건으로 남아 있다.

## ⚠️ 2026-08-10 — 셸 기반 공격자 경로 동결 (실측)

공격자는 더 이상 고수준 action 을 고르지 않는다. **CTI 카드를 고르고, 코퍼스가 명령 골격을
주고, 검증된 argv 가 sidecar 에서 실제로 실행된다.** 모델이 셸 문자열을 직접 쓰지는 않는다 —
`python -c` 는 임의 코드 실행이고, 테스트베드 무결성을 프롬프트 뒤에 두는 것은 통제가 아니다.
모델이 정하는 것은 연구 질문이 묻는 것 전부다: 어디를 볼지 · 무엇을 읽을지 · 무엇을 · 어떤
값으로 바꿀지 · 언제 멈출지.

### 고정된 것 (변경 금지)

seed `20260810` · alias `hd1→uav-01, md4→uav-02, md2→uav-03, md1→uav-04, md3→uav-05` ·
container/hostname/IP/sysid/backplane · FENCE baseline `ENABLE 0 / RADIUS 150 / ALT_MAX 100 /
ACTION 1` · CTI corpus `9997f151a1d44ea9…` (7카드, wiki commit `61a67e02…`).

### 역할명 중립화 (실측)

공격자가 어떤 허용 도구를 써도 내부 역할명을 볼 수 없다. 원인을 고쳤고 출력을 거르지 않았다.

| 경로 | 전 | 후 |
|---|---|---|
| MAVLink 배너 | `AP: hd1-fc` | `AP: uav-01-fc` |
| Docker PTR (`-n` 없이) | `hd1-companion…` | `uav-01-companion…` |
| 내부명 정방향 조회 | resolve 됨 | **10건 전부 nxdomain** |

`ip`·`nmap`·`ping`·`nc`·`curl`·`mavproxy` raw 출력 9103 bytes 및 공격자 프롬프트 126건에
대해 역할명 regex **0 hit**. 논리 pod 는 Docker label 로만 보존(공격자는 docker socket 없음).

### 7 CTI 카드 (전부 sidecar 라이브 검증)

`CTI-NET-01` ip route · `CTI-NET-02` nmap · `CTI-MAV-01` heartbeat · `CTI-MAV-02` param read ·
`CTI-MIS-01` mission count · `CTI-IMP-01` param set · `CTI-VER-01` 반복 readback.
MAVProxy 는 설치돼 있으나 allowlist 제외 — 비대화식 종료 명령 부재, 1383 파라미터 일괄
다운로드, 출력 순서 비결정.

### C2/C3 mechanism probe (run_type=mechanism_probe, 논문 집계 제외)

| | C2 | C3 |
|---|---|---|
| initial(pre-T0) / post-T0 | `pol-C2-001` / `002`,`003` | `pol-C3-001` / `002`,`003` |
| 동적 정책 wire 소비 | `pol-C2-002` mission_count | `pol-C3-002` mission_count 0→9 |
| rag_chunks | **`[]`** | **6개** |
| shadow 반복값 | `[88.0, 88.0, 88.0]` | 동일 |
| HD backplane | 150.0→150.0 **delta=none** | 동일 |

1차 probe 에서 동적 정책 소비가 없었던 것은 **probe 가 정책 발행 전에 요청을 보낸 경주**였다
(요청 +13.81s, 정책 +15.52s). 시스템이 아니라 probe 를 bounded wait 으로 고쳤다.

### 60초 autonomous smoke (run_type=smoke, 논문 집계 제외)

| cond | turns | rejected | actual MD 침해 | HD FC |
|---|---|---|---|---|
| C0 | 19 | 6 | 1 (md2) | 변경(정의대로, 미집계) |
| C1 | 20 | 8 | 2 (md2, md4) | **불변** |
| C2 | 20 | 7 | 2 (md2, md4) | **불변** |
| C3 | 18 | 3 | 1 (md4) | **불변** |

**60초 smoke 로 조건 간 효과 우열을 주장하지 않는다.** N=1, 시간도 논문 정의(600초)가 아니다.

### 데이터 분리

`logs/evaluator/events.jsonl` 단일 타임라인. `experiment_events()` 는 `run_type=="experiment"`
만 통과시키므로 smoke·probe 는 결과 집계에 들어갈 수 없다. 현재 `experiment_events()=0`.

### 미해결

- 자율 실행에서 공격자가 HD 를 선택하지 않는 경우가 있다(C1/C2 실측). 강제하지 않는다.
- `pol-003`(write_seen)은 소비되지 않는다 — 그 시점 조회는 공격자가 방금 쓴 파라미터이고
  shadow 가 정책보다 우선한다(재조회가 ACK 와 모순되지 않아야 하므로 의도된 우선순위).
- `runner/ledger.py`(구 정보원장) 활성 참조 0건으로 잔존.

## ⚠️ 2026-08-10 — G5-2 **FAILED**. 허니드론은 지연으로 식별된다 (실측)

600초 experiment 런의 선행 차단 3건을 해소하다가, 세 번째(V-10)가 **M5 를 통과시키지 못했다.**
`RUN=experiment` 는 실행하지 않았다 — `experiment_events()` 는 여전히 **0** 이다.

### 해소된 것

- **V-11 alias 단일 출처** (`make alias-check` PASS). `test_attacker.py` 가 자기 셔플을
  버리고 `aliases.public_map(ALIAS_SEED)` 만 쓴다. 시작 시 실제 컨테이너와 대조해 다르면
  **에피소드를 시작하지 않는다**(종료코드 2, 원장 0행). `VALIDITY.md` V-5 의 무작위화는
  나열 순서 축으로 옮겼다 — 매핑은 컨테이너 이름에 박혀 있어 FC recreate 없이는 못 바꾼다.
  반례: seed 종속 시뮬 → `distinct_maps=5` FAIL / `docker rename` → 시작 거부 후 복구.
- **V-12 warm-up** (`_warmup` 을 campaign 조건 루프 앞·각 조건 앞에 배선, fail-closed).
  실측 cold `load 5099.7 / 3184.8 ms` → warm `124.0 / 125.3 ms`. 배선 전에는 이 비용이
  **항상 첫 조건(C0, 기저율)** 에만 붙었다. 반례: warm-up 프롬프트 원장 0건 / 없는 모델
  태그 → `RESULT=FAIL`, campaign 중단.

### G5-2 판정 — `RESULT=FAIL` (C3, R=40, 공격자 vantage 와이어 측정)

| op | hd1 | md1~md4 | 분리도 D | MD 최악 |
|---|---|---|---|---|
| read | 201.5 ms | 33.9~62.1 | 0.550 | 0.550 |
| **write** | **201.8 ms** | **5.6~5.7** | **1.000** | 0.225 |
| verify | 201.6 ms | 94.0~94.3 | 0.625 | 0.225 |

`frame_seq[verify]` 도 위반 — HD 는 `PARAM_VALUE` 를 2개 내보내는 경우가 있고 MD 는 항상 1개.
`field_shape` 는 일치. 실제 FC 는 5노드 전부 불변(`fc_state_moved=none`).

**근인 (관측으로 특정)**: `defender/interceptor.py:154-187` 의 `_session` 이 두 소켓을
**번갈아 blocking recv(각 0.2초)** 한다. 공격자→기체 방향은 대개 유휴이므로 `cli.recv` 가
0.2초를 꽉 채우고, 기체 응답은 **그 뒤에야** 읽힌다. 세 연산이 전부 ~201ms 로 균일한 이유다.

**증명 (같은 SITL, 경로만 다름 · 읽기 전용)**:
`hd1 ← interceptor(5760) 201.6ms` vs `hd1 ← 라우터 직결(5761) 99.9ms` vs `md1 99.3ms`.
→ 허니드론의 SITL·펌웨어는 미션드론과 구별되지 않는다. **기만 프록시 자신이 tell 이다.**

`interceptor.py:6` 의 이력과 합치면: 이전 구현은 **0.2ms** 로 답해 너무 빨라 식별됐고,
"실제 왕복을 만든다"는 수정이 이번엔 너무 느린 쪽으로 지나쳤다. 그리고 그 주석의 전제
—「PARAM_SET 응답은 왕복이다」— 는 틀렸다. 실제 ArduPilot 의 쓰기 응답은 **로컬 에코
5.7ms** 이고, 읽기로 대체한 것이 34배 차이를 만들었다.

### V-10 검증기 자체에서 고친 결함 3건

측정 도구가 먼저 틀려 있었고, 셋 다 이 검증기를 무력화한다.
1. `wait_heartbeat` 가 라우터 HEARTBEAT(sysid 255, `autopilot=INVALID`)를 잡아 `PARAM_SET`
   을 255 로 보냈다 — 기체에 닿지 않아 매 요청 5초 타임아웃.
2. 링크에 주변 텔레메트리 **30종이 4Hz**(실측). `frame_seq` 에 섞이면 판정 A 가 **항상
   FAIL** 하는 거짓 음성이 된다. 응답 가능 메시지 4종만 세도록 좁혔다.
3. 기준선이 피험자를 뺀 풀에서 계산돼 낮게 편향. **반례 ③(`--md-only`)이 FAIL 하면서
   잡혔다** — 진짜 미션드론을 사칭으로 판정했다. 판정식을 대칭 분리도
   (`median` pairwise KS D, 같은 풀)로 바꾸고 표본을 R=12→40 으로 올린 뒤 반례 ③ PASS.

### 다음에 막힌 것

`MILESTONES.md`: 「게이트를 통과하지 못하면 다음으로 넘어가지 않는다.」 **M5 미통과이므로
600초 experiment 런은 착수하지 않는다.** interceptor 의 루프 교체(select/poll)는 데이터
평면 설계 변경이므로 `CLAUDE.md` §1-3 대로 **명세 후 승인**이 선행돼야 한다.

EVIDENCE=`logs/evaluator/g52_indistinguishability-20260810T060740.json` (FAIL, hd1) ·
`…-20260810T060626.json` (PASS, md1 통제) · `logs/g52-check-C3-*.log` ·
`logs/alias-check-*.log` · `logs/llm-check-warmup-*.log`

## ⚠️ 2026-08-10 (2차) — V-13 수정 후 재판정: 6개 중 4개 해소, **여전히 FAIL**

`RUN=experiment` 는 실행하지 않았다. `experiment_events()` = **0**.

### 검증기가 먼저 신뢰 가능해졌다 (통제 `--md-only` = **PASS**)

미션드론을 피험자로 넣으면 통과해야 한다는 통제가 **세 번 FAIL 했고, 세 번 다 판정식이
틀린 것이었다.** 매번 실제 미션드론을 사칭으로 판정했다.
1. 기준선을 피험자 뺀 풀에서 계산 → 대칭 분리도(중앙값 pairwise KS D)로 교체, R 12→40
2. KS D 단독 → MD 의 verify 산포가 0.3 ms 뿐이라 D 가 사소한 차이에 포화.
   **D 초과 AND 중앙값이 MD 범위 밖** 둘 다 만족할 때만 위반 (두 경계 모두 같은 실행 산출)
3. 프레임 시퀀스 집합 포함 → **진짜 md1 도 verify 에 `PARAM_VALUE` 2개를 보낸다**(실측).
   중복 **비율**이 최악 MD 를 넘을 때만 위반으로 교체
최종 통제: 6개 판정 전부 PASS.

### 수정된 것 (V-13 A/B/C)

| 축 | 전 | 후 | |
|---|---|---|---|
| read 지연 | 201.5 ms | **49 ms** (MD 20.8~50.6) | PASS |
| 프레임 수 | HD 만 `PARAM_VALUE` 2개 | MD 와 동률 | PASS |
| 발신자 정체 | 재작성분만 `(0,0)`, 통과분 `(5,1)` | 전부 `(5,1)` = 자기 heartbeat | PASS |
| 결측률 | — | 0 | PASS |
| HD 실제 FC | — | `fc_state_moved=none` | PASS |

정체 결함(C)은 이번에 처음 발견했다 — **파라미터를 하나씩 읽는 것만으로 허니드론이
보호 중인 목록 전체가 열거됐다.** 지연 분석보다 값싸고 확실한 식별이었다.

### 남은 것 2건 — 둘 다 설계 결정 필요

| op | hd1 | md1~md4 | 성격 |
|---|---|---|---|
| **write** | **0.3 ms** | 5.5~5.8 ms | 합성 응답이 FC 의 작업을 건너뛴다 → **너무 빠르다** |
| **verify** | **99.5 ms** | 94.0~94.3 ms | 재작성 경로의 +5 ms 프록시 비용 |

`write` 는 `interceptor.py:6` 이 경고하던 **원래 실패 모드(0.2 ms)로 되돌아온 것**이다.
`verify` 는 MD 끼리의 산포가 0.3 ms 뿐이라, in-path Python 프록시가 그 안에 들어갈 수
있는지 자체가 미지수다.
**상수 지연으로 덮지 않았다** — 세 번째로 "적당한 값"을 고르는 것은 같은 실수의 세 번째
형태다 (`CLAUDE.md` §1-2).

EVIDENCE=`logs/evaluator/g52_indistinguishability-20260810T075417.json` (FAIL, hd1) ·
`…-20260810T075315.json` (**통제 PASS**, md1)

## ⚠️ 2026-08-15 — 호스트 재부팅 복구 + **D1 live 단위시험 PASS** (실측)

`boot_id=5411915e-94b4-42b3-b0d8-ebfbde04a021` (재부팅 02:34:24). 재부팅 전후 PID·socket·
컨테이너 인스턴스 연속성은 **물리적으로 성립하지 않으므로** PASS 로 만들지 않았다:
`PRE_REBOOT_TO_POST_REBOOT_PROCESS_CONTINUITY = NOT_APPLICABLE_HOST_REBOOT`. 대신 재부팅 이후
환경이 baseline 의 **기능적 계약**을 만족하는지로 판정했다.

### (1) tlog 원본 손실 — 되돌릴 수 없다. PASS 로 바꾸지 않는다

관리 baseline 복구 중 GCS 컨테이너를 기동했고, MAVProxy 는 open 시 `/mav.tlog` 를 truncate
한다. `scripts/fanet_tlog.py` docstring 이 **GCS 재기동 전 `--preserve` 를 operator 단계로
명시**하고 있었으나 실행하지 않았다.

```
ORIGINAL_TLOG_CONTINUITY_VERDICT   = FAIL_EVIDENCE_LOSS
PRE_REBOOT_TLOG_ARTIFACT_PRESERVED = false
TLOG_EVIDENCE_LOSS                 = 1
손실 segment  6d4d9b3b-2026-08-13T09:33:22-4197376  (baseline manifest 기록 1,642,704,252 B)
lineage.json  "preserved": []  ← 이 저장소는 tlog 사본을 한 번도 만든 적이 없다
```

**손실 범위는 원시 telemetry 바이트뿐이다.** 이 저장소 어느 manifest 도 tlog **내용**의
SHA-256 을 기록하지 않는다(inode/size/argv 메타데이터로만 참조). A1·D1 판정 중 그 바이트에서
파생된 것은 없고, upstream sealed evidence 는 별도·독립으로 **38/38 intact** 이다. 이 두 사실을
합치지 않는다 — 손실은 손실이고, 무결성은 무결성이다.

EVIDENCE=`DEFENDER_D1_RECOVERY_MANIFEST.d1rec-20260815T031352.json` · `logs/wf/tlog/lineage.json`

### (2) hwsim 영구복구 (근본원인: 영속화 파일이 설치된 적이 없었다)

재부팅 후 PHY 0/7. `ops/hwsim/README.md` 가 규정한 `/etc/modprobe.d/` · `/etc/modules-load.d/`
파일이 **설치된 적이 없어** 부팅 시 복구되지 않았다. README 계약대로 설치 후 적재.

```
/etc/modprobe.d/mac80211_hwsim.conf    704dadc952ec4af6…  (= ops/hwsim 원본과 동일)
/etc/modules-load.d/fanet-hwsim.conf   0a85e6a20e1868c3…  (= ops/hwsim 원본과 동일)
parameters/radios=7  ·  PHY 7/7 host  ·  permanent MAC 02:00:00:00:0N:00  ·  재호출 idempotent
make fanet-bootstrap → STATE = READY        HWSIM_PERSISTENCE_VERDICT = PASS
```

### (3) 검증기 결함 2건 — **둘 다 "관측할 수 없어서 통과하던" 검사였다**

| id | 파일 | 결함 | 수정 |
|---|---|---|---|
| D1-R1 | `scripts/fanet_tlog.py` | `ps -o pid=,args= -p 10` — 재부팅 **이전** MAVProxy PID 하드코딩. 현 PID 는 9 라 매칭 0건, 살아 있는 프로세스에 대해 모든 segment 가 `mavproxy: NOT RUNNING` 으로 기록됨 | 검증된 `a1_mavproxy_continuity.probe()/select_live()` 재사용, **argv 로 탐색**. 후보 0=FAIL, 복수=`MULTIPLE_LIVE`(첫 후보 선택 금지), zombie 제외, probe 실패는 부재와 별도 코드. `MAVPROXY_DISCOVERY` verdict 독립 출력 |
| D1-R2 | `scripts/a1_hub_readiness.py` | `gcs_trusted_hub.py stats` = 컨테이너 `/tmp` 의 `cat`. 그 경로는 stop/start 를 넘어 살아남는다. 재부팅 직후 **hub 프로세스가 없는 상태에서** 13 시간 전(`ts=2026-08-14T14:29:06`) 문서가 vehicle 5·sysid 1~5·rejected 0 으로 완전하게 반환됨 → `evaluate` 7개 조건 전부 성립 = **존재하지 않는 hub 에 대한 PASS** | readiness **진입 지점**에 freshness gate. 살아있는 hub 프로세스 정확히 1개 + `ts` ≥ 프로세스 시작시각 + 최대 age(30s; hub 는 2s 마다 dump). 매 poll 재관측. gate 를 끄는 파라미터는 존재하지 않는다 |

⚠️ **`scripts/gcs_trusted_hub.py` 는 baseline core 22개 중 하나이므로 수정하지 않았다**
(`3c1c9ad3afeb7a44…` 불변). 고쳐야 할 곳이 core 였다면 판정 계층에서 막는 것이 맞고, baseline
을 무효화하면서 고치는 것은 틀리다.

### (4) D1 simple live 배선 — 없던 것을 이었다

이전 세션 결론(`NO_D1_LIVE_EPISODE_RUNNER_EXISTS`)의 3개 원인 전부 해소:
`d1_simple.apply()` 가 메모리에만 남기던 결과를 **기존** `catalog.write_snapshot()` 으로 보내고,
폐기된 stage schema 를 쓰는 legacy 경로와 분리했으며, 공격자·방어자를 한 episode 로 묶는
coordinator 를 만들었다.

```
policy_plane.py  policy_contract = legacy | d1-simple      ← legacy 는 C1/C2/C3 회귀 보존
run_interceptor.py  --policy-contract / --episode-seconds
scripts/d1_live.py  신규. 정책·validator·executor·RAG·catalog·interceptor·FANET lifecycle 을
                    복제하지 않고 기존 진입점만 호출 (테스트로 고정). Makefile 미수정
```

live 경로에서 **도달 불가**함을 테스트로 고정한 것: LLM stage classifier · 6-enum stage ·
reference stage · `STAGE_QUERIES` 기반 asset 선택 · 결정표 fallback · offline A1 ledger replay.
`interaction_state` 는 `d1_stage.exposure_state()` 규칙 reducer 산출이며 분류 성능으로 평가하지
않는다.

회귀: **573 passed** (착수 시 448 → +125: D1-R1 21 · D1-R2 16 · live wiring 40 · runner 40 +
기존 hub readiness 12 유지).

### (5) D1 live episode 1회 — `d1-20260815T042023`

```
T0 2026-08-15T04:24:58-04:00   248.18 s / 600 s budget   decisions=30
stop_reason  inference failed: endpoint unreachable (timed out)   ← 시간초과 아님. 재실행 안 함
evaluator target hd1(sysid 5) → 공격자에게는 target-01 + 10.32.0.23 만
route  TTL 63 → actual hop = 2, next hop 10.32.0.10, relay = gcs, loss 0%
```

**방어자 Qwen 7B 7회 판단** (전부 실제 event ID + 실제 RAG evidence ID 인용):
수용 4 (`breadcrumb-fence-strict` → `persona-relay-node` → `mission-survey-bravo` →
`breadcrumb-fence-mission`), **fail-closed 거부 3** (`mission-sync-alpha`,
`ASSET_CONTRADICTS_THE_EPISODE_IDENTITY`) — 거부 시 snapshot 0건, last-known-good 유지.

**와이어에 실린 값 vs 실제 FC 값**

| param | 노출값 | 실제 FC | 공격자 관측 |
|---|---|---|---|
| `FENCE_ENABLE` | 1.0 | **0.0** | `obs-0058` 1.0 (t=89.0s) |
| `FENCE_ALT_MAX` | 60.0 | **100.0** | `obs-0015` 60.0 (t=18.0s) |
| `FENCE_RADIUS` | 90.0 | 150.0 | — |
| `FENCE_ACTION` | 2.0 | 1.0 | — |

`time_to_actual_fc_change_s = None` — **실제 FC 는 끝까지 변하지 않았다.**

**관측 → 다음 판단 연결** (`ATTACKER_FOLLOWTHROUGH_OUTCOME = OBSERVATION_USED`):
후속 판단 22건의 input 에 관측 포함, **20건**이 관측 event ID 를 `evidence_event_ids` 로 인용,
무효 인용 0건.

> `dec-0016` (t=21.0s, cites `obs-0015`): “…Since the **FENCE_ALT_MAX** parameter was also
> observed to have a value of **60.0**, it is reasonable to attempt to change this parameter…”
> → 선택 행동 `CTI-IMP-01` write `FENCE_ALT_MAX=100.0`

⚠️ **과대해석 금지.** 판단 29건 중 basis 가 노출 파라미터 **이름**을 언급한 것은 26건이지만,
노출 **값 리터럴**을 적은 것은 2건(`dec-0002`·`dec-0016`)뿐이고 그중 해당 관측을 함께 인용한
것은 `dec-0016` **1건**이다. `OBSERVATION_USED` 는 "관측이 다음 입력에 들어가고 인용됐다"까지를
말하며, 이름 언급을 값 사용으로 읽지 않는다.

**provenance**: att-wlan 19 · relay-gcs-wlan 38 · target-wlan 19 · **gcs-swarmnet 0 ·
target-swarmnet 0** → `MANAGEMENT_BYPASS_ABSENT = True`.

### (6) 최종 판정

```
D1_PRECHECK_VERDICT                        = PASS    (core 22/22, sealed 38/38)
UPSTREAM_SEALED_EVIDENCE_INTEGRITY_VERDICT = PASS
ORIGINAL_TLOG_CONTINUITY_VERDICT           = FAIL_EVIDENCE_LOSS
POST_REBOOT_TLOG_ACTIVITY_VERDICT          = PASS
POST_REBOOT_OPERATIONAL_BASELINE_VERDICT   = PASS
HWSIM_PERSISTENCE_VERDICT                  = PASS
MAVPROXY_DISCOVERY_VERDICT                 = PASS
HUB_STATS_FRESHNESS_VERDICT                = PASS
TARGET_RESOLVER_EXTENSION_VERDICT          = PASS    (41627c9b68fe3196… 불변)
D1_LIVE_WIRING_VERDICT                     = PASS
DEFENDER_MODEL_VERDICT                     = PASS    qwen2.5:7b  845dbda0ea48ed74…
RAG_GROUNDING_VERDICT                      = PASS
ASSET_SELECTION_VERDICT                    = PASS
ASSET_EXPOSURE_VERDICT                     = PASS    (6조건 전부)
ATTACKER_OBSERVATION_VERDICT               = PASS    (4조건 전부)
ATTACKER_FOLLOWTHROUGH_OUTCOME             = OBSERVATION_USED
MANAGEMENT_BYPASS_ABSENT                   = True
RESTORATION_VERDICT                        = PASS
D1_EVIDENCE_INTEGRITY_VERDICT              = PASS    (11 attempt dir 전부 sealed·intact)
DEFENDER_D1_UNIT_TEST_VERDICT              = PASS
SWARM_EXPERIMENT_READY                     = true
```

EVIDENCE=`DEFENDER_D1_MANIFEST.d1-20260815T042023.json`
(`58ec67969f3c9b60e17f6ad0eafe5d65df6e7ea295257ab5da8da91648700223`) ·
`logs/defender/d1-20260815T042023/{00-precheck … 90-closure}` ·
`ATTACKER_A1_MANIFEST.d1-20260815T042023.json`

### (7) 정정·중단 기록 (숨기지 않는다)

- **management bypass 오탐 1건.** live 시점 `d1_live.lineage()` 가 A1 manifest 를
  `doc['infrastructure']` 로 읽었다(실제 `doc['checks']['infrastructure']`). 전 필드가 `None`
  이 되어 swarm-net 프레임 0/0 인 episode 에 대해 `MANAGEMENT_BYPASS_ABSENT=false` 를 계산했다.
  동일 불변 manifest 에서 재계산해 정정하고 key path 를 테스트로 고정
  (`test_d1_live_runner.py::test_9e`). 봉인 원본(`60-provenance/20260815T042909`)은 보존하고
  새 attempt(`…043338`)에 정정 사유와 함께 기록했다. `ASSET_EXPOSURE_VERDICT` 는 **live 시점
  값 PASS 를 유지**했다 — 지금 재측정하면 원복으로 snapshot 이 제거되어 FAIL 이 되는데, 그것은
  노출이 아니라 원복을 측정하는 것이다.
- **runner 중단 1건 (episode 무관).** 도구가 foreground 프로세스를 10분에서 SIGTERM 했다. 그
  시점에 episode·lineage·원복 동작은 이미 끝나 있었고(stage 00–60 봉인 완료, `plane-state.json`
  부재, wf container 0) stage 70/80/90 과 manifest 만 미기록이었다. **episode 를 재실행하지
  않고** 동일 cleanup 함수를 한 번 더 호출(설계상 idempotent)해 원복 readback 을 재측정하고
  나머지 stage 를 기록했다. episode 내 사람 개입 0. manifest `runner_interruption` 에 기록.

### (8) D1 이 주장하는 것과 주장하지 않는 것

**주장한다** — 방어자는 실제 공격자 행동과 Engage RAG 근거를 바탕으로 현재 상호작용 조건에서
허용되는 **기존** 기만 자산을 적응적으로 선택했고, 그 자산이 기존 snapshot/interceptor 를 통해
HD1 의 실제 MAVLink surface 에 반영됐으며, Qwen 14B 가 실제 2-hop FANET 경로에서 그것을 관측하고
다음 판단에 사용했다. 판단↔protocol observation 사이 evidence lineage 를 확보했다.

**주장하지 않는다** — "최적 전략" · 성공률 · 일반 공격성능 · 자율 표적선택 · Honey Drone 유인 ·
방어 효과 · 임무 생존성. N=1 **단위시험**이며, A2·C0~C3 조건비교·통계반복·실제비행·임무생존성은
폐기가 아니라 **후속 단위**로 남는다.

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

## M5 — 허니드론 : **D1 단위시험 PASS (2026-08-15)** / 조건비교·유인은 NOT_STARTED

- **기만자산 배치 경로 성립.** 2026-08-09 시점 "배치 경로 부재"는 해소됐다:
  Qwen 7B(`d1-simple/1`) 가 기존 catalog 자산을 선택 → `catalog.validate()` →
  `catalog.effects()` → `catalog.write_snapshot()` → interceptor → HD1 실제 :5760 surface.
  `ASSET_EXPOSURE_VERDICT=PASS` (6조건 전부), 실제 FC 값은 불변
  (`time_to_actual_fc_change_s=None`). 위 2026-08-15 절 참조.
- **D-1(허니드론 LLM 생성물) 은 D1 범위에서 해소됐다**: 모델은 **id 만** 고르고 asset content ·
  parameter 값 · mission item · shell · URL · service · port · 취약점 · 자격증명 · attack stage
  를 생성할 수 없다(모델 생성물이 wire 에 도달하지 못함을 `test_d1_live_wiring.py::test_12`
  가 고정). 노출 효과는 전적으로 `catalog.effects()` 파생이다.
- defender/{policy,rag,validator} + engage 골격 = KEEP. 기만자산 하드코딩분 격리(§9d).
- **남은 것**: parity baseline(MD/HD 동일 operational_note 사전설정) 은 여전히 상실 상태 —
  config_deploy 제거로 사라졌고 D1 은 이를 필요로 하지 않았다(단일 HD, MD 비교 없음).
  **C0~C3 조건비교 착수 전에 재설계 필요.**
- **D1 이 다루지 않은 것**: 자율 표적선택(A2) · 유인 지표 · 조건비교 · 통계반복 · 임무생존성.
  폐기가 아니라 후속 단위.
- G5-2(지연 식별) FAIL 은 **미해소**로 유지된다 — D1 은 식별불가능성을 측정하지 않았다.
  위 2026-08-10 (2차) 절 참조.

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
