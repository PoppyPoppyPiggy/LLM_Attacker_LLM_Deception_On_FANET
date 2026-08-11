RETIRED 2026-08-09 — 폐기 설계 클러스터 (삭제 아님, 격리)

근거: DESIGN.md §0 「허니드론 연구 및 실험 정의서」(상위 정본).
      CLAUDE.md §1-4 에 따라 삭제하지 않고 git mv 로 격리한다.

왜 한 번에 옮겼는가
  runner/episode.py 가 폐기 대상 전부를 import 하는 허브였다. episode.py 를 남기면
  actions/agent/network_executor/classify 가 전부 살아있는 참조를 갖게 되어 어느 것도
  안전하게 격리할 수 없다. 그래서 클러스터 단위로 함께 옮겼다.

옮긴 것과 사유
  runner/episode.py            폐기 설계(B0/B 2조건, role 기반 판정)의 러너 허브
  cli.py                       B0/B 조건 전용 관측 CLI. episode 의 유일한 소비자
  attacker/actions.py          YAML 레지스트리를 우회하는 하드코딩 액션 목록
  attacker/agent.py            killchain.py 와 기능 중복 (공격자 LLM 호출)
  attacker/network_executor.py DESIGN §7 이 폐기한 bearer-token 사슬(186-226) 잔존
                               + killchain.py 와 MAVLink 실행 중복
  evaluator/classify.py        role 이름으로 침해를 분류. DESIGN §0 결정 12 위반
                               ("HD FC 는 실제로 변경되되 임무가 없어 손실 0" = RETIRED)
  defender/policy.py           방어자를 응답 텍스트 생성기로 규정. 결정 4·5 위반
  defender/responder.py        hd1 자기 응답 경로 밖의 별도 TCP 서버
  scripts/credential_ladder_experiment.py   HTTP credential-ladder 공격 사슬 (§7 폐기)
  scripts/test_honeydrone.py   responder 기반 테스트. 두 번째 testbed entrypoint 였다
  tests/unit/test_actions_new.py            actions.py 전용
  tests/unit/test_actions_sanitize.py       actions.py 전용
  tests/unit/test_evaluator_classify.py     classify.py 전용
  tests/unit/test_ledger.py                 attacker.actions 를 import
  tests/integration/test_build2_real_attack.py  network_executor + classify 를 import

옮기지 않은 것과 사유 (폐기 목록에 없음 — 이동 반경 최소화)
  attacker/objective.py    runner/manifest.py 와 2개 테스트가 사용 중
  runner/{ledger,manifest,hygiene,takeoff}.py
                           episode 제거로 고아가 되었으나 폐기 설계가 아니다.
                           runner/ledger.py 는 append-only 정보원장이고,
                           evaluator/ledger.py 는 backplane 등급 판정으로 기능이 다르다.
                           "단일 event ledger" 정본 지정은 미결.
  evaluator/{verify,groundtruth}.py
                           backplane 기반이라 결정 12 와 충돌하지 않는다.
                           evaluator/ledger.py 와 일부 중복 — 통합 여부 미결.
  deception_assets/        §7 정적 템플릿 판정은 별건. 이번 범위 밖.

경계 검사
  archive 된 모듈을 import 하는 active 코드: 0건
  잔존 테스트: 28 passed, 1 skipped
