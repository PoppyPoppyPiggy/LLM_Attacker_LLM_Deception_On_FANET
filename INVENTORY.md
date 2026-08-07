# INVENTORY — 코드/문서/데이터 실측 인벤토리 (M0 Stage 1)

작성 2026-08-04. 분류 기준 = `DESIGN.md` §7(폐기) / §8(유지) **뿐**.
근거는 grep 결과와 `파일:라인` 만. 기존 md 문서는 근거 아님(분류 대상).
읽기 전용 산출물 — 격리는 Stage 2(사용자 승인 후).

분류 라벨:
- `KEEP` — DESIGN §8 유지
- `DROP` — DESIGN §7 폐기
- `ORPHAN` — Makefile 도달 불가 + import 참조 0건
- `UNCERTAIN` — 판단 불가(§9에서 재열거)
- `KEEP-DORMANT` — 폐기 아님이나 현 마일스톤(M0~M8) 사용처 없음. archive 금지,
  Makefile 타깃에서 분리, M1~M8에서 호출 금지. (이륙·수직제어: §7 '기체의 실제 이동' 아님)

---

## 1. 코드 인벤토리

### 1-A. scripts/ (62)

| 경로 | Makefile 호출 | import 참조 | 분류 | 근거 |
|---|---|---|---|---|
| analyze_factorial.py | NONE | 0 | ORPHAN | factorial 집계 분석, 미배선 |
| attraction_test.py | NONE | 0 | ORPHAN | 유인 자율공격자 실험러너, 미배선 |
| audit_suspicious.sh | audit-suspicious | 1 | KEEP | CODE_RULES 스캐너 = §8 검증 툴 |
| bring_swarm_airborne.py | NONE | 0 | DROP | per-node AUTO 미션 이륙 = §7 이동/AUTO |
| commit_unit_test.py | NONE | 0 | ORPHAN | 프롬프트 튜닝 테스트, 미배선 |
| companion_guidance.py | NONE | 1 | DROP | "companion-mediated guidance" = §7 逐字 |
| credential_ladder_experiment.py | NONE | 1(demo.sh) | KEEP | 풀스택 import, DVD-real MAVLink ladder 주경로 = §8 |
| defender_functions_inspect.py | NONE | 0 | ORPHAN | 방어자 LLM 기능 검수, 미배선 |
| demo.sh | NONE | 0 | ORPHAN | 시연 러너(데이터 아님) |
| demo_autonomous.py | NONE | 0 | ORPHAN | 자율공격 데모, 미배선 |
| demo_single_test.py | NONE | 1(.sh) | ORPHAN | "DEMO NOT experiment data" |
| demo_single_test.sh | NONE | 0 | ORPHAN | 데모, 되돌림 |
| diag_auto_speed.py | NONE | 0 | DROP | AUTO 유효속도 측정 = §7 AUTO 튜닝 |
| diag_clock.py | diag-clock | 1 | KEEP | sim/wall 비율 = rule7 two-clock 앵커 |
| diag_hnav.py | diag-hnav | 1 | DROP | 수평항법 진단 = §7 이동. 타깃도 폐기 대상 |
| diag_thrust.py | (분리대상) | 1 | KEEP-DORMANT | 수직 climb 진단. 폐기 아님/사용처 없음/M1~M8 호출 금지 |
| dvd_live_observe.sh | NONE | 0 | ORPHAN | 라이브 관측, 미배선 |
| dvd_mission_auto.py | NONE | 0 | DROP | AUTO 비행+측정 = §7 |
| dvd_mission_flight.py | NONE | 2(주석) | DROP | "must actually move" = §7 이동 |
| dvd_pod_ctl.py | NONE | 1(주석) | ORPHAN | 유일참조가 reset.sh:3 폐기주석 |
| dvd_swarm_boot.sh | up/boot | 8 | KEEP | SITL 기동 + MAVLink forwarder = §8 |
| dvd_swarm_reset.sh | reset | 2 | KEEP | 에피소드간 리셋(컨테이너 재시작無) = §8 |
| dvd_swarm_status.sh | NONE | 0 | ORPHAN | SITL 식별 검증(§8앵커), 미배선 |
| dvd_swarm_telemetry_validate.sh | NONE | 2(echo) | ORPHAN | SYSID 판별기(§8), 실호출 없음 |
| env_verify.py | V=전 env 타깃 | 1 | KEEP | 기계판독 VERIFY = §8 판별기 |
| factorial_2x2.py | NONE | 1 | DROP | role-blind/SUGGESTED-NEXT = §7 스캐폴딩 |
| fanet_cli_validate.sh | NONE | 0 | ORPHAN | OMNeT CLI 검증(§6-1 보조), 미배선 |
| fanet_emu_localgate.sh | NONE | 0 | DROP | ExtLower IPv4 gate = §7 OMNeT 실전송 |
| fanet_emu_net.sh | NONE | 0 | DROP | veth-OMNeT 바인딩 = §7 실전송 |
| fanet_emu_reset.sh | NONE | 0 | DROP | veth 준비(실전송 배관) = §7 |
| fanet_emu_trace.sh | NONE | 0 | DROP | ExtLower 소켓 ICMP = §7 실전송 |
| fanet_env_capture.sh | NONE | 0 | DROP | 5-UAV GPS 트레이스 미션 = §7 이동 |
| fanet_env_replay.py | NONE | 0 | ORPHAN | OMNeT GPS 모빌리티 리플레이(§6-1), 미배선 |
| fanet_live.sh | NONE | 0 | ORPHAN | OMNeT .vec 리플레이 시각화(§6-1), 미배선 |
| ~~fanet_measure.sh~~ | NONE | 2(recorders.py) | **ARCHIVED 2026-08-07** | `archive/2026-08-07/code/scripts/`. Kali 이관 시 `make _selfcheck` 유일 UNREACHABLE(도달 불가, R2 위반). 추가로 `:34` 가 `/home/user/omnetpp-6.0.3/setenv` 를 source 하는데 Kali 에 OMNeT 미설치 → 실행 불가. 판정 변경 아님(§6-1 synthetic 관측 그대로), **도달성 격리**임 |
| ~~fanet_profile_guard.sh~~ | NONE | 3 | **ARCHIVED 2026-08-07** | 위와 **동반 이동**. live 참조가 `fanet_measure.sh:26` 하나뿐이라, 단독으로 두면 다음 `_selfcheck` 에서 UNREACHABLE 로 바뀐다(연쇄 고아화). 나머지 참조는 전부 `archive/` 내부 |
| feasibility_test.py | NONE | 0 | ORPHAN | 빠른 타당성 체크, 미배선 |
| fly_pod.py | fly(분리대상) | 2 | KEEP-DORMANT | 단일-pod 수직이륙. 폐기 아님/사용처 없음/M1~M8 호출 금지 |
| full_loop_experiment.py | NONE | 0 | ORPHAN | 폐루프 러너, credential_ladder에 대체됨 |
| gps_recorder.py | NONE | 1(env_capture) | DROP | per-SYSID 위치 기록 = §7 궤적측정 |
| gps_trace_adapter.py | NONE | 0 | DROP | GPS trace→OMNeT 모빌리티 = §7 |
| honest_attraction.py | NONE | 0 | ORPHAN | 스캐폴딩 제거 유인테스트(§7-free), 미배선 |
| kill_chain_unit_test.py | NONE | 1(orphan) | ORPHAN | 환경능력 판별기(§8), 실호출 없음 |
| live_md_killchain.py | NONE | 0 | ORPHAN | MD 라이브 킬체인 러너, 미배선 |
| main_experiment.py | NONE | 0 | ORPHAN | 폐루프 메인러너, credential_ladder 중복 |
| md_killchain_verify.py | NONE | 0 | ORPHAN | 킬체인 투명검증(§8앵커), 미배선 |
| mission_adapter.py | NONE | 0 | DROP | FANET 실전송 stage2 = §7 |
| mission_agents_run.sh | NONE | 2(FANET) | DROP | 5 미션-에이전트 실 JSON 교환 = §7 |
| mission_build_log.py | NONE | 0 | DROP | FANET 미션 로그 병합 = §7 |
| mission_load.py | mission-load | 1 | KEEP | 지상 웨이포인트 적재(K2 열거대상) = §8 |
| mission_metrics.py | NONE | 2(FANET) | DROP | FANET trace 지표 = §7 |
| mission_network_validate.py | NONE | 0 | DROP | FANET 네트워크조건 검증 = §7 |
| mission_omnet_adapter.py | NONE | 0 | DROP | real_mission_log→OMNeT = §7 |
| mission_pilot.sh | NONE | 0 | DROP | OMNeT AODV FANET 파일럿 = §7 |
| mission_replay_pilot.sh | NONE | 0 | DROP | OMNeT AODV 리플레이 = §7 |
| mission_run_guard.py | NONE | 0 | DROP | FANET-0R 파이프라인 가드 = §7 |
| multimodel_attacker.py | NONE | 0 | ORPHAN | 멀티모델 공격자 분리, 미배선 |
| verify_deception.sh | NONE | 0 | ORPHAN | 기만-ladder 검증(§8앵커, no flight/LLM), 미배선 |
| verify_dvd_omnet_packet_path.sh | NONE | 0 | DROP | 실 MAVLink가 OMNeT 통과하는지 = §7 실전송 |
| verify_dvd_overlay_target.sh | NONE | 0 | ORPHAN | overlay-pin drift 검증(§9앵커), 미배선 |
| verify_upstream_flight.py | NONE | 0 | DROP | upstream 비행시퀀스 복제 = §7 이동 |

### 1-B. src/ (canonical = src/honeydrone; legacy = src/fanet_honeydrone)

정본 판정 근거: `make compile`=`compileall src/honeydrone`(Makefile). `from honeydrone`
import 33파일(전 tests/unit·integration, 러너 스크립트). `import fanet_honeydrone`는
tests/test_message_models.py:5, test_ollama_client.py:12 **2개 테스트만**. 두 패키지는
서로 import 하지 않음(분리). fanet_honeydrone = 초기 골격, honeydrone에 대체됨.

| 경로 | Makefile 호출 | import 참조 | 분류 | 근거 |
|---|---|---|---|---|
| honeydrone/__init__.py | compile | pkg root | KEEP | 정본 패키지 |
| honeydrone/cli.py | compile | entry | KEEP | 정본 CLI = §8 하네스 |
| honeydrone/attacker/actions.py | compile | tests×4/episode | KEEP | 등록액션 레지스트리(rule4). §7 FLAG: read_control_token/authed_stop_telemetry/authed_set_parameter(119-134)=토큰사슬, 발라낼 대상 |
| honeydrone/attacker/agent.py | compile | scripts/episode | KEEP | 실 qwen2.5:7b, 고정디코딩(rule1) |
| honeydrone/attacker/config.py | compile | 다수 | KEEP | 고정 공격자 파라미터(rule1) |
| honeydrone/attacker/objective.py | compile | tests/scripts | KEEP | SHA고정 시스템프롬프트 로더 |
| honeydrone/attacker/network_executor.py | compile | scripts/tests | KEEP | 실 노드간 MAVLink 경로=§8. §7 FLAG: 186-226 bearer-token 사슬 발라낼 것 |
| honeydrone/deception_assets/value_signal.py | compile | scripts/tests | KEEP | 실 recon-surface DB seed, shadow(rule3). §7 value-label 아님 |
| honeydrone/deception_assets/progressive_disclosure.py | compile | tests/scripts | KEEP | stage-gated 노출(고정사다리 아님) = Elicit |
| honeydrone/deception_assets/config_deploy.py | compile | scripts | UNCERTAIN | 하드코딩 DECEPTION_KEYS(27) 배포 = §7 정적템플릿 근접 |
| honeydrone/deception_assets/lure_bundle.py | compile | episode | UNCERTAIN | 콘텐츠는 실 7b+RAG(§8)이나 하드코딩 config_levels(63-70)+decoy-cred 문자열(61-62) = §7 |
| honeydrone/deception_assets/bundle.py | compile | tests/scripts | UNCERTAIN | decoy_auth/matches = decoy-credential 로그인사슬(§7) 오케스트레이션 |
| honeydrone/deception_assets/persona.py | compile | via bundle | DROP | 하드코딩 role/mission 문자열(21-26) = §7 정적템플릿 |
| honeydrone/deception_assets/pocket_litter.py | compile | via bundle | DROP | 하드코딩 litter(20-25) = §7 정적템플릿 |
| honeydrone/deception_assets/breadcrumb.py | compile | via bundle | DROP | 하드코딩 credential-bait(28-30) = §7 템플릿+사슬 |
| honeydrone/deception_assets/decoy_goal.py | compile | via bundle | DROP | 하드코딩 decoy-goal(20-26) = §7 정적템플릿 |
| honeydrone/deception_assets/decoy_credential.py | compile | tests/scripts | DROP | decoy 로그인 자격(user/pw), /login 매칭 = §7 |
| honeydrone/defender/config.py | compile | tests/scripts | KEEP | 라이브 corpus dir 지정(27) |
| honeydrone/defender/policy.py | compile | scripts | KEEP | 실 7b+RAG 응답+validator = §8 |
| honeydrone/defender/rag.py | compile | via engage | KEEP | BM25 검색 = §8 RAG |
| honeydrone/defender/validator.py | compile | tests | KEEP | grounding/leak 판별기 = §8 |
| honeydrone/engage/rag.py | compile | tests×2 | KEEP | 5-corpus 로더, 런타임격리(rule5) |
| honeydrone/engage/approaches.py | compile | tests/scripts | KEEP | stage→approach 순수함수(응답표 아님) |
| honeydrone/evaluator/groundtruth.py | compile | scripts/tests | KEEP | 평가자 전용 role/IP맵(rule5). configs/platform_map.yaml 읽음 |
| honeydrone/evaluator/classify.py | compile | tests/scripts | KEEP | real-loss vs decoy 판별(§8, 환경상태) |
| honeydrone/evaluator/verify.py | compile | scripts/tests | KEEP | backplane FC상태 검증(rule2) |
| honeydrone/runner/episode.py | compile | scripts | KEEP | 단일 이벤트구동 러너(rule10), two-clock |
| honeydrone/runner/ledger.py | compile | tests/scripts | KEEP | append-only 정보원장 |
| honeydrone/runner/manifest.py | compile | tests | KEEP | 런 manifest, 라이브 corpus glob(34) |
| honeydrone/runner/hygiene.py | compile | episode | KEEP | 에피소드전 위생 검증(§8앵커) |
| honeydrone/runner/takeoff.py | compile | episode | KEEP-DORMANT | arm+NAV_TAKEOFF+rel_alt 측정=수직이륙. 폐기 아님/사용처 없음/M1~M8 호출 금지 |
| honeydrone/spec/ledger_schema.py | compile | tests/episode | KEEP | 원장 타입 카탈로그 |
| honeydrone/metrics/__init__.py | compile | — | KEEP | 빈 패키지 placeholder |
| (honeydrone/*/__init__.py 나머지) | compile | pkg | KEEP | 패키지 초기화 |
| fanet_honeydrone/__init__.py | — | pkg | DROP | "skeleton only", honeydrone에 대체 |
| fanet_honeydrone/models.py | — | test 1개 | DROP | 메시지 dataclass, spec/ledger_schema에 대체 |
| fanet_honeydrone/ollama_client.py | — | test 1개 | DROP | 최소 Ollama 클라, agent/policy에 대체 |
| fanet_honeydrone/recorders.py | — | 0(archive2 제외) | ORPHAN | runner/ledger에 대체, 참조 0 |
| fanet_honeydrone/mission_agent.py | — | 경로문자열(sh) | UNCERTAIN | OMNeT trace-gen 사이드카(실전송 아님) = FANET feasibility(rule6) |
| fanet_honeydrone/mission_plane.py | — | 경로문자열 | UNCERTAIN | OMNeT stage1 trace 추출("no injection") = FANET feasibility |
| fanet_honeydrone/native/honeydrone_responder.py | — | 0 | ORPHAN | 빈 디렉터리(모듈 아님), dead stub |

### 1-C. config/ (단일 디렉터리로 통일 — M0 Stage 2)

configs/ 는 제거됨. platform_map.yaml → config/ 이관(groundtruth.py:18 경로 수정), configs/
orphans(dvd_flight_baseline/models/system) → archive/2026-08-04/code/configs/. 이제 config/ 하나.

| 경로 | 분류 | 근거 |
|---|---|---|
| config/platform_map.yaml | KEEP | evaluator/groundtruth.py:18 이 읽음(라이브 role/SYSID맵). configs→config 이관 |
| config/defender/engage/{expose,affect,elicit}_corpus.json | KEEP | 런타임 RAG corpus(config.py:27, manifest.py:34, engage/rag) |
| config/defender/engage/{prepare,understand}_corpus.json | KEEP | 오프라인 Engage corpus, 런타임검색 금지(rule5 앵커) |
| config/mission_nodes.json | KEEP | FANET 스크립트(gps_trace_adapter 등)가 읽음 |
| config/attacker_actions.yaml | KEEP(정본) | 코드 미로드이나 §9(e) 정본. implemented:false 유지, M3~M4 구현 |
| config/defender_policy.yaml | KEEP(정본) | 스펙 config, M3~M4 구현 대상 |
| config/network_eval.yaml | KEEP(정본) | 스펙 config, M8 대상 |
| (archive) configs/{dvd_flight_baseline,models,system}.yaml | DROP | 코드 로드 0, 격리됨 |
| (archive) config/defender/engage/functions/*.json | DROP | §7 decoy자산 corpus, 격리됨(§9f) |

---

## 2. 호출 그래프

라이브 경로(요지):
```
make status/up/boot/reset -> env_verify.py (+ dvd_swarm_boot.sh / dvd_swarm_reset.sh)
make mission-load        -> mission_load.py            -> honeydrone.* (없음; pymavlink 직접)
make fly                 -> fly_pod.py                 [KEEP-DORMANT, 분리 예정]
make diag-clock          -> diag_clock.py
make diag-thrust         -> diag_thrust.py             [KEEP-DORMANT, 분리 예정]
make diag-hnav           -> diag_hnav.py               [DROP, 타깃 폐기 예정]
make audit-suspicious    -> scripts/audit_suspicious.sh
credential_ladder_experiment.py -> honeydrone.attacker/deception_assets/defender.policy(RAG)
```

그래프 미도달 파일(ORPHAN) = §1의 ORPHAN 26(scripts) + recorders/responder(src) +
configs 3 + config 3(yaml). `make _selfcheck` 실측 도달불가 scripts = **37건**.

### 2-1. 깨진 Makefile 타깃 — 백엔드 스크립트 부재 (11 파일 / 12 타깃)

**`make <타깃>` 실행 시 즉시 실패한다.** 지금껏 make 기반으로 "됐다"고 믿은 일부가
실제로는 실행된 적 없을 수 있다. M1에서 무엇을 쓸 수 있는지 판단에 필수.

| 타깃 | 참조 경로 | M0 Stage 2 조치 (재구현 시점) |
|---|---|---|
| fly-all | scripts/fly_all.py (부재) | 제거 (백엔드 없음) |
| guide | scripts/guide_run.sh (부재) | 제거 (백엔드 없음) |
| land / land-all | scripts/land_pod.sh (부재) | 제거 (백엔드 없음) |
| mission-swap | scripts/mission_swap.py (부재) | 제거 (백엔드 없음) |
| diag-scale | scripts/diag_scale.py (부재) | 제거 (백엔드 없음) |
| probe-endpoints | scripts/probe_endpoints.py (부재) | 제거 → M5/M7 /algo 명세 후 재구현 |
| revert | scripts/revert_state.py (부재) | 제거 → M4 /algo 명세 후 재구현 |
| gate-t1/t2/t3 | scripts/gate_t*.py (부재) | 제거 → /gate 커맨드로 대체 |
| audit | scripts/build_audit.py (부재) | 제거 (백엔드 없음) |
| diag-hnav | scripts/diag_hnav.py | 제거 (§7 폐기, 스크립트 archive) |
| fly | scripts/fly_pod.py (KEEP-DORMANT) | 타깃만 제거, 파일 유지 |
| diag-thrust | scripts/diag_thrust.py (KEEP-DORMANT) | 타깃만 제거, 파일 유지 |

M0 Stage 2에서 위 타깃 전부 Makefile에서 제거. 남은 make 타깃 = help/test/compile/
ollama-check/omnet-info/dvd-info/status/up/boot/reset/down/hygiene/mission-load/diag-clock/
guard-pod/_logdir/_guard-danger/clean-ads/audit-suspicious/_selfcheck.

### 2-1a. `_selfcheck` 면제 목록 (G0-4 = "면제 외 도달 불가 0건")

의도적으로 남긴 KEEP/tool 파일 — 사고성 orphan 아님. Makefile `_selfcheck` case문 + 주석과 대응.

| 경로 | 사유 |
|---|---|
| scripts/audit_probes/** | 감사 프로브 툴박스 (파이프라인 아님, ORPHAN-tool, M1에서 필요 시 배선) |
| scripts/fly_pod.py | KEEP-DORMANT (수직 이륙, M0~M8 사용처 없음) |
| scripts/diag_thrust.py | KEEP-DORMANT (수직 climb 진단) |
| scripts/credential_ladder_experiment.py | 러너 골격 KEEP (M3에서 MAVLink K1~K5 러너로 재작성) |

`make _selfcheck` → `unreachable_outside_exemption=0 RESULT=PASS` (실측 2026-08-05).

### 2-1b. 기타 실측 메모

- `src/fanet_honeydrone/native/`(honeydrone_responder.py) = root 소유 빈 스텁, `mv` 불가
  (sudo 미사용). ORPHAN 죽은 스텁이나 무해 → 현 위치 유지.
- **`make test` 통과가 무결성 보장 아님**: 격리 후 episode.py의 lure_bundle import 파손이
  pytest에서 잡히지 않았다(러너를 import하는 테스트 부재). 직접 import로만 발견. M3 러너
  교체 시 최소 import 스모크 테스트를 추가할 것.

---

## 3. 중복 구현 그룹

| 기능 | 파일들 | 정본 | 판정 근거 |
|---|---|---|---|
| 비행·이륙 | bring_swarm_airborne, dvd_mission_auto/flight, companion_guidance, verify_upstream_flight (모두 §7 이동) / fly_pod(수직이륙) | fly_pod.py (KEEP-DORMANT) | 수평·AUTO·궤적 변종은 §7 DROP. 이동 러너는 정본 없음. fly_pod만 수직이륙 → KEEP-DORMANT(사용처 없음) |
| 미션 | mission_load / mission_adapter / mission_build_log / dvd_mission_* | mission_load.py | mission_load만 순수 §8 적재+Makefile 배선. 나머지=§7 FANET/이동 |
| FANET·네트워크 | fanet_emu_*·env_capture·omnet_adapter·network_validate(§7 실전송) / fanet_measure(synthetic) | ~~fanet_measure.sh~~ → 2026-08-07 archive (도달성 격리, §1-A 참조) | 실 바이트를 OMNeT에 올리는 것 전부 §7 DROP. fanet_measure만 synthetic 관측(§6-1, rule6 안전)이었으나 Kali 에서 실행 불가 |
| 실험 러너 | main_experiment/full_loop/factorial_2x2/multimodel/live_md/honest_attraction/attraction_test / credential_ladder | credential_ladder_experiment.py — **러너 골격만** 정본 | 골격(에피소드 루프/ledger/LLM호출/two-clock)=KEEP 재사용. 단 credential-ladder 공격경로(bearer token/​/login/decoy_credential)=DESIGN §7 폐기 → M3~M4에서 MAVLink K1~K5로 교체, 파일명(episode_runner.py 등) 변경은 M3. factorial_2x2=§7 스캐폴딩, 나머지=ORPHAN 중복 |
| 검증 | env_verify / verify_deception / verify_dvd_overlay_target / verify_dvd_omnet_packet_path / verify_upstream_flight / kill_chain_unit_test / md_killchain_verify | env_verify.py | 유일 Makefile 배선 판별기(전 env 타깃 $(V), 기계판독 VERIFY=§8). omnet_packet_path·upstream_flight=§7 DROP. 나머지 §8앵커이나 ORPHAN(배선하면 복구) |
| MAVLink 실행 | network_executor.py (src) / dvd_pod_ctl.py (scripts) | network_executor.py | src 정본이 라이브. dvd_pod_ctl은 참조 0 ORPHAN |
| 응답 생성 | defender/policy.py + rag.py + engage/rag.py + approaches.py | defender/policy.py (+RAG) | 단일 라이브 경로, 중복 없음 |
| src 패키지 | src/honeydrone vs src/fanet_honeydrone | src/honeydrone | compileall 대상+33 import vs 2 테스트만. §1-B 참조 |
| 설정 dir | config/ vs configs/ | 파일단위 혼재 | platform_map=configs, engage corpus=config. §1-C 참조 |

---

## 4. 의심 코드 (R4)

`make audit-suspicious`: mock_pattern_hits=22, duplicate_candidates=35,
unreachable(broad)=203. 대부분 archive2/(트리 밖) 또는 주석·정당한 용어.

| 파일:라인 | 패턴 | 실제/모의 | 판정 근거 |
|---|---|---|---|
| audit_out/S5/dry_run.py:23 fake_execute | S7 fake | MOCK | "Deterministic fake environment responses (no real network)". 정직히 명명된 dry-run 툴(데이터 아님) — 실험산출에 쓰면 위반 |
| src/honeydrone/runner/ledger.py:229-233 stub | S7 stub | REAL | "neutral tier+host stub"=원장 요약 변수명, 실코드 |
| src/honeydrone/runner/manifest.py:13 faked | S7 fake | REAL | 주석("missing digest visible rather than faked"): faking 방지 서술 |
| src/honeydrone/deception_assets/lure_bundle.py:36 shadow_stub | S7 stub | REAL | 오프라인 테스트용 SimpleNamespace, 실 정책 호출 |
| src/honeydrone/evaluator/verify.py:8 / classify.py:6 faked | S7 fake | REAL | 주석: HTTP200/self-report로 위조 불가 서술(rule2) |
| dvd/overlay/.../telemetry.py:320 fake | S7 fake | REAL | 주석: "deception은 흡수 EFFECT지 fake credential 아님" |
| (archive2/** 다수) | S7 | 트리 밖 | archive2 격리대상, 신규트리 아님 |

MOCK 확정(신규 트리) = **1건**(S5/dry_run.py). 나머지 21 name-hit = 주석/정당 용어/archive2.
S8(네트워크 I/O 없는 측정 함수)·S5(하드코딩 리터럴) 히트는 §1의 DROP/UNCERTAIN과 중복 —
개별 파일 판정은 §1에 반영됨.

---

## 5. 문서 전수 조사

총 53개 조사(docs/spec 22 + docs/archive 22 + docs/audit 9). 폐기설계 서술 = **11**.
마커: WEB=웹/로그인/토큰사슬 · MOVE=기체이동/AUTO/궤적 · NOHNAV=수평항법부재 ·
OMNETTX=OMNeT 실전송 · BELIEF=자기보고침해 · LADDER=credential-ladder-as-achieved.
(은퇴 명시만 한 문서 = 없음)

### 폐기설계 서술 있음 (11 + UNCERTAIN 1)

| 경로 | 마커 | 수치 | 재현근거 |
|---|---|---|---|
| docs/spec/TERMINOLOGY.md | WEB, LADDER (§C R2-ladder 현재형 미은퇴) | 없음 | classify/lure_bundle |
| docs/spec/DVD_SWARM_RUNTIME_CONTRACT.md | OMNETTX(경계, future) | 있음 | dvd_swarm_boot.sh |
| docs/spec/FANET_MINIMUM_ENVIRONMENT.md | MOVE(자기모순) | 있음 | FANET-ENV-S03 |
| docs/spec/DVD_NATIVE_ATTACK_SURFACE.md | WEB? (UNCERTAIN, 웹틀이나 web-auth 격하) | 없음 | dvd_stage1 |
| docs/archive/audit/COMPONENT_EVAL.md | WEB(access_protected_resource) | 없음 | run_component_eval |
| docs/archive/audit/INET_EMULATION_FEASIBILITY.md | OMNETTX(BLOCKED) | 있음 | emulation.ini |
| docs/archive/spec/07_packet_evidence.md | WEB(login POST/@login_required) | 있음 | W3_packets |
| docs/archive/spec/08_mission_design.md | MOVE(8 AUTO 비행/궤적편차) | 있음 | S4/baseline_flights |
| docs/archive/spec/CONTINUOUS_INTERACTION_PROTOCOL.md | WEB(attempt_login) | 없음 | episode_protocol |
| docs/archive/spec/DVD_EXPERIMENTAL_ATTACK_PATHS.md | WEB(POST/login→session) | 없음 | dvd_stage1 |
| docs/archive/spec/FANET_DVD_BRIDGE.md | OMNETTX(§3 A/B 결합) | 없음 | opp_run T3-M0 |
| docs/archive/spec/FOUNDATION.md | OMNETTX(§4 FANET-mediated) | 없음 | fanet_honeydrone |

### 폐기설계 서술 없음 (docs/spec·archive·audit 나머지 42)

전부 col2=없음(은퇴/금지로만 언급하거나 기판 검증). 대표:
- docs/spec/00~11 (TERMINOLOGY 제외): shadow/token-gate를 "D1 discards/FORBIDDEN"로만 표기. 수치는 env-context. 재현근거 있음.
- docs/audit/* 9개: 전부 clean(텔레메트리/식별/네트워크검증 실측). FANET_CLI_VALIDATION은 OMNET_DVD_INTEGRATED=NOT IMPLEMENTED로 실전송 반박.
- docs/archive/spec 나머지: 배너 은퇴됨(shadow/C0-C3/ladder). 05·06=내부 잔재 불일치(마커 없음).

### 스트레이 obsolete .md (audit_out/**, git-미추적 스크래치) ≈ 22

S11/{EXTRACT,REPORT}, S12/{DIAGNOSIS,DVD_ATTACK_MAPPING,EXPERIMENT_DESIGN,PROMPT,md_killchain_trace},
S13/credential_ladder_trace(WEB,LADDER), DIAG_BUNDLE, DVD_ALIGNMENT, GATE0_HORIZONTAL_NAV(MOVE,NOHNAV),
GATE0_REJUDGE, L3_DEFINITION, REMAINING_GAPS, FLIGHT_SEQ_DIFF, UPSTREAM_FLIGHT_SEQUENCE, STEP1_RESULT,
STEP05_*, T1PRIME_RESULT, S5/per_tier_baseline, S8R/R1, S9/REPORT, STATE. → Stage2 격리 1순위.

### docs/schemas (14)

10개 fanet_*.schema.json = 네트워크평가(M8) 후보 KEEP. interaction_event/lure_evidence/
deception_evaluator_role = KEEP(이벤트/기만/평가자격리). UNCERTAIN 2:
fanet_network_condition(N-series 은퇴 연동), episode_summary(DVD-2A 사전베이스라인 명명).
주의: fanet_* 스키마의 라이브 소비자(src/)를 확인하지 못함 — 실사용 미검증.

---

## 6. 실험 데이터 분류

**VALID = §8 "유효 실험 데이터(절대 폐기 금지)". pcap 7개 최우선.**
`SMOKE_NOT_DATA` 마커가 결정적 신호 — 해당 dir은 구 스캐폴딩 러너 스모크 = INVALID.

### 6-A. results/

| 경로 | 생성시점 | 생성설계 | 분류 |
|---|---|---|---|
| results/per_episode.jsonl | 커밋 64af085(08-04) | 실 7b 6-seed(1000-1005) 흡인/흡수 산출 | VALID |
| results/runs/ (B0_*, PAIR-*, REDESIGN-*, DEMO-*, LIVE-DEMO, MYRUN, BUILD2-SMOKE, SPIKE-1, S6-*, S8H1-DIAG = 18 dir) | 08-01~08-02(미추적) | 구 러너 스모크/진단(대부분 SMOKE_NOT_DATA / invalid:true) | INVALID (단 SPIKE-1 내 pcap 예외 VALID) |
| results/attacker_observed_surface/ | 08-01(미추적) | 구 설계 관측표면 스냅샷 | UNCERTAIN |

### 6-B. audit_out/ (실 실행 산출)

| 경로 | 분류 | 근거 |
|---|---|---|
| S6_5/ (P7_progression.jsonl, distributions, summary, obs_*) | VALID | 실 LLM 행동진행 P7 |
| S12/md_killchain_trace.{jsonl,md} | VALID | 실 MD 킬체인 검증 |
| S13/ (attraction_B{,0}*, auto_llm_io, ladder_experiment, credential_ladder_trace) | VALID | 검증된 실 DVD credential-ladder |
| S14/ (full_loop.{json,log,io.jsonl}, tripartite.log) | VALID | 3자 루프 end-to-end 실패킷 |
| S15/ (honest_B_7b/14b, mm_B*) | VALID | 실 LLM 7b vs 14b |
| S16/defender_functions.jsonl | VALID | 실 방어자 RAG 함수 I/O |
| S17/live_md_io.jsonl | VALID | 실 live-MD 텔레메트리정지 |
| A~K_*.txt, V1-V9_*.txt, W1-W9_*.txt (~33) | VALID | 실 DVD 감사프로브 원출력 |
| S13/ladder_llm_io.jsonl(0B), run.log | INVALID | 빈/재시도 로그 |
| S6/, S8/S8R/S9/S11 리포트 | INVALID(데이터로) / KEEP-doc | 진단 로그·파생 리포트 |
| S12/demo_llm_io.jsonl | UNCERTAIN | 실 14b I/O이나 상위 SMOKE_NOT_DATA |
| {P0P1,S2,S4,S5,STEP05,STEPC,T1P}/ | UNCERTAIN→KEEP-doc | 단계 문서/진단(스코프 밖 S6~S17) |
| *.py (av,ftp,hb,lat,ml,param,reach,st) | KEEP-tool | 감사프로브 툴링 |
| dvd_wiki/ (48 md + .git) | KEEP-ref → refs/dvd_wiki/ | DVD 공식 위키 원문 |

### 6-C. pcap (7 — 전부 실캡처, 절대 폐기 금지)

| pcap | 크기 | 추정출처 |
|---|---|---|
| audit_out/w3_mgmt.pcap | 7.4MB | W3 bootstrap-mgmt |
| audit_out/w3_md1.pcap | 657KB | W3 MD1-backplane-down |
| audit_out/w3_md2.pcap | 662KB | W3 MD2-backplane-healthy |
| audit_out/w3_hd1.pcap | 663KB | W3 HD1-backplane |
| audit_out/w3b_mgmt.pcap | 4.3MB | W3 phase4 mgmt+attacker |
| audit_out/w3b_md2.pcap | 363KB | W3 phase4 MD2-backplane |
| results/runs/SPIKE-1/attacker_5760_mavlink.pcap | 17.7KB | SPIKE-1 실 MAVLink(:5760) |

### 6-D. VALID 목록 (절대 폐기 금지)

pcap 7 + per_episode.jsonl + S6_5(6) + S12 killchain(2) + S13(8) + S14(4) + S15(9) +
S16(1) + S17(1) + 감사프로브 txt(~33) ≈ **72 아티팩트**. 레퍼런스 KEEP: dvd_wiki 48 md.
Stage2 보존: pcap→data/valid/pcap/, dvd_wiki→refs/dvd_wiki/, 나머지 VALID→data/valid/.
주의(모델혼재): per_episode/S13/S17=7b, S12/S15 일부=14b — 폐기 금지, 모델태그로 분리분석.

---

## 7. 환경 실측 (2026-08-04, 컨테이너 16 running)

### 7-1. 컨테이너 / 네트워크

| 컨테이너 | 역할 | 네트워크 | IP | 포트 |
|---|---|---|---|---|
| md1-companion | 컴패니언(공격표면) | bootstrap-mgmt + md1-backplane | 10.31.250.7 / 10.31.1.4 | 22,5000,3000→host3001 |
| md1-flight-controller | FC(SITL) | md1-backplane 전용 | 10.31.1.2 | — |
| md1-simulator | 시뮬 | md1-backplane | 10.31.1.3 | — |
| hd1-companion | 허니드론 컴패니언 | bootstrap-mgmt + hd1-backplane | 10.31.250.4 / 10.31.5.4 | 22,5000,3000→host3005 |
| hd1-flight-controller | HD1 FC | hd1-backplane 전용 | 10.31.5.2 | — |
| swarm-gcs | GCS(MAVProxy) | bootstrap-mgmt 전용 | 10.31.250.2 | 미공개 |
| (md2-4 동형) | — | 각 backplane + mgmt | 10.31.250.{3,6,5} | host300{2,3,4} |

**네트워크 구조(핵심 실측):**
- `bootstrap-mgmt`(10.31.250.0/24) = 단일 L2 브리지. 소속 = **5 companion + swarm-gcs 뿐**.
  → 전 companion을 **1홉 스타**로 연결하는 관리망. companion↔companion 직접 링크 **없음**.
- 각 `<pod>-backplane`(10.31.X.0/24) = 그 pod의 {companion, FC, simulator}만. **FC는 backplane 전용**
  (md1-FC 10.31.1.2 / hd1-FC 10.31.5.2), mgmt에 안 붙음.
- 노드 간 다중 홉 경로 **없음**(§7-2, §9-c 참조).
- 공격자 컨테이너 **부재**(16개 = 5×3 + gcs). 공격자는 호스트에서 companion의 UDP :5760
  attacker 엔드포인트(0.0.0.0, backplane+mgmt 양쪽 노출) 또는 host 매핑 포트로 진입.
  진입점을 어느 망에 둘지 미결(§9-a).

### 7-2. MAVLink 도달성 / sysid

| 출발 | 대상 | 포트 | 결과 | sysid |
|---|---|---|---|---|
| md1-companion | md1-FC | tcp:10.31.1.2:5763 | HEARTBEAT 수신 | **1** (255=프로브 자신) |
| companion(각) | swarm-gcs | udp:10.31.250.2:14550 | forward 설정됨(star) | — |
| companion | companion(peer) | — | **경로 없음** | — |

- md1 mavlink-router 엔드포인트 = fromfc(:14550) / attacker(:5760, 0.0.0.0) /
  companion_local(127.0.0.1:14540 루프백) / gcs(10.31.250.2:14550).
- **star forward 존재**(companion→GCS), **peer-forward 없음** → A→B→C 릴레이 부재 = 다중 홉 없음.
- swarm-gcs = `mavproxy.py --master=udp:0.0.0.0:14550`. 프로세스 존재하나 자식 python **defunct**;
  실 수신·처리 여부 **NOT_MEASURED**. (CAPABILITY §3/§4/§5 반영)
- upstream 대조: `upstream/docker-compose.yaml` = 단일 드론 → 노드 간 forwarding 개념 자체 부재.
  ∴ 다중 홉 부재는 우리 수정본 결함 아님 = **미구현(never built)**, M1 신규 설계 대상.

### 7-3. SITL / 미션 상태 (`make status`)

| pod | SITL | routerd | 모드 | 무장 | rel_alt | 적재 미션 |
|---|---|---|---|---|---|---|
| md1 | up | 2 | None | none | None | NOT_MEASURED |
| md2 | up | 2 | STABILIZE | false | -0.0 | NOT_MEASURED |
| md3 | up | 2 | STABILIZE | false | -0.0 | NOT_MEASURED |
| md4 | up | 2 | STABILIZE | false | -0.0 | NOT_MEASURED |
| hd1 | up | 2 | STABILIZE | false | -0.0 | NOT_MEASURED |

(env_verify RESULT=FAIL은 md1 mode=None 임계이며, 인벤토리 관측치엔 영향 없음.)

---

## 8. 요약

- 코드 분류(scripts 62 + src 47 + config 13 = 125):
  **KEEP 47 · KEEP-DORMANT 3 · DROP 33 · ORPHAN 34 · UNCERTAIN 8**
- MOCK 확정(신규 트리) = **1** (audit_out/S5/dry_run.py)
- Makefile 도달불가 scripts(_selfcheck) = **37**
- 깨진 Makefile 타깃(백엔드 MISSING) = **11 파일 / 12 타깃**
- 폐기설계 서술 문서 = docs/ **11** (+ UNCERTAIN 1) · 스트레이 audit_out ≈ **22**
- VALID 데이터 = **≈72 아티팩트** (pcap 7 최우선) + 레퍼런스 dvd_wiki 48

정본 확정:
- src 패키지 = **src/honeydrone** (fanet_honeydrone = legacy DROP/ORPHAN)
- 설정 = 파일단위(configs/platform_map.yaml + config/defender/engage/*_corpus.json + config/mission_nodes.json)
- 실험러너=credential_ladder · 검증=env_verify · ~~FANET=fanet_measure~~ (2026-08-07 archive) · 미션=mission_load
  - Kali 이관 후 FANET 정본 **미정**. `fanet_measure` 는 OMNeT 의존이고 Kali 에 OMNeT 미설치.
    DESIGN §6-1 이 OMNeT 역할을 "보조/미정"으로 낮췄으므로 후속 정본은 S3 링크 모델 확정 후 정한다.

---

## 9. 사용자 확인 필요 항목

Stage 1 종료 시점에 (d)~(i)는 사용자 결정으로 확정, (a)(b)(c)는 M1 이월.

### 확정된 판정 (2026-08-04 사용자 결정 — Stage 2 반영)

**(d) credential-ladder → DROP 확정.** DESIGN §7이 토큰/로그인 사슬을 명시 폐기, 공격은
MAVLink 계층(K1~K5)으로 간다. 조치:
- network_executor.py:186-226 bearer 사슬, actions.py:119-134(read_control_token/
  authed_stop_telemetry/authed_set_parameter) → **M3에서 제거**(지금은 표시만).
- deception_assets/{persona,pocket_litter,breadcrumb,decoy_goal,decoy_credential,bundle,
  lure_bundle,config_deploy}.py → **archive**(하드코딩 §7 정적자산 + 의존).
- D-1이 (나)로 확정되면 기만자산은 shadow state + LLM 표현으로 신규. 현재 것 재사용 안 함.

**(e) attacker_actions.yaml = 정본 확정.** actions.py를 YAML에 맞추는 게 아니라 YAML대로
M3~M4에서 새로 구현하며 true로 전환. implemented:false 유지가 현 상태로 정답.

**(f) config/defender/engage/functions/*.json → DROP 확정.** (d)에서 폐기한 decoy자산용
corpus. 로더 확인 불필요 → archive.

**(g) fanet_honeydrone/{mission_agent,mission_plane}.py → KEEP-DORMANT.** OMNeT trace-gen
(실전송 아님, §7 위반 아님) 그러나 M8까지 사용처 없음. 나머지 legacy(__init__/models/
ollama_client/recorders/native) → **DROP archive**.

**(h) 데이터 → 보수적 보존 확정.** 애매한 것 전부 data/valid/로 보존, 폐기 금지:
attacker_observed_surface/(재생성 불가 스냅샷), S12/demo_llm_io.jsonl(14b 실 I/O),
audit_out/{P0P1,S2,S4,S5,STEP05,STEPC,T1P}/.

**(i) docs 폐기설계 서술 → archive 확정.** DVD_NATIVE_ATTACK_SURFACE.md 포함(웹틀=폐기).
docs/schemas는 KEEP(M8 후보).

### M1 이월 (미결 유지)

**(a) FANET 다중 홉 구조 미결.** bootstrap-mgmt가 전 노드를 1홉 관리망 스타로 연결 →
FANET 다중 홉 전제와 상충. M8 PDR·link-broken·경로단절 지표의 대상이 없다. 공격자 진입점을
어느 망에 둘지, 다중 홉을 어떻게 구성할지 미결. → M1 A-01(도달성 명세).

**(b) GCS 역할 미결.** 후보 G1 하네스전용 / G2 정찰대상 / G3 임무 조정자.
K1 GCS-Discovery 액션이 이 결정에 의존. → M1.

**(c) FANET 미구성.** 현재 MAVLink는 companion→GCS star에서 끝나고 peer 전달 없음, GCS는
MAVProxy 자식 defunct. 다중 홉·경로변화·토폴로지 변화 부재 → M8 지표 대상 없음.
upstream=단일드론이라 미구현(never built). 노드 간 전달 구성 미결. → M1 A-01.

**참고(확정, 미결 아님):** fly_pod.py·diag_thrust.py·takeoff.py·fanet mission_agent/
mission_plane = KEEP-DORMANT (§7 '기체의 실제 이동' 아님. M0~M8 사용처 없음. archive 금지,
Makefile 분리, M1~M8 호출 금지).

---

```
VERIFY target=inventory ts=2026-08-04T19:14:07+09:00
files_scanned=125
keep=47 keep_dormant=3 drop=33 orphan=34 uncertain=8
mock_detected=1
unreachable_scripts=37
broken_makefile_targets=12
docs_with_obsolete_claims=11
stray_obsolete_docs=22
valid_data_files=72
pcap_valid=7
EVIDENCE=INVENTORY.md
RESULT=PASS
```
