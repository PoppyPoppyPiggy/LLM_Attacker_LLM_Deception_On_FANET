# INVENTORY — 작성 양식

**이 양식의 표 구조와 섹션 번호를 그대로 유지하라.** 임의로 재구성하지 마라.
근거는 grep 결과나 `파일:라인` 으로만. **기존 md 문서를 근거로 인용하지 마라.**

---

## 1. 코드 인벤토리

대상: `scripts/` `eval/` `attacker/` `defender/` `deception_assets/` `config/`
`dvd/overlay/` `tests/` 루트 스크립트

| 경로 | Makefile 호출 | import 참조 | 분류 | 근거 |
|---|---|---|---|---|
| | 타깃명 또는 NONE | 건수 | KEEP/DROP/ORPHAN/UNCERTAIN | grep 결과 |

분류 기준:
- `KEEP` — DESIGN.md §8 유지 대상
- `DROP` — DESIGN.md §7 폐기 목록
- `ORPHAN` — Makefile 도달 불가 + import 참조 0건
- `UNCERTAIN` — 판단 불가 (사용자 확인 필요)

## 2. 호출 그래프

```
make <타깃> -> <스크립트> -> <import 모듈>
```
전 타깃에 대해 작성. 마지막에 **그래프에 도달하지 않는 파일 전체 목록**.

## 3. 중복 구현 그룹

| 기능 | 파일들 | 정본 | 판정 근거 |
|---|---|---|---|

최소 확인 대상: MAVLink 연결 / 미션 적재 / SITL 기동·리셋 / 응답 생성 / 측정·판별

## 4. 의심 코드 (R4 위반)

`make audit-suspicious` 결과를 근거로 작성.

| 파일:라인 | 패턴 | 실제/모의 | 판정 근거 |
|---|---|---|---|
| | S1~S11 중 | REAL/MOCK/UNCERTAIN | 왜 그렇게 판단했는가 |

**MOCK 으로 판정된 것은 전부 나열하라. 이것이 신뢰할 수 없는 코드의 목록이다.**

## 5. 문서 전수 조사

| 경로 | 폐기 설계 서술 | 수치 포함 | 재현 근거 |
|---|---|---|---|
| | 있음/없음 + 어떤 것 | 있음/없음 | 있음/없음 |

폐기 설계 서술 체크 항목:
웹UI·로그인·토큰 킬체인 / companion-mediated guidance / "수평 항법 부재" /
"AUTO 미작동" / OMNeT 실전송 / Belief Observer / 스캐폴딩 위에서 얻은 "자율화 성공"

## 6. 실험 데이터 분류

| 경로 | 생성 시점 | 생성 설계 | 분류 |
|---|---|---|---|
| | 커밋 | 어떤 설계로 만들어졌나 | VALID/INVALID/UNCERTAIN |

**VALID 는 어떤 경우에도 폐기 대상이 아니다.**

## 7. 환경 실측

### 7-1. 컨테이너
| 컨테이너 | 역할 | 네트워크 | IP | 포트 |
|---|---|---|---|---|

### 7-2. MAVLink 도달성
| 출발 | 대상 | 포트 | 결과 | 관측된 sysid |
|---|---|---|---|---|

**sysid가 실제로 열거되는지가 M1의 핵심이다.**

### 7-3. SITL / 미션 상태
| pod | SITL PID | 모드 | 무장 | 적재 미션 항목 수 |
|---|---|---|---|---|

## 8. 요약

- KEEP / DROP / ORPHAN / UNCERTAIN 각 건수
- MOCK 판정 건수
- Makefile 도달 불가 스크립트 건수
- 폐기 설계 서술을 포함한 문서 건수
- VALID 데이터 건수

## 9. 사용자 확인 필요 항목

`UNCERTAIN` 으로 분류한 것 전부를 여기 다시 나열하고, 무엇을 확인해야 하는지 적어라.

---

```
VERIFY target=inventory ts=<iso8601>
files_scanned=<n>
keep=<n> drop=<n> orphan=<n> uncertain=<n>
mock_detected=<n>
unreachable_scripts=<n>
docs_with_obsolete_claims=<n>
valid_data_files=<n>
EVIDENCE=INVENTORY.md
RESULT=PASS
```
