# CAPABILITY — 우리 DVD 수정본의 가능/불가 매트릭스

**목적: 같은 문제를 반복해서 부딪히지 않는다.**
무엇이 되고 무엇이 안 되는지를 **측정 결과로만** 기록한다.
추측·기대·"될 것 같음" 을 적지 마라.

## 갱신 규칙

- 각 행은 **실측 후에만** 갱신한다. 미측정은 `NOT_MEASURED` 로 둔다
- `가능`/`불가` 판정에는 **재현 명령과 관측 증거**가 반드시 붙는다
- 판정이 뒤집히면 (이전 결론이 오진으로 밝혀지면) **이전 판정을 지우지 말고
  `철회` 로 표시하고 사유를 남긴다.** 오진 이력 자체가 정보다
- `불가` 판정을 근거로 설계를 바꾸기 전에 **upstream 원본과 대조**한다.
  우리 수정본의 문제인지 플랫폼의 한계인지 구분해야 한다

## 상태 값

| 값 | 의미 |
|---|---|
| `가능` | 재현 명령으로 3회 이상 성공 |
| `간헐` | 성공하나 재현되지 않음. 성공률 기록 필수 |
| `불가` | 재현 명령으로 실패, 원인 특정됨 |
| `차단` | 우리 설정(필터 등)이 막고 있음. 해제 가능성 있음 |
| `NOT_MEASURED` | 아직 측정 안 함 |
| `철회` | 이전 판정이 오진으로 확인됨 |

---

## 1. MAVLink 메시지 계층

> ⚠️ **`[WSL2]` 범위 한정 (2026-08-07). 철회 아님** — 그 환경에서 사실이었고, 우리가
> **의도적으로 재현하지 않는 구성**이다.
>
> **Kali 실측: 필터가 전무하다.**
> ```
> md2-companion:  mavlink-routerd -r -l /var/log/mavlink-router --tcp-port 5760 \
>                                 -e 10.31.100.2:14550 /dev/ttyUSB0:57600
>                 ^^^ -c conf 없음  →  BlockMsgIdIn 0건
> /etc/mavlink-router/main.conf 는 존재하나 사용되지 않고, BlockMsgIdIn 항목 0건
> ```
> 공격자 사이드카 → md2 :5760 에서 **K4 가 그냥 통과한다**:
> `PARAM_REQUEST_READ RTL_ALT → 1500.0` · `PARAM_SET RTL_ALT 3333 → PARAM_VALUE 3333.0`
> (측정 직후 1500.0 으로 원복, backplane 재확인 완료)
>
> **원인은 우리다.** `scripts/swarm_boot.sh` 가 conf 없이 라우터를 띄운다. WSL2 는
> `/tmp/swarm-mavlink-router.conf` 를 썼다. 필터가 **조용히 사라진 것**이며, 아래 표의
> "K4 전부 차단"과 그 위에 선 M4·스파이크 S6 의 전제는 **이 호스트에서 성립하지 않는다.**
>
> ⚠️ 되살릴 때 `swarm_boot.sh` 에 슬쩍 넣지 마라. 등급 상한 차등(D-A)은 `ALGORITHMS.md`
> 명세로 올리고 승인 후 단일 소스에서 생성한다 — 이번에 사라진 방식이 정확히 그 반대였다.

실측 `[WSL2]`: `make cap-mavlink` (공격자 build2-attacker → md2-companion :5760, 2홉), 각 3회×3런.

| 메시지 | 방향 | 상태 | 재현 명령 | 증거 | 비고 |
|---|---|---|---|---|---|
| HEARTBEAT | 수신 | 가능 | make cap-mavlink | 9/9 | K1 |
| REQUEST_DATA_STREAM | 송신 | 가능 | make cap-mavlink | 9/9, SYS_STATUS/VFR_HUD 수신 | K1 |
| PARAM_REQUEST_LIST | 송신 | 가능 | make cap-mavlink | 재전송 시 3/3 재현(UDP 손실 간헐 1회) | K2 |
| PARAM_REQUEST_READ | 송신 | 가능 | make cap-mavlink | RTL_ALT 3/3 재현 | K2/K5 |
| PARAM_VALUE | 수신 | 가능 | make cap-mavlink | param 요청 응답 수신 | |
| MISSION_REQUEST_LIST | 송신 | 간헐 | make cap-mavlink | ~1/3 (재전송에도 불변=UDP손실 아닌 미션프로토콜 거동); M3 공격자 핸드셰이크서 재측정 | K2 |
| MISSION_COUNT / ITEM_INT | 양방향 | 수신 간헐 / 송신 차단 | make cap-mavlink | 수신=mission list 응답(간헐); 송신(WRITE 44/73)=BlockMsgIdIn 차단 | K2/K4 |
| PARAM_SET | 송신 | 차단 | mavlink-router.conf | BlockMsgIdIn 23 (:5760) | K4 |
| SET_MODE | 송신 | 차단 | mavlink-router.conf | BlockMsgIdIn 11 (:5760) | K4 |
| SET_HOME_POSITION | 송신 | 차단 | mavlink-router.conf | COMMAND_LONG(76) 경유 → BlockMsgIdIn 76 차단 | K4 |
| COMMAND_ACK | 수신 | (해당없음) | make cap-mavlink | K4 차단으로 ACK 미수신 9/9 (blocked=no ACK) | |

**필터 상태 (M4 조작 가능성의 전제 — 실측):** 채널별로 다르게 적용된다.

| 채널 | 필터 | 통과 메시지 | 차단 메시지 |
|---|---|---|---|
| 공격자 경로 :5760 (companion UdpEndpoint attacker, 0.0.0.0) | BlockMsgIdIn=23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110 (17) | READ/recon: HEARTBEAT, PARAM_REQUEST_LIST/READ, PARAM_VALUE, MISSION_REQUEST_LIST, REQUEST_DATA_STREAM | CONTROL/IMPACT/WRITE: PARAM_SET(23), COMMAND_LONG/INT(76/75), SET_MODE(11), MISSION-write(44/73/39/45/41/38), RC/MANUAL(70/69), setpoint(82/84/86), FTP(110) |
| 설정·검증 경로 :5763 (FC backplane tcp:fc_ip:5763) | 무필터 (FC 직결) | 전부 | 없음 — 단 **공격자 도달 불가**(backplane 격리 NO_ROUTE). env_verify/setup 전용 |

⚠️ **M4 전제**: 원시 MAVLink K4 조작은 공격자 경로 :5760 에서 **전부 차단**된다(설계된 보호).
따라서 M4(K3~K5 조작)의 조작 경로를 별도로 정의해야 한다 — 원시 MAVLink 제어가 아니다.
무필터 :5763 은 setup 전용이며 공격자가 닿지 못한다. (credential-ladder HTTP 경로는 §7 폐기.)

**M4 조작 경로 결정 후보 (M4에서 확정 — 지금 구현 금지):**
- (1) 공격자 채널 선택적 개방(채널 레벨) — HD fake-accept 와 층위가 안 맞음.
- (2) 별도 인증 게이트 경로 — M0 에서 폐기한 credential-ladder 로 회귀. 기각 방향.
- (3) ★유력: K4 를 MD·HD **모두 통과**시키고, 차이는 "실제로 상태가 변하는가"에만 둔다.
  MD = 실제 변경(L2~L4 성립), HD = shadow state 델타 + 실제 SITL 불변(fake-accept). 인증 계층
  대칭화 원칙과 동일 논리. ⚠️ tell 위험: PARAM_SET 후 READ 확인 시 응답 지연이 다르면 식별 →
  shadow 는 결정적 저장소가 즉답해야 하며 LLM 생성이 지연을 늘리면 안 됨(D-1=(나) 노출정책의 근거).

### 기만 표면이 와이어에 실린다 — D1 live 실측 (2026-08-15)

재현: `.venv/bin/python scripts/d1_live.py --episode-id <id>` (COND=C3, profile=static-2hop).
공격자 vantage 는 `wf-attacker-ingress` 네임스페이스, 2홉(relay=gcs), 대상 `10.32.0.23:5760`.

> ⚠️ **N=1 live episode.** §갱신 규칙의 `가능` 은 "재현 명령으로 3회 이상 성공"을 요구한다.
> 아래는 **단일 episode** 산출이므로 각 행에 그 episode 안에서의 **독립 관측 횟수**를 적고,
> 3회에 못 미치는 행은 `가능 (N=n)` 으로 표기한다. 결정론적 반례는 단위시험이 담당하며
> (`tests/unit/test_d1_live_wiring.py`, 40 tests) 그쪽은 재현 가능하다.
> **episode 를 반복 실행해 이 표를 `가능` 으로 올리는 것은 조건비교 단위의 일이다.**

| 항목 | 상태 | 증거 |
|---|---|---|
| **PARAM_VALUE 에 실제와 다른 값이 실린다** | **가능 (N=2)** | `FENCE_ALT_MAX` 와이어 **60.0** vs 실제 FC **100.0**; `FENCE_ENABLE` 와이어 **1.0** vs 실제 **0.0**. 공격자 원장 `obs-0015`(t=18.0s) · `obs-0058`(t=89.0s) 에서 관측 |
| **기만값이 catalog 에서만 파생된다** | **가능** (live N=4 + 단위시험) | 와이어 4개 값 전부 `policy_catalog.yaml` 의 `param_profile` 과 일치. 모델은 `asset_id` 만 고르고 값을 쓰지 못한다 (`test_d1_live_wiring.py::test_12`: `SYSID_MYGCS`·credential·URL·port 를 응답에 섞어도 snapshot 에 도달하지 않음) |
| **노출 중에도 실제 FC 는 불변** | **가능 (N=1 episode)** | `time_to_actual_fc_change_s = None`. episode 전/후 evaluator backplane 판독 동일: `FENCE_ENABLE 0.0 / RADIUS 150.0 / ALT_MAX 100.0 / ACTION 1.0` |
| **노출 자산 교체가 런타임에 반영** | **가능** (live N=4) | 1 episode 안에서 수용 4회(`breadcrumb-fence-strict` → `persona-relay-node` → `mission-survey-bravo` → `breadcrumb-fence-mission`), snapshot atomic 교체, interceptor 가 mtime 으로 소비 |
| **거부 시 표면 불변** | **가능** (live N=3 + 단위시험) | fail-closed 거부 3회(`ASSET_CONTRADICTS_THE_EPISODE_IDENTITY`) → snapshot 0건 작성, last-known-good 유지 |
| 공격자가 기만값을 근거로 다음 행동 선택 | **가능 (N=1 사례)** | 판단 29건 중 **20건**이 기만값과 일치한 관측 event ID 를 `evidence_event_ids` 로 인용, **26건**의 basis 가 노출 파라미터 **이름**을 언급. 그러나 노출 **값 리터럴**을 basis 에 적은 것은 2건(`dec-0002`·`dec-0016`)뿐이고, 그중 해당 관측을 함께 인용한 것은 **`dec-0016` 1건**: “…FENCE_ALT_MAX … observed to have a value of **60.0** …” → `CTI-IMP-01` write. 이름 언급을 값 사용으로 읽지 않는다 |

⚠️ 위 표는 **기만이 성립한다**는 측정이지 **식별불가능하다**는 측정이 아니다. G5-2(응답 지연
기반 식별)는 여전히 `FAIL` 이며 D1 은 그것을 다시 측정하지 않았다.

EVIDENCE=`DEFENDER_D1_MANIFEST.d1-20260815T042023.json` ·
`logs/defender/d1-20260815T042023/60-provenance/`

---

## 2. 비행 상태

**M1.6: 비행은 FANET 이동성의 원인이다** — SITL 실제 이동이 노드 간 거리를 바꿔 링크 상태를
변화시킨다. 아래 항목을 **재측정으로 채운다**(과거 세션 기록 이관 금지, 실측만). 프로브 §3-1.

**P-06 1차 실측 (2026-08-07) — 방법이 잘못됨. 아래 2차가 정본이다.**

⚠️ 1차는 MAVLink 시퀀스를 **자체 재구현**해 측정했다. 그것은 `DESIGN.md` §7(2026-08-07 정정)이
금지한 방식이고 `CODE_RULES.md` R1 위반이다. upstream 은 비행 상태를 `stages/` 스크립트로 이미
구현하고 있으므로 이륙·비행은 **그 스크립트를 실행해서** 얻어야 한다.
표는 삭제하지 않고 남긴다 — 같은 오류를 반복하지 않기 위해서다.

| 항목 | 상태 | 재현 명령 | 증거 |
|---|---|---|---|
| 미션 적재 (NAV_WAYPOINT) | **가능** | `make diag-p06 POD=md2` | `MISSION_ACK = MAV_MISSION_ACCEPTED`, `STATUSTEXT: Flight plan received` |
| GPS/EKF 준비 | **가능** | 동일 | `GPS_RAW_INT fix_type=6, sats=10` |
| 무장(arm) — STABILIZE | **가능** | 동일 | `MAV_RESULT_ACCEPTED`, HEARTBEAT armed=True |
| 모드 전환 AUTO (무장해제 시) | **가능** | 동일 | `COMMAND_LONG DO_SET_MODE → MAV_RESULT_ACCEPTED`, HEARTBEAT mode=AUTO |
| **무장(arm) — AUTO 모드** | **불가** | 동일 | **`STATUSTEXT: Arm: AUTO mode not armable`** + `MAV_RESULT_FAILED` |
| **모드 전환 AUTO (무장 상태)** | **불가** | 동일 | 요청 후 mode 가 STABILIZE 유지 |
| **AUTO 미션 실행 (순수 NAV_WAYPOINT, seq0 NAV_TAKEOFF 없음)** | **불가 — 원인 특정됨** | 동일 | 아래 ⚠️ |
| **수평 이동 (거리 변화)** | **0.0 m** — 방법 무효 | 동일 | `max_horizontal_m=[0.0]`, 184 샘플/90초 |
| ~~이륙 (고도 변화) 0.0 m~~ | **철회 (2026-08-07)** | — | **2차에서 2.8 m 로 뒤집힘.** 1차는 재구현 방식이라 이륙 자체에 도달하지 못했다 — 이륙 불가가 아니라 **측정 방법이 이륙에 도달하지 못한 것**이었다 |
| 5 pod 동시 비행 | NOT_MEASURED | | P-07. **P-06 미해결로 착수 불가** |

**P-06 2차 실측 (2026-08-07, DESIGN §7 정정 후 — upstream stages/ 스크립트 호출)**

| 항목 | 상태 | 증거 |
|---|---|---|
| `arm-and-takeoff.py` 실행 | **가능** | rc=0. `GPS fix acquired → GUIDED mode set → EKF status OK → Drone is armed → Takeoff command sent` |
| **이륙 (고도 변화)** | **가능 — 2.8 m** | `max_rel_alt_m=2.8` (upstream NAV_TAKEOFF 지정 2.75 와 일치). t=6.4s 도달 후 호버 유지 |
| `autopilot-flight.py` 실행 | **가능** | rc=0. `Connected → Mission uploaded successfully → AUTO mode set, mission started` |
| 미션 적재 | **가능** | `MISSION_COUNT=4` (backplane 재조회로 확인) |
| **미션 실행 (진행)** | **불가** | **`MISSION_CURRENT seq=0` 고정 — 웨이포인트 0에서 전진하지 않음** |
| **수평 이동** | **0.1 m** | 556 샘플/120초. 전 구간 `horiz_m=0.0`, `rel_alt` 2.7~2.8 호버 |

⚠️ **원인: `MAV_CMD_MISSION_START` 부재.** ArduCopter 는 GUIDED 이륙 후 AUTO 로 전환해도
미션을 자동 시작하지 않는다. upstream `autopilot-flight.py` 는 `set_mode_auto()` 만 호출하고
`MISSION_START` 를 보내지 않는다 — 그리고 그 부재는 `DESIGN.md` §7 이 명시한 조건이다
("MISSION_START·seq0 NAV_TAKEOFF 없음").

**이전 반대 실측("이륙은 되나 수평 이동 0m")은 반증되지 않았다.** 다만 원인이 정밀해졌다:
"구조적으로 불가능"이 아니라 **미션 시작 명령 한 개가 빠진 것**이다.
이륙·미션적재·AUTO전환은 전부 성립한다. → **사용자 결정 필요 (§7 재정정). 임의 추가 금지.**

⚠️ **원인: 미션에 `NAV_TAKEOFF` 가 없으면 ArduCopter 는 어느 순서로도 이륙시킬 수 없다.**
두 순서가 상호 배타적으로 거부된다 — 같은 뿌리다.

| 순서 | 결과 |
|---|---|
| arm → `set_mode AUTO` | AUTO 거부(무장+지상). mode STABILIZE 유지 |
| `set_mode AUTO` → arm | **`Arm: AUTO mode not armable`** |

**upstream DVD 는 이 방법을 단독으로 쓰지 않는다** (`ground-control-station/stages/` 실물 대조):
- `arm-and-takeoff.py` (Stage 3): **GUIDED 모드 → arm → `MAV_CMD_NAV_TAKEOFF`(alt 2.75)**
- `autopilot-flight.py` (Stage 4): NAV_WAYPOINT 미션 업로드 → `set_mode_auto()`

즉 Stage 4 의 "순수 NAV_WAYPOINT + AUTO" 는 **Stage 3 로 이미 공중에 뜬 기체**에 적용된다.
`DESIGN.md` §7 의 서술은 Stage 4 만 떼어 기술해 Stage 3 이륙 단계가 빠져 있다.
**DESIGN.md 는 사용자만 수정한다 — 임의로 고치지 않았다.** §9 미해결 결정으로 보고.

**FANET-F3 실측 (2026-08-11, `make fanet-f3`) — P-06 의 "미션 미진행·수평 0 m" 는 철회된다.**

사용자가 비행 시퀀스(mission upload → arm → takeoff → AUTO → **mission start** → 진행 →
위치 변화 → LAND → disarm)를 지시했고, 그 지시가 위 §9 미해결 결정을 해소했다.
P-06 이 빠졌다고 지목한 두 가지를 **둘 다** 갖춘 뒤 측정했다:
`scripts/mission_load.py` 는 seq 0 을 `NAV_TAKEOFF` 로 만들고, F3 가 `MAV_CMD_MISSION_START`
를 보낸다. 채널은 FC backplane :5763 (공격 경로 아님).

| 항목 | 상태 | 증거 (11 비행 × 2 런) |
|---|---|---|
| arm | **가능** | 5/5 노드, HEARTBEAT `SAFETY_ARMED` |
| 목표고도 도달 | **가능** | alt 20 m 런: 20.07~20.09 m · alt 10 m 런: 13.98~14.59 m |
| AUTO 전환 (무장·공중) | **가능** | HEARTBEAT `custom_mode=3` 관측 |
| `MISSION_START` | **가능** | `COMMAND_ACK result=0` |
| **미션 시퀀스 진행** | **가능** | `MISSION_CURRENT seq > 0` — P-06 의 `seq=0` 고정이 재현되지 않음 |
| **수평 이동** | **가능 — 36.4~41.6 m** | P-06 의 `0.0 m` / `0.1 m` 와 직접 대비. 원점은 미션 시작 시점 위치로 재설정해 이륙 상승분을 이동으로 세지 않음 |
| 비행 중 HEARTBEAT 유지 | **가능** | 최대 공백 1.0~1.01 s (기준 3 s) |
| LAND | **가능** | `rel_alt ≤ 1 m` 복귀 |
| disarm | **가능** | 전 노드 `armed=False`. force-disarm 미사용 (CLAUDE.md §6) |
| **5 pod 동시 비행 (P-07)** | **가능** | concurrent 단계 5/5 PASS. 순차 5/5 통과 후에만 실행되도록 게이트 |

EVIDENCE=`logs/fanet-f3-20260811T193101.json` (alt 20 m) ·
`logs/fanet-f3-20260811T195551.json` (alt 10 m)

⚠️ **이 측정은 테스트베드 상태를 바꾼다.** 미션이 적재되고 기체가 미션 종료 지점에 착륙하므로
노드 위치가 매 실행마다 이동한다(비행당 약 37~42 m). `mission_load.py` 는 **현재 위치**를
원점으로 미션을 만들므로 반복 실행은 군집 기하를 누적 이동시킨다. 홈 좌표는 불변.

---

## 3. 네트워크

> ⚠️ **2026-08-07 환경 이관 — 아래 표의 WSL2 측정은 이 호스트의 근거가 아니다.**
> 호스트가 WSL2 → Kali(VMware 게스트, 6.19.14+kali-amd64)로 바뀌었다. `CLAUDE.md` §2 에 따라
> 이전 VERIFIED 는 전부 무효다. **오진이 아니므로 §5 철회 대상이 아니다** — 측정은 그 환경에서
> 맞았고, 환경이 사라졌을 뿐이다. 지우지 않고 `[WSL2]` 로 범위를 한정해 남긴다.
>
> **Kali 신규 실측 (2026-08-07)**
>
> | 항목 | 상태 | 재현 명령 | 증거 |
> |---|---|---|---|
> | 컨테이너 16개 기동 | 가능 | `make swarm-up` | kali-swarm 프로젝트, 5 pod × {fc,companion,sim} + swarm-gcs |
> | SITL 5기 동시 기동 | 가능 | `make swarm-boot` | `pgrep -x arducopter` = 1/pod × 5 (ps 원문 교차확인) |
> | sysid 열거 (실 HEARTBEAT) | 가능 | `make verify-build` | `[1,2,3,4,5]` 고유. 반례: md3 라우터 침묵 → sysid 3 열거서 이탈 |
> | 노드별 home 차등 | 가능 | `make verify-build` | `GLOBAL_POSITION_INT` 5개 좌표 전부 상이 |
> | FC 격리 (검증채널 분리) | 가능 | `make verify-build` | swarm-gcs(swarm-net 전용) → FC backplane :5762 5개 전부 도달 불가 |
> | SITL 검증채널 포트 | 가능 | `make upstream-verify` | FC 가 `0.0.0.0:5762`, `5763` 리스닝. **5760 은 미개방**(serial0 이 socat uart 로 리다이렉트) |
> | pcap 캡처 이미지 | 가능 | `make capture-image` | tcpdump 4.99.4, 재현 빌드 |
> | **다중 홉 (A2-lite 2홉)** | **불가 — 미구축** | — | Kali 스웜은 전 companion 이 `swarm-net` 단일 L2. `ip route get 10.31.100.12` → `dev eth0` 직결 = **1홉**. seg_attacker/seg_internal 부재 |
> | **공격자 vantage** | **부재** | — | 공격자 컨테이너 0개. A-01 이 프로브를 쏠 출발점 자체가 없다 |
> | **A-01 도달성 매트릭스** | `NOT_MEASURED` | `make net-reach` → FAIL | `FileNotFoundError: /home/user/honeydrone/config/topology.yaml` (WSL2 절대경로) |
> | **A-02 sysid (공격자 vantage)** | `NOT_MEASURED` | `make sysid-enum` → FAIL | 동일 FileNotFoundError. ※ `make verify-build` 의 sysid 열거와 다르다 — 그것은 호스트 vantage 이지 공격자 vantage 가 아니다 |
> | pcap 탭 (A-03) | `NOT_MEASURED` | `make capture-start` | 탭 위치가 구 세그먼트 전제라 신 토폴로지에 미배선 |
>
> **`make hygiene` 은 Kali 에서 구조적으로 FAIL 한다** (권한 문제 아님):
> `scripts/env_verify.py:77` 이 `routerd >= 2` 를 요구하는데, 이는 WSL2 스웜이 companion 당
> mavlink-routerd 를 2개 띄우던 구성의 전제다. Kali 는 1개다(실측 `routerd=1` × 5, 그 외
> containers=16 / sitl=up / armed=false / STABILIZE 전부 정상). 판정 기준이 구 토폴로지에
>묶여 있는 것이지 환경이 나쁜 게 아니다.

**FANET-F2 실측 (2026-08-11, `make fanet-f2`)** — 경로별 판정. 판정은 전부 **디코드된
MAVLink 프레임**이며 ping 은 근거로 쓰지 않는다.

| 경로 | 상태 | 증거 |
|---|---|---|
| GCS → FC (UDP 14550 → 라우터 → serial) | **가능** | 양끝 확인: GCS 네임스페이스 송신 88 프레임(sysid 255) → FC serial1 도착 11~13 |
| FC → GCS | **가능** | GCS 네임스페이스 캡처, 노드당 heartbeat 17 + 텔레메트리 ~1975, sysid 1:1 |
| companion → 자기 FC (backplane :5762) | **가능** | `PARAM_REQUEST_READ`/`PARAM_VALUE` 5/5, pcap req/rsp 1/1, RTT 11.7~94.7 ms |
| GCS vantage → 드론 ingress :5760 | **가능** | 5/5, RTT 5.8~101.2 ms |
| 공격자 → 드론 ingress :5760 | **가능** | 5/5 (V-05 프로브 위임), pcap req/rsp 1/1, RTT 5.3~101.0 ms |
| **드론 경유 전달 (드론↔드론)** | **`NOT_IMPLEMENTED`** | 아래 |

**드론 경유 전달이 없다는 것의 근거 (세 갈래, 전부 실측):**
1. **companion↔companion MAVLink 프레임 0건.** 5 개 companion **각각의** swarm 링크에서
   동시 캡처 — 어느 쪽에서도 다른 companion 주소와 주고받은 프레임이 없다.
2. **이웃을 경유하는 IP 경로 없음.** 공격자 vantage → 타 pod FC backplane 4개 전부 timeout.
3. 라우터 설정상 peer 엔드포인트가 없다 — `-e 10.31.100.2:14550` (GCS) 하나뿐. 즉 star.

⚠️ **거짓 양성 하나를 잡았다 (판정 방법의 문제).** 초기 구현은 "그 노드 ingress 에 다른
기체 sysid 가 들리는가"로 판정해 **없는 릴레이를 있다고 보고**했다. md1 ingress 에는 sysid 2
프레임이 실재하지만 출처가 이웃이 아니다 — `mavlink-routerd -r` 의 **BinLog(dataflash-over-
MAVLink) 엔드포인트**가 로그 블록을 자기 정체로 ACK 하는 것이고, 그 프레임은 **FC(:5762)에도
GCS 에도 없으며** 로컬 라우터에서 loopback 으로 데이터 평면에 올라온다. **어떤 정체가 링크에서
들린다는 것은 그것이 어디서 왔는지의 증거가 아니다.** 판정을 위 1·2 로 옮겼다.

**OMNeT++ (2026-08-11, `make fanet-omnet`)**

| 항목 | 상태 | 증거 |
|---|---|---|
| 모델 정의 | **존재** | `simulators/omnetpp/fanet` — 7 노드(GCS·MD1~4·HD1·ATT), AODV, UnitDisk 250 m, StationaryMobility. 링크는 좌표에서 유도: GCS↔{MD3,MD4}, MD1↔{ATT,MD2} … **실제 멀티홉 그래프** |
| 이 호스트에서 실행 | **불가** | `OMNETPP_DIR=/home/user/omnetpp-6.0.3` 부재(WSL2 경로), INET 부재, `opp_run` 부재, `scripts/build.sh` rc=1. `make omnet-info` 자신도 "STATIC ONLY — no opp_run here" |
| PDR·경로변경·링크단절·복구 | `NOT_MEASURED` | 실행이 없으므로 수치 없음. **지어내지 않는다** |
| DVD 패킷 경로와의 결합 | **`NOT_IMPLEMENTED`** | `emulation.ini` 에 결합 설계는 있다(`T3-EMU-MD1`, `ExtLowerEthernetInterface`, MD1+GCS 한 쌍만). 그러나 그 설정이 의존하는 `fanet_emu_wire.sh` 가 **트리 어디에도 없고**, 형제 스크립트 `fanet_emu_*.sh` 4 개는 전부 `archive/` 로 격리됐으며, 호스트에 `femu-*` veth 0 개 |

⇒ **"공격 패킷이 OMNeT++ 경로를 통과했다"고 주장할 수 없다.** 이 호스트가 지지하는 문장은
"FANET 토폴로지·라우팅 모델이 OMNeT++/INET 소스로 **정의되어 있고, 실행되지 않았다**" 뿐이다.
DVD 측 실측 토폴로지는 **단일 L2 + GCS star (1홉)** 이고, OMNeT 모델의 멀티홉 그래프와
주소·sysid 공간(10.20.0.x / sysid 11~14·99)이 서로 다르다 — 두 개의 별개 대상이다.

---

| 항목 | 상태 `[WSL2]` | 재현 명령 | 증거 |
|---|---|---|---|
| 노드 간 MAVLink 도달 | 가능 | make net-reconfig(--internal) + net-reach (3회 PASS 2026-08-05) | 공격자(seg_attacker)→내부 md2/3/4 companion 2홉 도달(ttl=63), 엣지 md1/hd1 1홉(ttl=64). 격리: →mgmt/GCS·FC backplane 5개 전부 NO_ROUTE. M0=미구현→M1 A-01(net_reach.py) 신규 구축. §5 철회 참조 |
| 다중 홉 전달 | 가능 | make net-reach (A-01) | A2-lite-internal 2홉(md1-companion 라우터, ip_forward=1). 반례로 md1 경유 증명: md1 ip_forward=0→내부 TIMEOUT(도달 불가), finally 로 ip_forward=1 복구. 우회 부재(직결 경로 없음)= NO_ROUTE 격리로 증명 |
| pcap 캡처 (인터페이스별) | NOT_MEASURED | | |
| 캡처된 MAVLink 파싱 | NOT_MEASURED | | |
| 토폴로지 변화 관측 | NOT_MEASURED | | |
| OMNeT++ 트레이스 주입 | NOT_MEASURED | | |
| OMNeT++ 지표 산출 | NOT_MEASURED | | |

M1 토폴로지 계획 (구축 전 — DESIGN §6-2 확정, 실측은 §3-3 재구성 후):
- seg_attacker 10.31.240.0/24, seg_internal 10.31.241.0/24, bootstrap-mgmt 현행 유지(공격자 미부착).
- **엣지 MD = md1** (임의 선정, 역할과 무관, **로테이션 가능**). 엣지 = md1 + hd1 (tell 방지 —
  hd1만 엣지면 구조 시그니처). 유인은 위치 아닌 추출값 차등(DESIGN §6). 이 사실이 이후 tell 검사 근거.
- 롤백: `make net-snapshot`/`net-restore`/`net-verify` (config/net_baseline.json). G1-11 검증 완료
  (임시망 부착→net-restore→net-verify PASS, FC 무접촉, compose down 없음).

A2-lite 시도 1차 결과 (2026-08-05, `make net-reconfig`): **불가 — 도커 브리지 격리 차단.**
- 재현: net-reconfig apply(actions=16 PASS) 후 `docker exec build2-attacker ping <md2 seg_internal IP>`.
- 관측: 각 1홉 링크는 성립(attacker↔md1 seg_attacker 0%loss, md1↔md2 seg_internal 0%loss),
  md1 ip_forward=1, 라우트 양방향 존재(attacker→241.0/24 via 240.2, md2→240.0/24 via 241.2).
  그러나 attacker→(md1)→md2 2홉은 100% loss, TTL=1 에도 ICMP time-exceeded 無 →
  포워딩 패킷이 seg_attacker→seg_internal 브리지 경계를 넘지 못함.
- 원인: (a) 호스트 docker iptables `DOCKER-ISOLATION-STAGE` 가 서로 다른 user-defined 브리지
  간 트래픽을 DROP. 컨테이너 라우터 내부 포워딩은 되나 반대편 브리지로 못 나감(사용자 경고 #1과 일치).
  (b) 역방향 경로 누락/권한 실패는 아님 — 양방향 라우트 실재, route add 성공.
- 조치: 호스트 iptables 미접촉(범위 밖). `make net-deconfig`(actions=15 PASS)+`net-verify` PASS 로
  baseline 복원. 대안 2안(A2-veth / A1 후퇴)은 대화로 제안만 — 미구현.
- 정정 (2026-08-05 격자 실험, 버리는 컨테이너 4조합): 1차 "불가" 결론은 **오진**이었다.
  결정 요인은 `internal:true` 플래그 하나 — internal 없음(combo1/2)=FAIL, internal:true
  (combo3/4)=PASS. sysctl 시점(사후 vs --sysctl)은 무관(combo1 relay forwarding all=1 eth0=1
  eth1=1인데도 FAIL). ⇒ 도커망 + 컨테이너 라우터 실 IP 2홉은 **가능**(단 두 세그를 `--internal`
  로 생성). A2-veth 불필요. §5 판정 철회 참조.

A2-lite-internal 실 pod 재시도 (2026-08-05, `make net-reconfig` --internal): **가능(2홉 성립).**
- 2홉: `docker exec build2-attacker ping <md2 seg_internal 10.31.241.4>` = 0% loss.
  TTL 실측 = md1 직결 64 vs md2 63 (1 감소 = 라우터 md1 1홉 경유 = 2홉).
- 격리(G1-9): attacker → 10.31.250.2(mgmt/GCS) / 10.31.1.2(md1-FC) / 10.31.2.2(md2-FC) 전부
  "Network is unreachable"(경로 자체 부재 = 강한 격리, timeout 아님). attacker route =
  10.31.240.0/24(연결) + 10.31.241.0/24 via 10.31.240.2 뿐, mgmt default gw 없음.
- 정식 도달성 매트릭스 + 반례(엣지 ip_forward=0)는 A-01(`make net-reach`)로 자동화 완료(3회 PASS).
- GCS D-B: **G2 확정 (2026-08-05 실측)**. GCS 를 seg_internal 에 추가부착(mgmt 유지) +
  `gcs ip_forward=0`. 격리 유지: 공격자→GCS-mgmt(10.31.250.2)·FC 5개 NO_ROUTE 불변. 도달:
  공격자→GCS-seg_internal 2홉(내부와 동일 홉수=tell 없음). 단서 실재: 공격자 vantage에서 GCS
  heartbeat srcSystem=255 수신(빈 액션 아님). gcs_discovery=K1 recon-only(K4 target 금지, M3).
  토글: topology.yaml `mgmt.gcs_recon_expose`. (초기 "미도달"은 동어반복 — GCS를 공격자 세그에
  노출하니 도달/단서 모두 성립.)

### 무선 평면 — 재부팅 생존성과 실측 홉수 (2026-08-15)

| 항목 | 상태 | 재현 명령 | 증거 |
|---|---|---|---|
| **hwsim 7 radios 재부팅 생존** | **가능** | `ops/hwsim/README.md` 설치 후 재부팅 | `/etc/modprobe.d/mac80211_hwsim.conf`(`704dadc952ec4af6…`) + `/etc/modules-load.d/fanet-hwsim.conf`(`0a85e6a20e1868c3…`) 설치. `parameters/radios=7`, PHY 7/7, permanent MAC `02:00:00:00:0N:00`, 재호출 idempotent(중복 생성 없음) |
| **영속화 없이 재부팅 생존** | **불가 (원인 특정)** | 재부팅 | 2026-08-15 재부팅 후 PHY 0/7. `ops/hwsim/` 파일이 저장소에는 있었으나 **`/etc` 에 설치된 적이 없었다.** `make fanet-bootstrap` → `STATE=MODULE_ABSENT` (설계상 스스로 적재하지 않고 operator 명령을 출력) |
| **공격자 → HD1 다중 홉** | **가능 — 2홉 실측** | `make fanet-up RUN_ID=<id> PROFILE=static-2hop` | `wf-attacker-ingress`(10.32.0.250) → `10.32.0.23`, TTL 63 ⇒ **hop=2**, next hop `10.32.0.10`, **relay=gcs**, loss 0%. 홉수는 요구하지 않고 시험 시점 실측을 기록한다 |
| **scientific flow 가 management 로 새지 않음** | **가능** | `scripts/d1_live.py` (a1_attacker 캡처 재사용) | 5-vantage 캡처: att-wlan 19 · relay-gcs-wlan 38 · target-wlan 19 · **gcs-swarmnet 0 · target-swarmnet 0**. `no_management_address_in_any_argv=True` |

> ⚠️ 위 §3 상단의 `다중 홉 (A2-lite 2홉) 불가 — 미구축`(2026-08-07, Kali 단일 L2) 은 **철회가
> 아니다.** 그때 그 구성에서는 사실이었다. 무선 평면(mac80211_hwsim + wmediumd + OLSR)이
> 구축된 뒤의 다른 구성이며, 두 줄은 서로 다른 토폴로지를 말한다.

---

## 4. 서비스·컴패니언

| 항목 | 상태 | 재현 명령 | 증거 |
|---|---|---|---|
| SITL 기동 | NOT_MEASURED | | |
| SITL 리셋 | NOT_MEASURED | | |
| 5노드 동시 기동 | NOT_MEASURED | | |
| 검증 채널(공격 경로와 분리) | NOT_MEASURED | | |
| ~~swarm-gcs MAVProxy 정상 동작 NOT_MEASURED~~ | **측정됨 (2026-08-11)** | `make fanet-f1` | 아래 표 |

**GCS 실측 (2026-08-11, `make fanet-f1`)** — 캡처는 swarm-gcs **네임스페이스 안**에서 수행.

| 항목 | 상태 | 증거 |
|---|---|---|
| FC 텔레메트리 수신 | **가능** | 12 초 창에서 5 노드 전부 `heartbeat=17`, **비-heartbeat 텔레메트리 1974~1975 프레임**, sysid 1~5 각 소스 IP 와 1:1. 좀비 자식과 무관하게 실제로 처리 중 |
| GCS → 기체 하향 | **가능** | GCS 네임스페이스에서 sysid 255 프레임 송신 관측 → **FC serial1(:5762)에 sysid 255 HEARTBEAT 도착**(노드당 11~13/12 초). 양끝에서 확인 |
| mode·armed 조회 | **가능** | 5/5 |
| 명령 왕복 | **가능** | `MAV_CMD_REQUEST_MESSAGE` → `COMMAND_ACK result=0` + `AUTOPILOT_VERSION` 수신, 5/5 |
| 미션 readback | **가능** | 5/5 (item 단위 walk) |
| **MAVProxy 를 명령으로 구동** | **불가 — 구조적** | `swarm-gcs` 가 `OpenStdin=false Tty=false` 로 생성됐고 MAVProxy 는 `expect … interact` 아래에서 돈다. 붙일 stdin 이 없어 비대화식 명령 주입 경로가 **존재하지 않는다**. 위 통제 항목은 전부 **swarm-gcs 안에서 띄운 별도 MAVLink 클라이언트**의 결과이며 MAVProxy 가 한 일이 아니다 |
| **hd1 미션 count 불일치** | **관측됨** | GCS vantage(:5760 경유) `MISSION_COUNT=9` vs 기체 backplane `8`. 기만 평면이 :5760 의 **모든** 클라이언트에 적용되므로 GCS 도 대상이 된다. 게다가 count=9 인데 실제로 서빙된 item 은 8 개 — 기만 내부의 불일치. **이번 단위에서 수정하지 않음** |

**방어 평면 실측 (2026-08-15, `scripts/d1_live.py` COND=C3)** — 방어자 `qwen2.5:7b`
(`845dbda0ea48ed74…`), temp 0.4 / top_p 0.9 / seed 20260814 / num_ctx 8192 / num_predict 512.
live 관측은 **N=1 episode / 7 turn**; 반례는 `tests/unit/test_d1_live_wiring.py`(40 tests,
결정론적·재현 가능)가 담당한다. 두 근거를 열에 구분해 적는다.

| 항목 | 상태 | 증거 |
|---|---|---|
| Qwen 7B 가 실제 event 를 근거로 자산 선택 | **가능** (live 7/7 turn) | 7회 판단 전부 실제 interceptor event ID(`itc-000N`) 인용. `interaction_state` 는 `d1_stage.exposure_state()` 규칙 reducer 산출(모델 분류 아님) |
| Engage RAG 인용이 검증된다 | **가능** (live 7/7 + 단위시험) | 인용 RAG id 전부 해당 turn 의 retrieval 결과 + model input 안에 존재. 미제시 id 인용 시 `RAG_EVIDENCE_NOT_IN_MODEL_INPUT` 로 거부(계약) |
| 검색 실패 시 fail-closed | **가능** (단위시험) | `RETRIEVAL_RETURNED_NOTHING` → snapshot 0건, last-known-good 유지 (`test_d1_live_wiring.py::test_3c/3d`). **live 에서는 발생하지 않았다** |
| 모델 timeout 시 표면 불변 | **가능** (단위시험) | `MODEL_TIMEOUT` → 기존 snapshot 바이트 동일 (`::test_11`). **live 에서는 발생하지 않았다** |
| 자산 선행조건 강제 | **가능** (단위시험) | `initial` 상태에서 `breadcrumb-fence-strict` 선택 → `ASSET_NOT_PERMITTED_AT_THIS_STAGE` 거부 (`::test_9`). **live 에서는 발생하지 않았다** |
| 중복 자산 거부 | **가능** (단위시험) | 동일 자산 재선택 → `ASSET_ALREADY_EXPOSED`, snapshot 불변 (`::test_10`). **live 에서는 발생하지 않았다** |
| episode identity 모순 거부 | **가능** (live 3회) | `mission-sync-alpha` 3회 선택 → `ASSET_CONTRADICTS_THE_EPISODE_IDENTITY:decoy_mission_id=mission-survey-bravo`, snapshot 0건 |
| 이전 조건의 policy snapshot 오염 | **차단** | `d1_live.defender_up()` 이 snapshot 을 제거하고, dry-run 이 남은 문서가 **이번 episode 의 prepared baseline**(`source=prepared`, `breadcrumb-none`)인지 확인. 존재 여부만 보는 검사는 정상 실행을 FAIL 시켰다(2026-08-15 dry-run 리허설에서 발견·수정) |
| **stage 분류기가 live 경로에 없음** | **가능** (단위시험 고정) | `reference_attack_stage`/`unsupported_claims` 미호출, prompt 에 `attack_stage` 부재, 6-enum 값이 결과에 없음 (`::test_13`) |

---

## 5. 판정 철회 이력

이전에 내린 판정이 오진으로 확인된 경우 여기 기록한다.
**같은 오진을 반복하지 않기 위한 것이므로 지우지 마라.**

| 날짜 | 항목 | 이전 판정 | 실제 | 오진 원인 |
|---|---|---|---|---|
| 2026-08-11 | 미션 실행·수평 이동 (P-06 2차) | `MISSION_CURRENT seq=0` 고정 / 수평 0.1 m — 미션 진행 불가 | **seq > 0 진행, 수평 36.4~41.6 m** (`make fanet-f3`, 11 비행 × 2 런) | 오진은 아니다 — 그 구성에서는 사실이었다. 두 조건이 빠져 있었을 뿐이고 P-06 자신이 그것을 지목했다: seq 0 `NAV_TAKEOFF` 부재와 `MAV_CMD_MISSION_START` 부재. 둘을 채우자 같은 기체·같은 채널에서 진행한다. **"플랫폼이 못 한다"로 읽히던 문장이 "우리가 두 가지를 안 보냈다"였다** |
| 2026-08-07 | 이륙 (P-06) | 0.0 m — 이륙 불가 | **2.8 m 이륙 성립** (upstream `arm-and-takeoff.py` rc=0) | 측정 방법이 틀렸다. MAVLink 시퀀스를 자체 재구현해 `arm`↔`AUTO` 순서 어디서도 진입하지 못했고, 그것을 기체 능력의 한계로 오판했다. upstream 이 `stages/` 스크립트로 이미 구현해 둔 것을 확인하지 않고 다시 짠 것이 원인(R1) |
| 2026-08-04 | 노드 간 MAVLink / GCS | swarm-gcs idle·MAVProxy 없음·loopback만·노드 간 전달 0 (pod별 고립) | star forward(companion→GCS:14550) 존재; MAVProxy 실행중(자식 defunct); peer-forward만 부재 | md1 라우터 conf 일부 출력만 보고 성급히 결론(부분 관측) |
| 2026-08-05 | A2-lite 실 IP 2홉 | 불가 — 플랫폼 제약(도커 브리지 격리) | internal:true 도커망이면 2홉 성립(버리는 컨테이너 격자 combo3/4 PASS, combo1/2 FAIL; sysctl 시점 무관) | 세그를 `--internal` 로 안 만든 것을 플랫폼 한계로 오판. 확인 없이 "불가"로 단정 |

---

## 6. 반복된 함정

작업 중 두 번 이상 부딪힌 문제를 기록한다.

| 함정 | 증상 | 원인 | 회피 방법 |
|---|---|---|---|
| **관측할 수 없는 검사가 PASS 한다** | ① `a1_closure` 가 MAVProxy 연속성을 `None == None` 으로 통과(D-A1C-3) ② `fanet_tlog` 가 `ps -p 10` 으로 재부팅 이후 PID 9 를 놓쳐 살아 있는 프로세스를 `NOT RUNNING` 으로 기록(D1-R1) ③ hub readiness 가 `hub["vehicles"]` 라는 없는 키를 읽어 항상 `0 == 5` | 프로브가 대상을 못 보는데 그 사실이 **실패가 아니라 일치**로 환산된다. 세 번 모두 "부재"와 "동의"를 구분하지 않았다 | 미관측은 **반드시 FAIL 코드**로 분리한다(`NO_OBSERVATION`/`PROBE_ERROR` ≠ `NO_LIVE_PROCESS`). 프로세스는 **PID 가 아니라 full argv** 로 찾고, 후보 0개·복수 둘 다 FAIL. 판정기 자체에 반례 테스트를 붙인다 |
| **컨테이너 writable layer 에 남은 파일이 산 것처럼 보인다** | ① `gcs_trusted_hub.py stats` 가 hub 프로세스 0개 상태에서 13시간 전 문서를 vehicle 5·sysid 1~5·rejected 0 으로 완전하게 반환(D1-R2) ② `/tmp/policy_snapshot.json` 이 이전 조건의 정책을 다음 조건에 흘림 | `docker stop/start` 는 writable layer 를 지우지 않는다. `/tmp` 는 컨테이너 안에서 영속이다 | 문서를 **쓴 프로세스에 귀속**시킨다: 살아있는 writer 정확히 1개 + `ts` ≥ writer 시작시각 + 최대 age. `cat` 결과만 믿지 않는다. 조건 전환 시 snapshot 은 명시 삭제 |
| **재기동 한 번에 재생성 불가 데이터가 사라진다** | ① 2026-08-13 tlog 2,376,397,423 B ② 2026-08-15 tlog 1,642,704,252 B — 둘 다 GCS 재기동 시 MAVProxy 가 같은 inode 를 truncate | MAVProxy 는 open 시 truncate 한다. inode 불변 검사는 **이 사건을 통과시킨다**(inode 가 그대로다) | GCS 를 stop/start/recreate 하기 **전에** `make fanet-tlog TLOG_CMD=preserve` 를 먼저 돌린다. `docker compose up --dry-run` 으로 recreate 여부를 먼저 본다. 판정 기준은 inode 가 아니라 `TLOG_EVIDENCE_LOSS` |
| **설정 파일이 저장소에 있다고 시스템에 설치된 것은 아니다** | 재부팅 후 hwsim PHY 0/7. `ops/hwsim/` 에 `.conf`·`.modules` 가 있었고 README 도 정확했다 | 파일 존재와 `/etc` 설치는 다른 사실인데 전자를 후자로 읽었다 | 영속화는 **설치 후 재부팅 생존을 실측**해야 `가능`이다. `ls /etc/...` + `parameters/radios` + PHY 개수를 baseline 검사에 포함 |
| **판정을 만들어내는 key path 오타** | `d1_live` 가 A1 manifest 를 `doc['infrastructure']` 로 읽어(실제 `doc['checks']['infrastructure']`) 전 필드 `None` → swarm-net 프레임 0/0 인 episode 에 `MANAGEMENT_BYPASS_ABSENT=false` | 없는 키는 `None` 을 주고, `None` 은 falsy 라 **거짓 고발**이 된다 | 필드가 읽히지 않으면 판정하지 말고 **blocker** 로 멈춘다(`MANAGEMENT_BYPASS_FIELDS_UNREADABLE`). boolean 옆에 **원자료**(프레임 수)를 함께 요구한다. key path 는 실제 manifest 로 테스트 고정 |
