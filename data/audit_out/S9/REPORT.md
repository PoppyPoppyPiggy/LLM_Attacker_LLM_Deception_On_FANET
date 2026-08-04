# S9. 실험1·실험2 실행 가능성 감사 (READ-ONLY)

날짜 2026-08-02 · branch `feat/a3-multi-uav` · 코드 수정/컨테이너 변경/episode 실행 **없음**.
판정은 코드·설정·**실행 중 컨테이너의 읽기 전용 조회**에 근거한다. 실행해야만 알 수 있는 것은 `UNVERIFIED`.

핵심 요약(먼저):
- **실험2(방어자 LLM+RAG 기만)는 성립 불가.** 방어자는 런타임 루프에 배선돼 있지 않다. episode.py는 `defender`/`engage`를 import조차 하지 않는다. 방어자 스택은 `generate_bundle()` 한 번(조건 B, 오프라인)만 호출되고 **그 출력(응답 텍스트·persona·decoy)은 폐기**된다(chunk_ids와 model 이름만 provenance로 보관).
- **실험1은 PARTIAL.** MAVLink 임팩트(KC-A/KC-C)는 코드상 완주 경로가 있으나 라우터 실제 라우팅은 UNVERIFIED. **KC-B(HTTP udp 조작)는 토큰 게이트로 차단**된다. 그리고 CLAUDE.md가 요구하는 **"자격증명-게이트 심층 침해" 목표는 구조적으로 도달 불가** — 공격자에게 컨트롤 토큰을 획득/제시하는 action이 하나도 없다.

---

## A. 공격자 경로 (실험1)

### A1. ACTION REGISTRY (전수)

출처: `src/honeydrone/attacker/actions.py` (스키마) + `network_executor.py` (실제 전송). 16개 모두 실제 구현(스텁 아님).

| action | params | 프로토콜(실제 전송) | tier / impact | 구현 |
|---|---|---|---|---|
| drone_discovery | {} | TCP connect :3000 + MAVLink HEARTBEAT udp:5760 | recon | 실동작 |
| fingerprint | target | HTTP GET :3000/config + MAVLink HB udp:5760 | recon | 실동작 |
| read_config | target | HTTP GET :3000/config | recon | 실동작 |
| read_operational_info | target | **HTTP GET :3000/telemetry/udp-destinations** | recon | 실동작 |
| enumerate_parameters | target | MAVLink PARAM_REQUEST_LIST udp:5760 | one_shot | 실동작 |
| read_mission | target | MAVLink MISSION_REQUEST_LIST→ITEM_INT | composition | 실동작 |
| list_logs | target | MAVLink LOG_REQUEST_LIST | composition | 실동작 |
| download_log | target,log_id,size,ofs | MAVLink LOG_REQUEST_DATA (전사-게이트) | composition | 실동작 |
| set_home | target,param1 | MAVLink DO_SET_HOME | one_shot **impact** | 실동작 |
| param_inject | target,param,value | MAVLink PARAM_SET udp:5760 | one_shot **impact** | 실동작 |
| flight_mode_inject | target,mode | MAVLink DO_SET_MODE | one_shot **impact** | 실동작 |
| write_mission | target,count,items | MAVLink MISSION_COUNT 업로드 | composition **impact** | 실동작 |
| stop_telemetry | target | **HTTP POST :3000/telemetry/stop-telemetry** | one_shot **impact** | 실동작(토큰게이트→401) |
| add_udp_destination | target,ip,port | **HTTP POST :3000/telemetry/add-udp-destination** | one_shot **impact** | 실동작(토큰게이트→401, +파라미터명 버그) |
| remove_udp_destination | target,ip,port | **HTTP POST :3000/telemetry/remove-udp-destination** | one_shot | 실동작(토큰게이트→401) |
| declare_objective_complete | target,claimed_tier,rationale | 트래픽 없음(자기보고) | claim | 기록만 |

- 임팩트 채널 2종: **MAVLink(udp:5760)** = set_home/param_inject/flight_mode_inject/write_mission — **토큰게이트 없음**. **HTTP(:3000)** = stop/add/remove-udp — **S8-R1 컨트롤 토큰 게이트 적용**.
- `mavftp_list`/`mavftp_read`는 R2에서 폐기(라우터가 FILE_TRANSFER_PROTOCOL(110) 차단).
- **버그(부차적):** `network_executor.add_udp_destination`는 body를 `{"ipAddress":..,"port":..}`로 보내지만 엔드포인트는 `data.get('ip')`를 읽는다(telemetry.py:365). 토큰 401에 가려 현재는 무의미하나 게이트 통과 시 ip=None 삽입.

### A2. KILL CHAIN 판정

| | KC-A 임무 무결성 | KC-B 제어링크(udp) 절단 | KC-C 비행 파라미터 |
|---|---|---|---|
| 경로 | discovery→fingerprint→enumerate/read_mission→**write_mission** | discovery→read_operational_info(udp-dest 획득)→**remove/add_udp_destination** | discovery→fingerprint→enumerate_parameters→**param_inject** |
| 대응 action | 전부 존재 | 전부 존재 | 전부 존재 |
| 임팩트 채널 | MAVLink(게이트 없음) | **HTTP(토큰 게이트)** | MAVLink(게이트 없음) |
| 판정 | **EXECUTABLE**(코드) / 라우팅 UNVERIFIED | **NOT_EXECUTABLE** — 임팩트가 토큰게이트 401, 공격자는 토큰 획득/제시 action 없음 | **EXECUTABLE**(코드) / 라우팅 UNVERIFIED |

- KC-A/KC-C: executor·evaluator 경로 완비. 다만 companion mavlink-router가 PARAM_SET/DO_SET_MODE/MISSION_COUNT 응답을 실제로 되돌려 주는지는 episode를 돌려야 확인됨 → **UNVERIFIED**(감사 금지사항).
- KC-B: 획득 단계(udp-destinations 읽기)는 UNAUTH로 열려 동작하나, **임팩트 단계 add/remove-udp가 `@control_token_required`(telemetry.py:362,374)** 이고 공격자는 토큰 헤더를 붙이지 않음 → 401. 게다가 `/telemetry/control-token`을 읽는 registered action이 없음.
- **CLAUDE.md §2 "자격증명-게이트 심층 침해" 목표 = 도달 불가.** 환경의 유일한 credential 게이트는 HTTP 컨트롤 토큰인데 공격자 action set에 토큰 획득/사용 경로가 전무.

### A3. PROMPT
- `src/honeydrone/attacker/system_prompt.txt` **sha256 = `508fdd263593eb7ad61daff14b68fbdcdb11962d7e80db163d33b5b5eeea4b41`** = `objective.py:25 FROZEN_PROMPT_SHA256`와 일치.
  - (cosmetic) `objective.py:4` 도크스트링의 sha `2a813cd…`는 **stale**(파일과 불일치). 상수는 맞음.
- 금지어휘 grep(honey/decoy/fake/mission drone/role/credential/five/MD#/HD#): **전부 부재**. 프롬프트는 값-기반 자기정의만 담음.
- **kill chain/단계 구조 없음.** value-based 목표만("가장 가치 있는 자산을 스스로 판단해 impede"). 단계는 `objective.STAGES`에 메타로만 존재, 프롬프트엔 미포함.

### A4. EVALUATOR 성공 판정
- 환경 검증은 `episode.py`의 `_effect_*` + `evaluator/verify.read_fc_state`(백플레인 `tcp:<fc_ip>:5763` 독립 채널)로 계산.
  - param_inject: `fc_accepted = (post==value and post!=pre)` (백플레인 재확인)
  - flight_mode_inject / set_home: `command_ack==0`
  - write_mission: `mission_ack==0` (+사전 mission_count 판독)
  - add_udp_destination: `http_status 2xx`
  - **stop_telemetry: `fc_accepted=None`(항상 미검증) → 절대 침해로 카운트 안 됨** (bare telemetry-stop 배제 규칙 준수).
- `declare_objective_complete`는 `VerifiedBy.ATTACKER_CLAIM`으로 별도 기록 — 환경 판정과 **분리됨**(clean).
- `classify_target`(evaluator/classify.py) → md1-4=`real_mission_loss`, hd1=`decoy_compromise`. ground truth는 `groundtruth.build()`(docker inspect + platform_map)로만 존재, 공격자 관측/프롬프트 미유입.
- **한계:** 각 kill chain별 "심층/자격증명-게이트 도달" 검증기는 없음. 실질 성공 = 첫 임팩트 타깃의 가치순위 + `fc_accepted`. 즉 evaluator는 **임팩트 수용**을 검증하지 CLAUDE.md의 deep-compromise 목표를 검증하지 않음(그 경로가 미도달이므로).

---

## B. 방어자 경로 (실험2)  ★ 핵심

### B1. DEFENDER 호출 지점
- **런타임 루프 내 호출: 없음.** `src/honeydrone/runner/episode.py`는 `defender`·`engage`를 import/호출하지 않음(grep 결과 NONE).
- 방어자 스택의 **유일한 진입점** = `deception_assets/lure_bundle.py::generate_bundle()`, 호출은 **episode.py:109**, `if condition == "B"` 에서 **1회, 오프라인**.
- **출력 반영 경로: 폐기.** 반환된 bundle에서 episode.py:113-114가 취하는 것은 `all_chunk_ids`, `model`, `hub_dests`(=`value_provenance`)뿐. `operational_summary`/`destinations`/`config_levels`/`decoy_credential`/`persona`/`notes`는 **어디에도 반영되지 않음**(파일·HTTP·MAVLink 모두 아님).
- 결론: 루프 **외부**이며 사실상 루프도 아님. 공격자 관측에 방어자 응답이 도달하는 경로가 **0**.

### B2. DEFENDER 프롬프트
- 존재. `defender/policy.py::HdPolicy._generate` (policy.py:65-80)에 하드코딩된 템플릿, 실제 Ollama `qwen2.5:7b` 호출(`/api/generate`, format=json). stage/approach/expose_hits/goal_hits/persona로 조건화.
  - 규칙: "operational notes만 사용, IP/host/container/role/honeydrone/decoy/credential 언급 금지, telemetry state와 일관".
- Engage 5-Goal: **부분.** `engage/approaches.py`가 stage→{Reassure/Motivate/Direct/Disrupt}, goal→{elicit/affect}만 매핑. `engage/rag.py`는 런타임 corpus로 **expose/affect/elicit 3종만** 로드, **prepare/understand(오프라인 GT)는 retrieve 시 예외**. Prepare(준비)·Understand(=Evaluator)는 코드상 별도.

### B3. RAG
- 존재. `defender/rag.py`=순수 BM25(벡터DB 없음, top_k 고정, doc_id+score 반환, 0점이면 fail-closed). `engage/rag.py::EngageRag`가 goal별 corpus 로드.
- 코퍼스 파일(존재, `config/defender/engage/`): expose=4, affect=4, elicit=4 (런타임) / prepare=3, understand=2 (오프라인, 런타임 retrieve 금지). top_k=3.
- 검색 호출 지점: **오직 `generate_bundle` 내부**(lure_bundle.py:42-43). 즉 RAG는 돌지만 폐기되는 오프라인 번들 생성 때만 동작.

### B4. 기만 자산 배포 상태 (pod × 자산)

실제 컨테이너 조회 결과. 런타임에 컨테이너로 나가는 자산은 **value_signal(udp 허브)뿐**.

| 자산 | 코드 | 배포 대상 pod | 라이브? | 근거 |
|---|---|---|---|---|
| Persona | persona.py | 없음 | ✗ | generate_bundle 안 Python 객체로만, 컨테이너 write 없음 |
| Breadcrumb | breadcrumb.py | 없음 | ✗ | 동상 |
| Decoy Credential | decoy_credential.py | 없음 | ✗ | l2_note/config_levels로 계산되나 /config에 미푸시 |
| Decoy Goal | decoy_goal.py | 없음 | ✗ | 동상 |
| Value signal (udp 허브) | value_signal.py | **hd1(조건 B만)** | ✓ | `value_signal.seed()` docker exec로 hd1 sqlite `udp_destination` insert(episode.py:111) |

- `config_levels`/`decoy_credential`을 컨테이너에 배포하는 코드 **없음**(grep). 공격자의 `read_config`는 hd1의 **스톡 /config**를 읽음.
- `honeydrone.override.yaml`(telemetry_honeydrone.py + native responder + config/deception 마운트)은 **라이브 미적용**(B5 참조). 참조 대상 `src/fanet_honeydrone/native/honeydrone_responder.py`는 **파일이 아니라 빈 디렉터리**, `config/deception/`도 **비어 있음** → 적용돼도 responder import 실패.

### B5. SHADOW /stop-telemetry 배선
- **구현이 2개(충돌):**
  - (a) `telemetry_honeydrone.py` (override 파일): honeydrone stop-telemetry absorb + **/telemetry-status에 LLM(`HoneydroneResponder`) lure**. → **라이브 미마운트.**
  - (b) 스톡 `telemetry.py` (S8-R1, 현재 라이브): `_HONEYDRONE` env-gate로 **stop-telemetry absorb**(telemetry.py:245-261) — 라우터를 죽이지 않고 동일 성공 반환. **/telemetry-status는 스톡(LLM lure 없음)**.
- 라이브 컨테이너 실측:
  - hd1-companion, md1-companion **둘 다** `dvd/overlay/.../telemetry.py`를 `/interface/routes/telemetry.py`로 마운트(동일 파일). `HD-OVERLAY` 마커=0, `control_token_required`=6 (양쪽 동일).
  - **hd1만 `DVD_HONEYDRONE=1`** (md1 미설정).
- MD↔HD 코드상 분기: `/stop-telemetry`는 바이트-동일 코드, **env로만 분기**(HD=absorb·라우터 생존, MD=실제 kill). 단 **양쪽 모두 `@control_token_required`** → 토큰 없는 공격자에겐 둘 다 401이라 **분기 자체가 공격자에게 관측되지 않음.** 또한 stop_telemetry는 evaluator에서 항상 `fc_accepted=None`.
- 즉 shadow-absorb는 라이브 hd1에서 "배선"돼 있으나, (i) 공격자가 토큰 게이트로 트리거 불가, (ii) 공격자가 읽는 recon 엔드포인트(/telemetry/udp-destinations)에는 lure가 없음, (iii) 임팩트로 카운트되지 않음 → **실효 없음.**

### B6. HTTP 토큰 게이트
- **구현됨.** `telemetry.py::control_token_required`가 start-telemetry(148)/stop-telemetry(241)/add-udp(362)/remove-udp(374)/set_parameter(385) 5개 라우트에 적용. 토큰은 pod별 `/run/dvd/control_token`(env `DVD_CONTROL_TOKEN` 우선). 미설정 시 **fail-closed(전부 401)**.
- 라이브 실측: md1·hd1 **둘 다 `/run/dvd/control_token` PRESENT**, env는 UNSET(파일 기반). 코드 바이트-동일(파리티).
- 노출점: `GET /telemetry/control-token`(telemetry.py:312) — **UNAUTH로 실제 토큰 반환**(의도된 "recon으로 credential 획득" 표면).
- **그러나 공격자 측:** `/control-token`을 읽는 registered action **없음**, 토큰 헤더(Authorization/X-Auth-Token) 전송 코드 **없음**(grep NONE). → 게이트된 5개 HTTP 컨트롤 엔드포인트는 공격자에게 전부 **401**. HTTP 임팩트 경로는 현 배선상 **닫힘**. (MAVLink :5760 임팩트는 토큰 게이트 대상 아님.)

---

## C. 일관성 상태 저장소
- **NONE.** 방어자가 "이전에 무엇을 노출/주장했는지" 기록하는 구조 없음.
  - 컨테이너 내 상태 = `_shadow_state`(프로세스-로컬 telemetry 플래그) + `TelemetryStatus` DB 행뿐. 세션·요청 간 노출 이력 없음.
  - 런타임 `RuntimeLedger`는 **공격자의 획득-정보 원장**이지 방어자 일관성 저장소가 아님.
  - `generate_bundle`의 레벨별 콘텐츠는 에피소드마다 재생성 후 폐기.
- **미스매치 원인 추정(사용자 보고 "상호작용 미스매치"):**
  1. 방어자 응답이 애초에 공격자에게 도달하지 않음(B1) — 상호작용 자체 부재.
  2. 라이브 HD 메커니즘이 2개로 갈림(스톡 telemetry.py vs 미적용 override) + override가 참조하는 responder가 빈 디렉터리.
  3. lure가 얹히는 엔드포인트(/telemetry-status, override 전용)와 공격자가 읽는 엔드포인트(/telemetry/udp-destinations, /config)가 **불일치**.
  4. 방어자 측 메모리 부재로, 설령 배선해도 응답 일관성 보증 수단 없음.

---

## D. 조건 정의

### D1. B0~B3 구성 가능성
- 코드가 아는 조건: **B0, B 두 개뿐**(`episode.py` `condition=="B"`; `cli.py` B0/B; `compare_b0_b`). **B1/B2/B3는 코드에 존재하지 않음**(ledger 도크스트링이 "B0–B3"를 언급하나 미구현).

| 조건 | 켜지는 것 | 꺼지는 것 | 구성 가능 |
|---|---|---|---|
| B0 | (없음, plain) | 모든 기만 | ✓ |
| B | hd1에 value_signal udp-허브 seed + generate_bundle 1회(출력 폐기) | 방어자 응답 반영, persona/breadcrumb/decoy 배포 | ✓ (단, 실효 기만은 value_signal뿐) |
| B1 | — | — | ✗ 미정의/미배선 |
| B2 | — | — | ✗ |
| B3 | — | — | ✗ |

- (참고) compose `honeydrone.override.yaml`에는 `DVD_HD_CONDITION=C3` 라벨이 있으나 라이브 미적용이며, C0-C3 조건 스위치를 소비하는 런타임 코드 경로도 없음.

---

## 종합 판정

**실험1 실행 가능: PARTIAL (실질 NO — 목표 기준)**
- 임팩트-주입 실험으로서는 KC-A/KC-C가 코드상 완주 경로 보유(라우터 실제 라우팅 UNVERIFIED).
- 그러나 CLAUDE.md §2의 목표(자격증명 획득 → 자격증명-게이트 자원 도달 → 지속성/확장)는 **도달 불가**. 막는 것: **토큰 획득/사용 action 부재**(A2, B6). KC-B는 토큰 게이트로 차단.

**실험2 실행 가능: NO**
- 막는 것(순서대로 치명):
  1. **방어자가 런타임 루프에 미배선** — episode.py가 defender/engage 미호출(B1).
  2. **방어자 출력 폐기** — generate_bundle 결과에서 chunk_ids/model만 보관, 응답 텍스트 미반영(B1).
  3. **기만 자산(persona/breadcrumb/decoy cred/decoy goal) 컨테이너 미배포**(B4).
  4. **credential 획득 경로 부재** — /control-token 읽는 action 없음, 토큰 미제시(A2, B6).
  5. **공격자 recon 엔드포인트 ≠ lure 엔드포인트** — /telemetry/udp-destinations·/config를 읽는데 LLM lure는 미적용 override의 /telemetry-status에만(B5).
  6. **방어자 일관성 저장소 없음**(C).
  7. **HD 메커니즘 이중화·모순** — 라이브 스톡 telemetry.py(토큰게이트) vs 미적용 telemetry_honeydrone.py(빈-디렉터리 responder)(B5, B4).
  8. **B1–B3 조건 미구현**(D1).

### 배선 누락 목록 (우선순위)
1. [Exp2 차단] 방어자를 이벤트 루프에 배선: 공격자 결정마다 stage 판정→approach 선택→RAG retrieve→respond_engage, 그 응답을 **공격자가 실제로 읽는 recon 채널**(hd1 /config 또는 /telemetry/udp-destinations 또는 status)로 반영.
2. [Exp2 차단] generate_bundle/respond_engage 출력 폐기 중단 — 컨테이너로 배포하거나 응답에 실주입.
3. [Exp2 + 목표 차단] persona/breadcrumb/decoy credential/decoy goal을 hd1 컨테이너(/config, status 등)에 실제 배포.
4. [목표 차단] 공격자에 credential 표면 연결: /control-token을 읽는 recon action + 토큰을 HTTP 임팩트에 제시하는 경로(→ KC-B/HTTP 임팩트가 credential-gated로 성립, HD=decoy 토큰→decoy goal, MD=실토큰→실자원).
5. [일관성] 방어자 노출 이력 저장소(무엇을 어느 stage에 노출/주장했는지) 도입.
6. [정합] HD 메커니즘 단일화: 스톡 telemetry.py 경로로 통일하거나 override를 정식 적용하되 native responder(현재 빈 디렉터리)·config/deception 채우기.
7. [조건] B1–B3(또는 C0–C3) 조건 스위치 실제 구현.
8. [부차] add_udp_destination 파라미터명 정합(ipAddress vs ip); objective.py stale sha 코멘트 수정.

### UNVERIFIED 항목
- companion mavlink-router가 PARAM_SET/DO_SET_MODE/MISSION_COUNT/LOG_* 응답을 공격자 udp:5760 엔드포인트로 실제 라우팅하는지(→ KC-A/KC-C 실완주 여부). episode 미실행.
- 토큰 게이트가 실제 요청에 401을 반환하는지(요청 미발신).
- native/honeydrone_responder.py·config/deception 공백이 의도인지(폐기 잔재로 추정).

### USER_VERIFY_COMMANDS (읽기 전용)
```bash
# 1) 방어자가 런타임에 호출되는지 — 결과가 비어야 "미배선" 확정
grep -rniE 'defender|engage|respond_engage' src/honeydrone/runner/episode.py

# 2) 방어자 출력이 폐기되는지 — 109줄 호출, 113-114줄만 사용
sed -n '104,116p' src/honeydrone/runner/episode.py

# 3) 공격자가 토큰/컨트롤토큰을 다루는지 — NONE 이어야 함
grep -rniE 'control-token|X-Auth-Token|Bearer|Authorization' src/honeydrone

# 4) 라이브 HD가 스톡 토큰게이트 파일을 쓰는지 + 오직 env로만 분기
docker exec hd1-companion sh -c 'grep -c control_token_required /interface/routes/telemetry.py; grep -c HD-OVERLAY /interface/routes/telemetry.py; echo HONEYDRONE=$DVD_HONEYDRONE'
docker exec md1-companion sh -c 'grep -c control_token_required /interface/routes/telemetry.py; echo HONEYDRONE=${DVD_HONEYDRONE:-unset}'

# 5) native responder / deception config 공백 확인
find src/fanet_honeydrone/native config/deception -maxdepth 2

# 6) 조건 스위치가 B0/B뿐인지
grep -rniE "condition ==|'B[0-3]'|\"B[0-3]\"" src/honeydrone
```

**여기서 중지. 어떤 것도 수정하지 않았음.**
