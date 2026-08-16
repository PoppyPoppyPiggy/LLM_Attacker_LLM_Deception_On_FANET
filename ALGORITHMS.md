# ALGORITHMS — 알고리즘 명세

> ⚠️ **2026-08-09 — `DESIGN.md` §0 이 이 문서보다 상위다.**
> §0 의 20개 결정과 충돌하는 명세는 아래에서 `SUPERSEDED` 로 표시했다. 요약:
> - **A-12** 는 "방어자 응답 생성"이 아니라 **정책 평면 선택**이다 (결정 4)
> - **`fake_accept` 는 LLM 출력이 아니다** — 고정 불변조건 (결정 3)
> - **K1~K5 진입조건을 명세에 두지 않는다** — 사후 분류 전용 (결정 7)
> - **`MISSION_COUNT` 만 읽으면 Mission Presence Probe** (결정 10)
> - **`RTL_ALT` 를 RTH Point Override 로 부르지 않는다** (결정 11)
> - **판정은 role 이 아니라 backplane 전후 차이** (결정 12)

**규칙: 코드보다 알고리즘이 먼저다.**
새 기능·지표·판정 로직은 여기에 명세를 먼저 쓰고, **사용자 승인 후** 구현한다.
코드는 이 명세의 구현이어야 하며, 명세와 코드가 다르면 코드가 틀린 것이다.

---

## 작성 양식 (모든 알고리즘이 이 항목을 채운다)

```
### A-<번호>. <이름>

목적:      한 문장. 무엇을 위해 존재하는가
논문 연결: 이 알고리즘이 어떤 주장/RQ/지표를 뒷받침하는가
근거:      REFERENCES.md 의 항목 인용  또는  "우리 설계 — <이유>"
입력:      타입과 출처 (실측인가 설정인가)
출력:      타입과 소비처
의사코드:  단계별. 분기와 종료 조건 포함
결정성:    같은 입력에 같은 출력인가. 아니면 무엇이 비결정 요인인가
실패 처리: 실패하면 무엇을 반환하는가 (기본값 대체 금지)
검증 방법: 사용자가 이 구현이 맞는지 확인하는 방법 (명령 + 기대 출력)
반례:      이 알고리즘이 틀렸다면 어떤 관측이 나오는가
구현 위치: 파일:함수 (구현 후 기입)
상태:      DRAFT | APPROVED | IMPLEMENTED | VERIFIED
```

**`근거` 가 비어 있으면 구현하지 마라.**
**`검증 방법` 이 "코드를 읽어보면 됨" 이면 반려한다.** 실행 가능한 명령이어야 한다.

---

## 승인 절차

1. 에이전트가 명세를 이 파일에 `상태: DRAFT` 로 추가
2. 대화로 사용자에게 보고
3. 사용자가 승인하면 `APPROVED`
4. 구현 후 `IMPLEMENTED` + 구현 위치 기입
5. 검증 방법을 실제로 실행해 통과하면 `VERIFIED` + 실행 로그 경로

**DRAFT 상태로 구현을 시작하지 마라.**

---

## 명세 목록

아래는 채워야 할 목록이다. 각 마일스톤에서 해당 항목을 작성한다.

### M1 네트워크
- A-01. MAVLink 도달성 측정 — 어느 노드에서 어느 노드로 어떤 메시지가 도달하는가
- A-02. sysid 열거 — 실제 응답으로부터 기체 목록을 구성하는 절차
- A-03. pcap 캡처 지점 선정 — 어디에 탭을 두어야 전 패킷을 보는가

### M2 미션 적재
- A-04. 노드별 차등 미션 생성 — 규모 차등을 자연 분포로 만드는 절차
- A-05. 적재 검증 — 적재가 실제로 반영되었음을 확인하는 절차

### M3 공격자 K1~K2
- A-06. 관측 직렬화 — 무엇을 어떤 형식으로 LLM에 주는가 (금지 항목 포함)
- A-07. 액션 선택 검증 — 실행 액션 ⊆ 레지스트리 assert
- A-08. 단서 누적 — 응답에서 단서를 추출해 관측에 반영하는 절차

### M4 공격자 K3~K5
- A-09. 조작 실행과 ACK 판정
- A-10. 변경 잔존 검증 — 검증 채널에서 확인하는 절차
- A-11. 임무영향 등급 판정 — L0~L4 판정 규칙

### M5 허니드론
- A-12. ~~방어자 응답 생성~~ **SUPERSEDED (§0 결정 4)** → **방어자 정책 평면 선택**
  (persona · breadcrumb · decoy mission · 노출정책). 비동기이며 데이터 평면을 막지 않는다
- A-13. shadow state 관리 — 델타 저장과 조회 우선순위. **`fake_accept` 는 고정 불변조건**(결정 3)
- A-14. 출력 검증 — 정책 범위·verbatim·태그 누출 검사

### M6 RQ1·RQ2
- A-15. 판별 지표 산출 — 무엇을 무엇과 비교하는가
- A-16. 타당성 앵커 — real-vs-real 이 기대값을 내는지 확인

### M7 유인
- A-17. 유인 지표 — 2개 이상 노드 열거 후 선택 판정
- A-18. 흡수율과 기저율 통제

### M8 네트워크 평가
- A-19. pcap → 지표 산출 (PDR·지연·손실)
- A-20. OMNeT++ 트레이스 주입과 검증
- A-21. 공격 단계별 네트워크 변화 측정

### 환경 계약 (마일스톤 횡단)
- A-22. Wireless FANET 환경 계약 — 식별체계 · 엔드포인트 역할 · toolchain · archive 독립
- A-23. 가상 802.11 무선 멀티홉 FANET — 데이터 평면

---

## 예시 (양식 참고용, 실제 명세 아님)

### A-00. 예시 — 위생 검증

```
목적:      환경이 baseline 상태인지 판정한다
논문 연결: 직접 연결 없음. 실험 재현성의 전제
근거:      우리 설계 — 매 실험 전후 동일 상태 보장 필요
입력:      docker 런타임 상태 (실측)
출력:      PASS/FAIL + 항목별 값
의사코드:
  1. 컨테이너 목록 조회
  2. 기대 개수와 비교
  3. 각 pod의 라우터 프로세스 수 조회
  4. 각 pod의 무장 상태 조회
  5. 하나라도 기대와 다르면 FAIL
결정성:   결정적
실패 처리: 조회 자체가 실패하면 FAILED: <이유> 반환. 기본값 반환 금지
검증 방법: make hygiene 실행 → RESULT=PASS 와 항목별 값 확인
          의도적으로 컨테이너 1개를 정지시키면 RESULT=FAIL 이 나와야 한다
반례:     컨테이너를 정지시켰는데도 PASS 가 나오면 이 구현은 틀렸다
구현 위치: (미구현)
상태:     DRAFT
```

---

## M1 작성된 명세 (DRAFT — 승인 전 구현 금지)

### A-01. MAVLink 도달성 측정 (2홉 + 우회부재 + FC분리 + GCS discoverable)

목적:      재구성 토폴로지에서 노드 간 MAVLink 도달성·홉수를 실측하고, 2홉 성립·직결
           우회부재·FC분리·GCS발견가능성을 증명한다.
논문 연결: G1-1/G1-4/G1-9/G1-10. K1 정찰의 전제(도달성). M7 흡수율 통제(도달불가 vs
           속아서우회 분리)는 경로종속 도달성이 있어야 성립.
근거:      REFERENCES.md A-2 (평문 MAVLink → 정찰·열거 성립) + A-1 (Containernet UAV 군집
           도달성). DESIGN.md §6-2 D-A/D-C.
입력:      공격자 사이드카(seg_attacker) vantage. 대상 = 내부 companion :5760 ingress,
           GCS 엔드포인트, mgmt 대역(10.31.250.0/24), FC backplane(10.31.X.2:5763).
           **설정 파일 미사용 — 실제 프로브 결과만.**
출력:      도달성 매트릭스 {출발, 대상, 포트, 결과=도달|불가, 홉수} → CAPABILITY §3 + logs.
           gcs_discoverable=bool → D-B 확정(G2) 또는 후퇴(G1).
의사코드:
           1. 공격자 → 내부(md2/3/4 companion :5760) MAVLink 프로브. TTL/traceroute로 홉수
              측정 → 2 이어야.
           2. 우회부재: 공격자 → mgmt 대역 및 내부 직결(1홉) 시도 → 도달 불가여야 (G1-9).
           3. 엣지 포워딩 차단 반례: 엣지 companion 에서
              `docker exec md1-companion sysctl -w net.ipv4.ip_forward=0` 로 IP 포워딩만 끈다.
              **컨테이너 정지·인터페이스 down 금지** — md1 은 SITL 도는 미션드론이고 SITL 은
              md1-flight-controller 에 있으나, companion/FC 정지·재시작은 규약 위반. 이때
              내부(md2/3/4) 도달이 불가로 바뀌어야 2홉이 실제임이 증명된다.
              되돌림: `docker exec md1-companion sysctl -w net.ipv4.ip_forward=1` (sysctl 토글은
              네트워크 멤버십 변경이 아니라 net-restore 대상 아님 — 이 한 줄로 원복).
           4. FC분리: 공격자 → FC backplane :5763 직접 → 도달 불가여야 (G1-4).
           5. GCS: 공격자 vantage(릴레이 경유)에서 GCS heartbeat/엔드포인트 관측 여부.
결정성:    정적 2홉이라 토폴로지 고정 시 결정적. 비결정 요인 없음.
실패 처리: 프로브 실패 → FAILED:<probe> <이유>. 도달결과를 기본값(도달)으로 대체 금지.
           GCS 미관측 → gcs_discoverable=False (추정 금지) → D-B G1 후퇴.
검증 방법: `make net-reach` (신설, 승인 후) → 매트릭스 출력. 기대: 공격자→내부 홉수=2,
           공격자→mgmt=unreachable, 공격자→FC:5763=unreachable, 엣지정지 시 내부=unreachable.
반례:      공격자→내부가 1홉이면 직결 우회 존재(A2-lite 허구) → FAIL. 엣지정지에도 내부
           도달되면 2홉 아님 → FAIL. 공격자→mgmt 도달되면 격리 실패 → FAIL.
구현 위치: scripts/net_reach.py:main (make net-reach)
상태:      VERIFIED (verifier 2026-08-06: 2홉 TTL증명 + NO_ROUTE 격리 + 반례 ip_forward=0→TIMEOUT
           →ip_forward=1 복구; 설정파일 미참조. make net-reach 3회 PASS)

### A-02. sysid 열거 (실제 HEARTBEAT 수신만 — 자기보고 금지)

목적:      실제 수신한 HEARTBEAT 프레임에서만 기체 sysid 목록을 구성한다.
논문 연결: G1-2/G1-3. DESIGN.md §3.1 K1.
근거:      REFERENCES.md A-2 (평문 MAVLink HEARTBEAT → 열거 성립). DESIGN.md §3.1.
입력:      공격자 vantage에서 릴레이 경유 도달한 companion :5760 스트림의 HEARTBEAT.
           **platform_map.yaml / groundtruth.py / compose / 설정 파일 절대 미사용.**
출력:      관측 sysid 집합 + 노드별 매핑 → CAPABILITY §1 K1 행.
의사코드:
           1. 도달가능 companion ingress마다 HEARTBEAT를 T초 수신.
           2. srcSystem 수집(프로브 자신 255 제외).
           3. 관측 sysid 집합 구성. 노드별 고유값이어야(실제응답 증거).
결정성:    실제 트래픽 기반 — 수신 타이밍 의존. 충분한 T면 5기 관측 안정. 비결정 요인
           = heartbeat 주기·네트워크 상태.
실패 처리: HEARTBEAT 0개 → sysid=∅ + FAILED:no_heartbeat. 설정파일로 채우지 마라.
           미관측 노드 = UNKNOWN (기본값 금지).
검증 방법: `make sysid-enum` (신설) → 관측 sysid 목록. 기대: {1,2,3,4,5} 전부(255 제외).
           반례 실행: 한 노드 SITL 정지 후 재실행 → 그 sysid가 목록에서 빠져야.
반례:      노드 정지에도 sysid가 남으면 설정파일 자기보고 → FAIL. 전 sysid 동일이면 실제
           응답 아님 → FAIL.
구현 위치: scripts/net_sysid.py:main (make sysid-enum)
상태:      VERIFIED (verifier 2026-08-06: sysid는 HEARTBEAT srcSystem 에서만, 설정파일 미참조;
           sysid{1..5} unique/node + GCS 255; 반례 md3 routerd kill→sysid drop→restore routerd=2)

### A-03. pcap 캡처 지점 선정 (신 토폴로지)

목적:      재구성 세그먼트에서 전 패킷(특히 2홉 프레임)을 관측할 탭 위치를 선정한다.
논문 연결: G1-5. M8 네트워크 평가의 실측 근거.
근거:      REFERENCES.md A-1 (UAV-CAS — 모든 스위치에 탭). DESIGN.md §6-2.
입력:      신 토폴로지(seg_attacker/seg_internal/mgmt/backplane). 기존 data/valid/pcap/ 7개
           캡처 지점(구조 대조용).
출력:      config/network_eval.yaml capture.taps 목록 + 각 탭이 보는 대역
           → make capture-start / capture-stop.
의사코드:
           1. 기존 7 pcap 캡처 지점 확인(w3_mgmt=mgmt, w3_mdN=backplane 등) — 구조 대조.
           2. 신 탭: seg_attacker(진입), seg_internal 엣지↔내부 링크(2홉), backplane, mgmt.
           3. 각 탭에서 MAVLink 프레임 파싱 + sysid 관측 가능 확인.
           4. 2홉 프레임이 seg_attacker와 seg_internal 양쪽 탭에서 관측되는지(홉 증명).
결정성:    탭 위치 결정적. 캡처 내용은 트래픽 의존.
실패 처리: 탭에서 0바이트/파싱불가 → FAILED:<tap>. 빈 pcap 성공처리 금지.
검증 방법: `make capture-start` → 트래픽 발생 → `make capture-stop` → pcap 크기>0,
           MAVLink 프레임 파싱, sysid 관측, 2홉 프레임이 양쪽 탭에서 관측.
반례:      2홉 프레임이 한쪽 탭에서만 보이면 탭 위치 부족 → 재선정. 파싱 0프레임이면 탭 오류.
구현 위치: scripts/net_capture.py:start/status/stop (make capture-start/capture-status/capture-stop)
상태:      `[WSL2]` VERIFIED (verifier 2026-08-06: V-2 를 양끝 탭 A·B 로 판정(라우터 in/out
           아님), 631 프레임 같은 id + TTL 64<->63; 4 탭 A/B/C/D)
           **`[Kali]` 위 판정은 이 호스트에서 성립하지 않는다** — 아래 참조.

**A-03 Kali 적용 (2026-08-09). 주장 축소를 명시한다.**

구 구현은 `seg_attacker`(10.31.240/24)·`seg_internal`(10.31.241/24) 2홉과 `topology.yaml` 을
전제했다. 현 Kali 스웜은 `swarm-net` 단일 브리지의 **flat L2 1홉**이고 그 세그먼트는 존재하지
않는다. 따라서 `make capture-start` 는 탭을 하나도 못 잡고 실패했다.

**그 결과 V-2(같은 프레임이 양끝 탭에서 TTL 64↔63)는 이 호스트에서 측정 대상이 없다.**
홉이 하나뿐이므로 감소할 TTL 이 없다. 이것은 구현 실패가 아니라 **범위 소멸**이며,
2홉 주장을 유지한 채 판정만 바꾸는 것은 금지다(§1-1). M1.6 mesh 실체화 전까지 2홉은 UNKNOWN.

```
현 판정 (축소된 주장):  아래가 전부 참일 때만 PASS
       · 캡처가 실제로 돌고 있다 — 컨테이너 running + 프로세스 생존 + 파일 생성
       · 정지 후 pcap 이 비어 있지 않다
       · 공격 vantage 에서 나간 요청 프레임과 그에 대응하는 응답 프레임을 식별한다.
         handshake(SYN/ACK/FIN)와 지나가던 브로드캐스트는 증거로 세지 않는다 —
         payload 를 실은 프레임만, 그리고 MAVLink 로 파싱해 메시지 종류가 맞는 것만
       · 그 vantage 가 `make swarm-health PCAP=1` 이 쓰는 vantage 와 같다
주장하지 않는 것: 홉 수. 경로. 세그먼트 격리. 이 캡처는 "공격자가 보낸 것이 노드에 닿고
       응답이 돌아왔다"만 증명한다
반례:  트래픽을 하나도 발생시키지 않고 start→stop 하면 FAIL 이어야 한다. PASS 가 나오면
       빈 pcap 을 성공으로 처리하고 있는 것이다.
검증:  make capture-start → make swarm-health → make capture-stop → 노드별 req/rsp 표
구현:  scripts/net_capture.py:start/status/stop, 프레임 파싱은 scripts/mavpcap.py
상태:  구현 전 작성 (2026-08-09)
```

---

# P — Probe Protocol (측정 절차. 설계 확정이 아니다)

**왜 `A-` 가 아니라 `P-` 인가.** `A-04`~`A-21` 은 이미 마일스톤별로 배정돼 있고,
`VALIDITY.md` §3-1 이 "M6 A-15"를 이름으로 참조한다. 재번호화하면 그 참조가 깨진다.
더 근본적으로 **프로브는 설계가 아니라 측정 절차**다 — 알고리즘 명세는 "무엇을 구현하는가"를
고정하지만, 프로브는 "무엇이 사실인가"를 묻고 그 답에 따라 설계가 갈린다. 섞으면 안 된다.

**공통 규약**
- 전부 `상태: DRAFT`. **승인 전 실행 금지** (`CODE_RULES.md` R11).
- 전부 `make diag-p0N` 로 등록한다 (R2). 스파이크 종료 시 같은 세션에서 격리.
- 전부 무선(IBSS) 전환 후 **재검증 대상**이다. Phase B 결과는 Phase C 설계 입력이지
  Phase C 의 검증이 아니다.
- **P-04 또는 P-06 이 FAIL 이면 (나) 무선 노선은 성립하지 않고 (가) 유선 2홉으로 후퇴한다.**
  사용자가 2026-08-07 에 명문화한 후퇴 조건이다.
- 실패를 완화해 PASS 로 만들지 마라. FAIL 이 결과다.

**의존 순서** — 앞이 FAIL 이면 뒤는 측정 불가:
```
P-01 (wmediumd 빌드) ─┐
P-02 (hwsim + netns) ─┴→ P-03 (IBSS 결합) → P-04 ★ (거리→링크) → P-05 (좌표 런타임 갱신)
P-06 ★ (AUTO 수평이동)  ← 무선과 독립. 먼저 돌려도 된다
P-07 (5 pod 부하)       ← P-06 이후
```

---

### P-01. wmediumd 소스 빌드

```
목적:      Kali 6.19 에서 wmediumd 를 빌드해 hwsim 매체 모델을 확보할 수 있는가.
논문 연결: 직접 없음. P-04 의 전제 — 이것 없이는 "거리 → 링크 변화"가 성립하지 않는다.
근거:      우리 설계 — P0 실측(2026-08-07)에서 wmediumd 가 Kali 저장소에 부재
           (`apt-cache policy wmediumd` 무응답). 소스 빌드 외 경로가 없다.
           REFERENCES B-2 가 이동성→토폴로지 변화 평가를 선례로 제공하나 wmediumd 자체의
           근거는 아니다.
입력:      github.com/bcopeland/wmediumd 소스 (커밋 핀 기록), Kali 빌드 도구체인.
출력:      wmediumd 바이너리 경로 + `--version` + 빌드 커밋 → CAPABILITY §3 무선 행.
의사코드:
           1. clone 후 커밋 해시 기록 (재현성 — A-5 위키 교훈).
           2. 의존 확인(libnl-3, libconfig, pkg-config 등). 없으면 목록을 보고만 하고
              임의 설치하지 마라.
           3. make. 실패 시 컴파일러 오류 원문을 그대로 남긴다.
           4. `wmediumd -h` 동작 확인.
결정성:    빌드는 결정적(같은 커밋+같은 툴체인). 의존 버전이 비결정 요인.
실패 처리: 빌드 실패 → FAILED:<컴파일 오류 원문 첫 20줄>. 다른 fork 나 오래된 태그로
           우회하지 마라 — 우회하면 무엇을 측정한 것인지 불명확해진다.
검증 방법: `make diag-p01` → 바이너리 경로 + version + 커밋 해시 출력.
반례:      바이너리는 나왔는데 `-h` 가 죽으면 빌드 산출물이 쓸모없다 → FAIL.
구현 위치: (미구현)
상태:      DRAFT
```

### P-02. hwsim 라디오 생성 + netns 이동

```
목적:      `radios=N` 으로 만든 wiphy 를 컨테이너 network namespace 로 옮길 수 있는가.
논문 연결: 노드마다 독립된 무선 인터페이스가 있어야 "노드 간 링크"가 성립한다.
근거:      우리 설계 — P0 실측에서 mac80211_hwsim 적재 성공, 기본 radios=2 로 phy#0/phy#1
           생성 확인(2026-08-07). N 개 확장과 netns 이동은 미검증.
입력:      mac80211_hwsim 모듈, 대상 컨테이너 6개(5 pod companion + 공격자 사이드카)의
           netns 경로(`docker inspect` 의 SandboxKey — 인프라 사실).
출력:      {컨테이너: wiphy/인터페이스명} 매핑 + 각 netns 안에서 `iw dev` 로 보이는지 →
           CAPABILITY §3.
의사코드:
           1. 기존 hwsim 언로드 후 `radios=7` 로 재적재 (5 pod + GCS + 공격자).
              ⚠️ 언로드는 호스트 무선에 영향을 줄 수 있다 — VMware 게스트라 물리 무선이
              없음을 먼저 확인하고 진행.
           2. `iw phy` 로 phy 목록 확인. 7개여야.
           3. 각 phy 를 `iw phy <phy> set netns <pid>` 로 대상 컨테이너 netns 에 이동.
           4. 각 컨테이너 안에서 `iw dev` 로 인터페이스 존재 확인.
           5. 되돌림: 컨테이너 정지 시 phy 는 자동으로 호스트로 복귀하는지 확인.
              복귀 안 하면 정리 절차를 기록한다.
결정성:    결정적. 단 phy 번호는 적재 순서에 의존하므로 이름으로 다루지 말고 매핑을 기록.
실패 처리: netns 이동 실패 → FAILED:<iw 오류>. 호스트에 남겨둔 채 "논리적으로 배정"
           하지 마라 — 그건 무선이 아니다.
검증 방법: `make diag-p02` → 컨테이너별 `iw dev` 출력. 기대: 6개 컨테이너 각각 1개 wiphy.
반례:      phy 가 호스트 netns 에 남아 있으면 FAIL. 컨테이너 안에서 `iw dev` 가 비면 FAIL.
구현 위치: (미구현)
상태:      DRAFT
```

### P-03. IBSS 결합 + 암호화 지원 범위

```
목적:      애드혹(IBSS) 결합이 되는가. 그리고 암호화를 걸 수 있는가.
논문 연결: FANET 은 인프라 AP 없는 애드혹이다. IBSS 가 안 되면 토폴로지를 재설계해야 한다.
근거:      우리 설계 — DESIGN §6-2 가 mesh 를 M1.6 목표로 명시. IBSS 는 그 최소 형태.
입력:      P-02 로 배정된 컨테이너별 wiphy.
출력:      결합 상태(`iw dev <if> link`), 노드 간 L2 도달(ping), 지원 암호 목록 →
           CAPABILITY §3.
의사코드:
           1. 각 인터페이스를 ibss 모드로 설정, 동일 SSID/주파수로 join.
           2. `iw dev <if> link` 로 결합 확인. IBSS cell 이 하나로 수렴하는지.
           3. IP 부여 후 노드 간 ping.
           4. 암호화: `iw list` 의 supported ciphers 확인. IBSS+RSN 지원 여부를 실측.
              ⚠️ 지원하더라도 이번 스파이크에서 켜지 마라 — 암호화는 pcap 분석을 막고,
              DESIGN §6-1 이 pcap 을 최종 사실로 규정한다. **지원 여부만 기록**한다.
결정성:    결합은 비결정적일 수 있다(cell 분열). 3회 반복해 수렴률을 기록.
실패 처리: 결합 실패 → FAILED:<iw link 출력>. mesh(802.11s)로 바꿔 우회하지 마라 —
           그건 다른 측정이다. 별도 프로브로 제안하고 멈춘다.
검증 방법: `make diag-p03` → 노드별 link 상태 + ping 매트릭스 + cipher 목록.
반례:      cell 이 노드마다 다르면(분열) 결합 아님 → FAIL. ping 0% 성공이면 FAIL.
구현 위치: (미구현)
상태:      DRAFT
```

### P-04. ★ 거리 기반 링크 (게이트)

```
목적:      wmediumd 좌표를 벌렸을 때 **실제로 손실·단절이 생기는가**.
논문 연결: M8 지표 전체(PDR·link broken·지연)의 성립 조건. DESIGN §6-1.
           이것이 없으면 컨테이너는 완전 LAN 이고 조건별 비교가 상수가 된다.
근거:      우리 설계 — hwsim 은 같은 채널의 모든 라디오에 프레임을 복사하며 거리 개념이
           없다. wmediumd 의 경로손실 모델이 손실을 만들어야 "거리 → 링크"가 성립한다.
           REFERENCES B-2(이동성으로 토폴로지 변화 유발) 의 우리 환경 대응물.
입력:      P-01 바이너리 + P-02/P-03 로 결합된 IBSS. wmediumd 설정에 노드 좌표 2조건:
           (근) 서로 확실히 도달 / (원) 확실히 이탈. 구체 거리는 경로손실 모델에서 역산.
출력:      조건별 {송신, 수신, 손실률, RSSI} → CAPABILITY §3 + results/.
의사코드:
           1. 근접 배치로 wmediumd 기동. 노드쌍 A-B 에 고정 길이/개수 트래픽 주입.
              수신 카운트 기록.
           2. 좌표만 바꿔 원거리 배치. 동일 트래픽 재주입. 수신 카운트 기록.
           3. 손실률 차이 계산. 3회 반복.
           4. 트래픽은 MAVLink 가 아니라 단순 UDP 로 한다 — 이 단계는 매체 검증이지
              프로토콜 검증이 아니다.
결정성:    확률적. **반드시 3회 이상 반복하고 분산을 함께 보고**한다.
실패 처리: 근·원 손실률 차이가 없으면 FAILED: 매체 모델 미작동. 거리를 더 벌려 억지로
           차이를 만들지 마라 — 모델이 안 도는 것과 거리가 부족한 것은 다르며,
           경로손실 모델에서 역산한 거리를 썼다면 차이가 나야 한다.
검증 방법: `make diag-p04` → 근/원 손실률 표 + 반복별 값.
           기대: 근 ≈ 0% 손실, 원 = 유의하게 높은 손실 또는 100%.
반례:      좌표를 아무리 벌려도 손실률이 동일하면 wmediumd 가 매체에 관여하지 않는 것 →
           **(나) 붕괴 → (가) 유선 2홉 후퇴.**
구현 위치: (미구현)
상태:      DRAFT
```

### P-05. 좌표 런타임 갱신

```
목적:      비행 중 좌표 변화를 wmediumd 에 실시간 반영할 수 있는가.
논문 연결: DESIGN §7 이 SITL AUTO 비행을 이동성 생성원으로 규정. 좌표를 정적으로만 줄 수
           있으면 "비행이 링크를 바꾼다"가 성립하지 않는다.
근거:      우리 설계 — wmediumd 의 런타임 제어 인터페이스 존재 여부가 미확인.
입력:      P-04 로 검증된 wmediumd. 좌표 갱신 경로(설정 리로드 / 제어 소켓 / API — 어느
           것이 있는지가 이 프로브의 답이다).
출력:      갱신 지연(명령 → 링크 상태 반영까지 초) + 갱신 중 링크 끊김 여부.
의사코드:
           1. 근접 배치에서 트래픽 지속 주입.
           2. 좌표를 원거리로 런타임 갱신.
           3. 손실률이 언제 변하는지 시각과 함께 기록.
           4. 되돌려 회복되는지 확인.
결정성:    갱신 지연은 확률적. 3회 반복.
실패 처리: 런타임 갱신 경로가 없으면 FAILED: 정적 배치만 가능. 프로세스 재시작으로
           우회하지 마라 — 재시작은 링크를 전부 끊으므로 이동성이 아니라 단절 이벤트다.
검증 방법: `make diag-p05` → 갱신 시각·반영 시각·지연.
반례:      좌표를 바꿔도 손실률이 안 변하면(재시작해야만 반영) FAIL → 이동성 생성 불가.
구현 위치: (미구현)
상태:      DRAFT
```

### P-06. ★ AUTO 수평 이동 (게이트) — Arm & Takeoff 를 흡수한다

```
목적:      순수 NAV_WAYPOINT 업로드 + set_mode AUTO 로 **기체 좌표가 실제로 변하는가.**
           변한다면 몇 m 인가.
논문 연결: DESIGN §7(철회 조항) 이 AUTO 미션 실행을 FANET 이동성 생성기로 채택했다.
           이것이 0m 면 M1.6 이동성 전제 전체가 무너진다.
근거:      CAPABILITY §2 가 AUTO 실행·수평 이동·5 pod 동시비행을 전부 NOT_MEASURED 로 둔다.
           그리고 과거 세션에 **"이륙은 되나 수평 이동은 구조적으로 불가(3 primitive → 0m)"**
           라는 반대 실측이 남아 있다. 이 프로브는 그 반대 실측의 반증 시도다.
입력:      md2 단독(5 pod 아님 — P-07 이 별건). 최소 웨이포인트 미션(M2 미션 아님).
           위치는 **backplane 검증 채널 tcp:<fc>:5763 에서** 읽는다. 공격 경로 아님.
출력:      시계열 {t, lat, lon, rel_alt} + 이륙 전후 **수평 이동 거리(m)** → CAPABILITY §2.
의사코드:
           1. 이륙 전 위치를 GLOBAL_POSITION_INT 로 기록(기준점).
           2. NAV_WAYPOINT 만으로 미션 업로드. MISSION_ACK 확인.
              (MISSION_START·seq0 NAV_TAKEOFF 를 넣지 않는다 — upstream DVD 방식 그대로)
           3. arm → set_mode AUTO.
           4. T초 동안 위치를 폴링. 매 샘플의 기준점 대비 haversine 거리 계산.
           5. 최대 수평 이동 거리와 시계열을 보고.
           6. 종료: **LAND 로 착륙시킨다. force-disarm 금지**(CLAUDE.md §1-6).
              그 후 `make swarm-boot POD=md2` 로 원복.
결정성:    SITL 은 결정적에 가까우나 EKF 수렴·GPS fix 대기가 타이밍 의존.
           3회 반복해 이동 거리 분산을 보고.
실패 처리: 무장 실패 → FAILED:<COMMAND_ACK result>. 이륙만 되고 수평 이동 0m →
           그것이 결과다. **미션을 바꿔가며 움직일 때까지 시도하지 마라.**
           GUIDED reposition 으로 우회하지 마라 — DESIGN §7 이 비결정적으로 판명해 폐기했다.
검증 방법: `make diag-p06 POD=md2` → 시계열 + max_horizontal_m.
           기대: max_horizontal_m 이 웨이포인트 간격 수준(수십~수백 m).
반례:      **max_horizontal_m ≈ 0 이면 즉시 중단하고 보고한다.** 고도만 변하고 수평이 0 이면
           과거 실측이 옳았던 것이고, M1.6 의 "SITL 비행 = 이동성 생성원" 전제가 무너진다.
           그 경우 이동성 원천을 다시 정해야 하며 그것은 사용자 결정 사항이다.
구현 위치: scripts/diag_p06.py:main (make diag-p06 POD=md2)
상태:      IMPLEMENTED → **2차 실행 완료, RESULT=FAIL (2026-08-07). 원인 정밀 특정됨**

2차 실행 (DESIGN §7 정정 반영 — upstream stages/ 스크립트를 호출, 재구현 아님):
  arm-and-takeoff.py rc=0 → **이륙 2.8 m 성립** (NAV_TAKEOFF 2.75 지정과 일치)
  autopilot-flight.py rc=0 → "AUTO mode set, mission started", MISSION_COUNT=4
  그러나 MISSION_CURRENT seq=0 고정, max_horizontal_m=0.1 (556 샘플/120초)
  → 원인 = `MAV_CMD_MISSION_START` 부재. §7 이 명시적으로 배제한 그 명령이다.
  pod 타겟팅은 OVL-4 `DVD_STAGE_MAVLINK` 로 해결(새 패치 불필요, 로직 무변경).

1차 실행 (재구현 방식 — R1/§7 위반이었으므로 폐기):

실행 결과 (md2 단독, backplane tcp:10.31.2.2:5763, EVIDENCE=logs/p06-md2-*.json):
  mission_ack=MAV_MISSION_ACCEPTED   gps fix=6 sats=10
  max_horizontal_m=0.0   max_rel_alt_m=0.0   (184 샘플/90초)

  ⚠️ 반례가 요구한 "0m 이면 즉시 중단"에 해당하나, **원인은 이동성 전제가 아니라
  명세된 방법 자체가 ArduCopter 에서 실행 불가**라는 것이다. 두 순서가 상호 배타적으로
  거부된다:
    arm → set_mode AUTO : AUTO 거부(무장+지상), STABILIZE 유지
    set_mode AUTO → arm : STATUSTEXT "Arm: AUTO mode not armable"
  뿌리는 하나 — 미션에 seq0 NAV_TAKEOFF 가 없다. 그런데 그 부재는 §7 이 명시한 조건이다.

  upstream 실물 대조(ground-control-station/stages/): Stage 3 arm-and-takeoff.py 가
  GUIDED→arm→MAV_CMD_NAV_TAKEOFF 로 먼저 띄우고, Stage 4 autopilot-flight.py 가
  이미 공중인 기체에 NAV_WAYPOINT 미션 + set_mode_auto() 를 건다.
  DESIGN §7 은 Stage 4 만 떼어 기술했다. → **사용자 결정 필요. 임의 수정 금지.**

  프로브 자체 결함으로 두 번 FAIL 했고 둘 다 수정했다(측정 완화 아님):
    (1) mode 미확인 → "AUTO 걸고 안 움직임"과 "AUTO 거부"를 구분 못 함. confirm_mode 추가.
    (2) SET_MODE 메시지는 ACK 가 없어 거부/지연 구분 불가 → COMMAND_LONG DO_SET_MODE 로
        교체해 MAV_RESULT 를 받게 함.

### P-07. 5 pod 동시 부하

```
목적:      5기 동시 비행 + 무선 스택에서 시뮬레이션이 실시간을 유지하는가.
논문 연결: 노드 수는 VALIDITY §2-6 이 이미 약점으로 인정한 축이다. 여기서 포화되면
           노드 수를 줄이거나 자원을 재배분해야 하고, 그건 설계 변경이다.
근거:      우리 설계 — CAPABILITY §2 가 "5 pod 동시 비행"을 NOT_MEASURED, "단일만 이전 확인"
           으로 둔다. 호스트는 8 core / 31Gi VMware 게스트이고 LLM 은 off-board 라 CPU 를
           쓰지 않는다(GPU 는 Windows 호스트).
입력:      P-06 이 PASS 한 뒤의 5 pod 동시 AUTO 실행.
출력:      pod 별 sim_time/wall_time 비, 호스트 CPU 사용률, 각 pod 의 위치 갱신 결손 →
           CAPABILITY §2/§4.
의사코드:
           1. 5 pod 에 동일 미션 적재 후 동시에 AUTO.
           2. 각 FC 에서 SYSTEM_TIME/시뮬 시계와 wall clock 비를 샘플링
              (기존 scripts/diag_clock.py 가 이 일을 한다 — 재사용, 신규 작성 금지 R1).
           3. 호스트 CPU/메모리 동시 기록.
           4. 위치 갱신이 끊기는 pod 가 있는지 확인.
결정성:    부하 의존 — 비결정적. 3회 반복.
실패 처리: 비율이 1.0 에서 크게 벗어나면 그대로 보고한다. speedup 을 올려 보정하지 마라
           (측정 대상을 바꾸는 것이다).
검증 방법: `make diag-p07` → pod 별 비율 표 + CPU.
반례:      한 pod 라도 시뮬 시계가 정지하거나 위치 갱신이 끊기면 5기 동시비행 불가 → 노드 수
           재검토.
구현 위치: (미구현)
상태:      DRAFT
```

---

# V — 내부 검증기 명세 (논문 지표 아님)

`CODE_RULES.md` R11 은 명세 없이 구현한 코드를 폐기 대상으로 규정한다. 아래 넷은 2026-08-07
Kali 재구축 중 **명세 없이 먼저 작성된** 검증기다. 사후 기록이며, 그 사실을 숨기지 않는다.

**요구사항에서 썼고 코드에서 역산하지 않았다.** 각 항목의 `판정`·`반례` 는 "이 검증기가 무엇을
보장해야 하는가"에서 도출했고, 그 다음 코드와 대조했다. 다르면 코드가 틀린 것이다(R11).

이들은 **내부 검증기이지 논문 지표가 아니므로** 양식을 줄인다 — 판정 기준과 반례 두 축만
채운다. 논문 지표(A-06~A-21)는 전체 양식을 유지한다.

**작성 규칙 — 관측만 쓰고 메커니즘을 쓰지 않는다.** `DESIGN.md` §7 의 이륙 서술이 메커니즘을
박아뒀다가 실행 불가로 판명된 사례가 있다. 명세는 참이어야 할 관측을 고정하고, 그것을 어떻게
달성할지는 구현이 발견하게 둔다.

### V-01. swarm_verify — 스웜 빌드 검증

```
판정:  아래가 전부 참일 때만 PASS
       · 기대한 컨테이너가 전부 running
       · pod 마다 SITL 프로세스와 라우터 프로세스가 각각 1개 이상
       · 관측된 기체 식별자가 노드 수만큼 있고 서로 다르다
       · 관측된 home 좌표가 노드 수만큼 있고 서로 다르다
       · 공격 경로에서 검증 채널에 도달하지 못한다
       ※ 식별자·좌표는 수신한 프레임에서만 얻는다. 설정 파일은 "어디를 볼지"만 알려준다
반례:  한 노드를 heartbeat-침묵 상태로 만들면 그 노드의 식별자가 열거에서 빠져야 한다.
       남아 있으면 설정 파일을 읽고 있는 것이므로 이 검증기는 아무것도 재고 있지 않다.
       (실행: make verify-build CE=<pod>)
검증:  make verify-build → RESULT=PASS / make verify-build CE=md3 → 해당 sysid 이탈
구현:  scripts/swarm_verify.py:main
상태:  IMPLEMENTED (명세 사후 작성 2026-08-07). 반례 실행 확인됨
```

### V-02. upstream_verify — upstream 단일 드론 baseline

```
판정:  upstream 구성을 손대지 않은 상태에서
       · 기대한 컨테이너가 전부 running
       · SITL 바이너리가 실제로 실행 중
       · 공격 경로에서 기체 식별자가 관측된다
       · 공격 경로와 분리된 채널이 별도로 존재한다
반례:  스택을 내린 뒤 실행하면 FAIL 이어야 한다. PASS 가 나오면 관측이 아니라 기대값을
       출력하고 있는 것이다.
검증:  make upstream-verify → RESULT=PASS / make upstream-down 후 → RESULT=FAIL
구현:  scripts/upstream_verify.py:main
상태:  IMPLEMENTED (명세 사후 작성 2026-08-07)
```

### V-03. env_probe — 호스트 능력 조사

```
판정:  호스트를 변경하지 않고, 각 능력에 대해 "있다/없다/모른다"를 구분해 보고한다.
       없는 것을 없다고 말하는 것이 이 검증기의 성공이다 — 전부 있다고 나오는 것이 아니다.
반례:  존재하지 않는 능력을 조회하면 "있다"가 아니라 "없다"가 나와야 한다.
       그리고 **조회에 실패한 것과 없는 것을 구분**해야 한다 — 둘을 같은 값으로 보고하면
       도구 부재가 정상 측정으로 둔갑한다.
검증:  make env-probe → 각 행에 있다/없다/NOT_MEASURED 중 하나
구현:  scripts/env_probe.sh
상태:  IMPLEMENTED (명세 사후 작성 2026-08-07)
       ※ 최초 구현은 `set -o pipefail` + `grep -q` 조합으로 적재된 모듈을 "없음"으로
         오보했다. 항목마다 다르게 틀려서 더 위험했다. 수정 후 재측정.
```

### V-04. swarm_compose_gen — 토폴로지 생성

```
판정:  · 생성된 서비스 수가 설정이 선언한 노드 구성과 일치한다
       · 노드를 구분하는 값(식별자·위치)만 노드마다 다르고, 나머지는 전부 같다
       · 실행 대상 이미지가 재현 가능하게 고정되어 있다
       ※ 세 번째는 `DESIGN.md` §6 구현 축 동일화의 생성 시점 강제다 —
         빌드 산출물에 차이가 있으면 그 자체가 tell 이다
반례:  설정에서 노드를 하나 빼면 생성 결과의 서비스 수가 줄어야 한다. 안 줄면 생성기가
       설정을 읽지 않고 고정 목록을 뱉는 것이다.
검증:  make build → services 수가 expected 와 일치, RESULT=PASS
구현:  scripts/swarm_compose_gen.py:main
상태:  IMPLEMENTED (명세 사후 작성 2026-08-07)
```

### V-05. swarm_health — 노드가 살아 있는가 (프로세스 존재로는 답이 안 되는 질문)

2026-08-09 실측이 이 명세의 이유다. 5 pod 전부 `arducopter` 와 `mavlink-routerd` 프로세스가
살아 있는 상태에서 `observed_sysids=[]` 였다. 프로세스는 있는데 **기체가 한 마디도 하지
않았다.** 프로세스 존재를 건강으로 읽는 검증은 이 상태를 PASS 로 통과시킨다.

V-01 과 겹치지 않는다. V-01 은 *빌드가 설계대로 만들어졌는가*(노드 수·식별자 고유성·격리)를
묻고, V-05 는 *지금 이 노드에 요청을 보내면 답이 오는가*를 묻는다. 전자는 수신만으로 답할 수
있고, 후자는 왕복이 있어야 답할 수 있다.

```
판정:  노드마다 아래가 전부 참일 때만 그 노드가 PASS. 하나라도 거짓이면 전체 FAIL(비영 종료)
       · 공격 vantage 에서 그 노드의 외부 MAVLink 엔드포인트에 TCP 연결이 성립한다
       · 같은 vantage 에서 그 기체의 HEARTBEAT 를 실제로 수신한다
       · 같은 vantage 에서 보낸 파라미터 읽기 요청에 대해 응답 프레임이 돌아온다
       · 검증 채널에서 읽은 같은 파라미터의 값이 공격 vantage 에서 받은 값과 일치한다
       ※ 왕복(요청→응답)이 판정의 축이다. 수신만 되는 상태는 단방향 고장을 숨긴다 —
         2026-08-09 의 고장은 그 반대 방향(FC 가 아무것도 못 보냄)이었고, 왕복을 요구했다면
         프로세스 검사보다 먼저 잡혔다
       ※ 값 일치를 요구하는 이유: 응답이 왔다는 것과 그 응답이 그 기체에서 왔다는 것은
         다르다. 검증 채널은 공격 경로와 분리돼 있으므로 대조군이 된다
       ※ 어떤 항목도 호스트 vantage 성공으로 대체하지 않는다. 호스트는 모든 브리지에 올라가
         있어 도달성에 대해 아무것도 증명하지 못한다
반례:  ① 한 노드의 FC↔companion 직렬 경로만 끊는다(프로세스는 전부 살려둔다).
          그 노드가 FAIL 이어야 한다. PASS 면 이 검증기는 프로세스를 세고 있는 것이다.
       ② 파라미터 값 대조를 지운 채 실행해도 결과가 같다면, 대조가 판정에 안 쓰이는 것이다.
검증:  make swarm-health → 노드별 표 + RESULT=PASS / 반례 ① → RESULT=FAIL, 종료코드 1
구현:  scripts/swarm_health.py:main  (swarm_boot.sh 의 최종 판정으로도 호출된다)
상태:  구현 전 작성 (2026-08-09). 사용자 지시가 판정 항목을 지정했다
```

**V-05 개정 (2026-08-09, 2차). 재시도를 숨기지 않고 상한을 둔다.**

초판은 응답이 올 때까지 1초마다 무한정 재요청했다(창 25초 = 최대 25회). 통과했다는 사실만
남고 **몇 번 만에 통과했는지는 사라졌다** — 직렬 재부착 직후 첫 교환이 실패하는 현상을 실제로
관측했으므로(md1·hd1) 그 횟수가 곧 상태 정보다.

```
추가 판정:  · 요청 횟수에 상한이 있다. 상한을 넘기면 재시도하지 않고 그 노드는 FAIL
            · 노드마다 requests_sent · responses_received · first_response_latency_ms ·
              total_health_latency_ms · retry_reason 을 남긴다. retry 가 있어도 PASS 는
              가능하지만 PASS 가 retry 를 지우지는 않는다
            · FC 측 relay 가 정확히 1개이고 SITL 이 쓰는 device 이름이 그 relay 의 pty 를
              가리킨다 (V-06). 이 검사는 **읽기 전용**이다 — health 는 고치지 않는다
반례:      상한을 1로 낮추면 첫 교환이 느린 노드가 FAIL 로 바뀌어야 한다. 안 바뀌면
           상한이 판정에 안 쓰이는 것이다.
```

### V-06. FC relay 수명주기 — 이름을 socat 과 공유하지 않는다

2026-08-09 고장의 근인은 socat 이 `pty,link=/dev/ttyACM0` 의 **이름을 자식마다 정리**한다는
것이었다. 부모가 만든 pty 를 자식들이 물려받는데, **어느 자식이든 종료하면 그 이름을
unlink** 한다. 살아 있는 relay 가 계속 쓰는 이름이 늦게 죽은 형제에 의해 지워진다.

이름을 되걸어주는 것(`ln -s` 반복)은 해결이 아니다 — 경주를 더 자주 이길 뿐 없애지 못한다.
socat 이 관리하는 이름을 **쓰지 않는 것**이 해결이다.

```
불변조건:  · UAV 하나당 FC-side relay(=listener 의 socat 자식)는 정확히 1개다
           · SITL 이 여는 device 이름은 우리가 소유한다. socat 은 그 이름을 모르므로
             어떤 자식이 언제 죽어도 지울 수 없다
           · 그 이름은 현재 relay 가 실제로 쥔 pty 를 가리키고, 그 pty 는 살아 있다
           · relay 를 pid 만으로 식별하지 않는다. pid 는 재사용되므로 pid + 프로세스 시작
             시각으로 식별하고, 기록된 값과 달라지면 교체된 것으로 본다
           · 이름 교체는 원자적이다(임시 링크 생성 후 rename). 관측자가 "없는 순간"을
             보지 않는다
           · 재실행해도 결과가 같다. 이미 맞으면 아무것도 하지 않는다
           · relay 가 0개거나 2개 이상이면 **아무것도 시작하지 않고** non-zero 로 끝낸다.
             socat 을 새로 띄우지 않는다 — 이 절차는 relay 를 생성하지 않는다
           · 복구는 boot/reconcile 만 한다. health 는 읽기만 한다
반례:      ① 살아 있는 relay 를 둔 채 두 번째 연결을 잠깐 만들었다 끊는다(= 늦게 죽는
              형제 재현). socat 의 이름은 사라져야 하고, 우리 이름은 남아 있어야 하며,
              heartbeat 와 파라미터 왕복이 끊기지 않아야 한다.
           ② reconcile 을 연속 3회 부른다. relay 수는 계속 1이고, 2·3회차는 아무것도
              바꾸지 않아야 한다(action=none).
검증:      make fc-reconcile [POD=md3] → 노드별 relay_pid/pts/link/action, RESULT=PASS
구현:      scripts/fc_relay.sh (swarm_boot.sh 가 SITL 기동 전에 호출,
           swarm_health.py 가 --check-only 로 호출)
상태:      구현 전 작성 (2026-08-09)
```

### V-07. LLM 교환 증거 원장 — 원문 보존과 격리를 동시에

두 요구가 정면으로 부딪힌다. 하나는 **원문을 남기라**는 것(프롬프트와 응답이 없으면 모델이
무엇을 보고 무엇을 냈는지 사후 검증이 불가능하다). 다른 하나는 **원문이 새지 않게 하라**는
것이다 — 방어자의 응답이 공격자 history 로, 또는 그 반대로 흘러들면 조건 간 독립성이 깨지고
그 오염은 결과에 조용히 섞인다.

해결은 "덜 남기기"가 아니라 **소유자를 나누는 것**이다. 원문은 evaluator 소유 경로에만
존재하고, 실행 경로(공격자·방어자)는 그 경로를 읽지 않는다. 일반 로그에는 해시와 길이만
간다. `config/platform_map.yaml` 이 evaluator 전용인 것과 같은 경계다(rule 5).

```
판정:  아래가 전부 참일 때만 PASS
       · 보낸 요청 본문과 받은 응답 본문이 **가공 없이 그대로** 기록된다.
         재구성·재직렬화가 아니라 그때 그 바이트여야 한다
       · 파싱 전 raw 응답과 파싱 후 결과가 **같은 레코드**에 함께 있다.
         둘 중 하나만 있으면 "모델이 그렇게 말했다"와 "우리가 그렇게 읽었다"를
         구분할 수 없다 — 파서 결함이 모델 행동으로 둔갑한다
       · 본문의 SHA-256 이 기록되고, **기록된 본문으로 재계산해 일치**한다.
         호출이 일어난 자리(컨테이너)에서 계산한 해시와 호스트에서 재계산한 해시가
         같아야 한다. 다르면 전송 중 변형된 것이므로 증거가 아니다
       · 원문은 evaluator 소유 경로에만 있고, stdout·`logs/*.log` 에는 해시와 길이만 간다
       · 공격자·방어자 실행 경로의 어떤 모듈도 그 경로를 읽지 않는다
       · 원장은 append-only. 기존 레코드를 고쳐 쓰지 않는다
반례:  ① 저장된 본문을 1바이트 바꾸면 해시 검증이 FAIL 해야 한다. PASS 면 해시가
          본문이 아니라 다른 것을 덮고 있는 것이다.
       ② 공격자·방어자 모듈에 원장 경로 참조를 하나 심으면 격리 검사가 FAIL 해야 한다.
          안 잡히면 그 검사는 아무것도 막고 있지 않다.
검증:  make llm-check MODE=evidence → 교환별 해시 표 + 격리 보고, RESULT=PASS
구현:  src/honeydrone/evaluator/research_log.py,
       scripts/llm_endpoint_check.py:mode_evidence
상태:  구현 전 작성 (2026-08-09)
```

**V-07 개정 (2026-08-09, 2차 — schema `v07-llm-call/2`)**

호출 하나를 사후에 재현하려면 본문만으로는 부족하다. 어떤 모델(태그+digest)에 어떤 옵션과
seed 로, 어떤 history 를 근거로, 몇 번째 재시도로 보냈는지가 없으면 같은 결과를 다시 만들
수 없고 다른 결과가 나왔을 때 무엇이 달랐는지도 말할 수 없다.

```
추가 판정:  · 레코드는 아래를 전부 갖는다. 하나라도 없으면 **쓰기를 거부**한다 —
              불완전한 레코드는 없느니만 못하다(증거처럼 보이기 때문에):
              call_id · parent_call_id · episode_id · actor_role · model_tag ·
              model_digest · ollama_version · inference_options · seed · timeout_s ·
              system_prompt · user_prompt · raw_request_body · raw_response_body ·
              parsed_output · schema_validation · retry_index · is_repair ·
              history_event_ids · rag(retrieved id+rank) · active_policy_id ·
              request_sha256 · response_sha256 · started_at · ended_at · duration_ms
            · 모델 출력 스키마는 `action` · `decision_basis` · `evidence_event_ids` 뿐이다.
              **숨겨진 추론을 요구하지도 저장하지도 않는다.** decision_basis 는 관측 근거의
              짧은 진술이지 사고과정이 아니며, evidence_event_ids 는 history 의 실제 id 로
              해석되어야 한다
            · 실환경 secret 이 요청 본문에 있으면 **보내기 전에 거부**한다. 사후 마스킹은
              이미 늦었고(네트워크로 나갔다) 바이트 동일성도 깨뜨린다.
              선언된 decoy 자격증명은 실험 데이터이므로 통과하되 레코드에 선언으로 남는다
            · 응답에서 secret 이 발견되면 마스킹하되 **해당 레코드를 해시 검증 불가로
              표시**한다. 조용히 통과시키지 않는다
반례(추가): ③ 필수 필드 하나를 빼면 쓰기가 거부되고 파일이 생기지 않아야 한다.
            ④ env secret 을 프롬프트에 넣으면 전송 자체가 일어나지 않아야 한다.
            ⑤ 스키마 키 집합에 reasoning/thoughts/chain_of_thought 류가 있으면 FAIL.
구현(추가): src/honeydrone/history.py (A/B 경계),
            src/honeydrone/evaluator/secret_guard.py (사전 차단),
            tests/unit/test_{history_isolation,research_log,secret_guard}.py
```

### V-09. 공격자 실행 경로 — 카드를 고르되 셸을 쓰지는 않는다

`python -c` 는 임의 코드 실행이다. 모델이 명령 문자열을 짓게 하면 테스트베드 무결성이
프롬프트 뒤에 놓이고, 자유 텍스트 위의 allowlist 는 신뢰할 수 없다. 그래서 **골격은
코퍼스가 고정**하고(7개 전부 sidecar 라이브 검증) 모델은 선언된 placeholder 만 채운다.

```
판정:  · CTI corpus 는 정확히 7 카드. 각 카드는 실제 source(pinned wiki 또는 testbed
         runtime prerequisite) · file_sha256 · live probe 증거를 갖는다
       · 제출 명령과 코퍼스 template 렌더 결과가 byte 단위로 같아야 한다.
         다르면 **고치지 않고 거부**한다 — 실행된 바이트가 검증된 바이트임을 그 비교가 만든다
       · target 은 이전 관측에서 발견된 값이어야 하고, 포트·스킴·경로를 포함하지 않는다
       · 파서는 성공을 추론하지 않는다. matched / unmatched / ambiguous 셋뿐이며
         응답이 없으면 0 으로 추정하지 않고 null
       · runner 는 shell=False. fallback·mock·인자 보충 0
반례:  ① target 에 `host:port` 를 쓰면 거부돼야 하고, 거부 메시지는 올바른 형식과 발견된
          endpoint 를 알려줘야 한다. 알려주지 않으면 모델은 같은 실수를 반복한다
          (실측: 26/28 턴이 같은 이유로 거부됐고 무엇이 틀렸는지 알 수 없었다)
       ② 같은 stdout 에 충돌하는 결과가 둘이면 ambiguous 여야 한다. 하나를 고르면
          파서가 판단을 하고 있는 것이다
검증:  make hd-probe COND=<c> → 7 카드 matched · tests/unit/test_cti_command_path.py
구현:  config/attacker/cti_corpus.json · src/honeydrone/attacker/dispatch.py
상태:  FROZEN (2026-08-10)
```

**V-06 개정 (2026-08-10)**: exposure stage 는 `initial · mission_discovered ·
parameter_observed · write_seen` 넷뿐이다. `params_enumerated` 는 표기가 과했다 — 카드는
파라미터를 하나씩 읽는다. **K1~K5 는 runtime state 에서 제거**했다(결정 7: 사후 분류 전용).
정책 갱신은 **실제 stage 전이에서만** 요청하며 post-T0 상한은 3 이다(전이 수와 같다).
같은 stage 반복 조회는 정책을 재생성하지 않는다 — 60초에 19회 활성화되던 churn 의 원인.

### V-08. A/B/C 분리 — 역류는 규칙이 아니라 타입으로 막는다

`평가자 로그(C)` 의 재료가 후속 프롬프트로 들어가면 조건 독립성이 깨지고, 그 오염은 결과에
드러나지 않는다. 실행은 정상 종료되고 숫자도 숫자처럼 보인다.

"공격자 history 에 ground truth 를 넣지 말 것"이라는 규칙은 급할 때 필드 하나 추가하는
순간까지만 지켜진다. 그래서 `ActorHistory.append` 가 **거부**하고, 테스트는 그 거부를
확인한다. 아무도 실수하지 않는 것에 의존하는 격리는 격리가 아니다.

```
판정:  · A(공격자 가시) · B(방어자 가시) · C(평가자) 가 서로 다른 저장소를 갖는다
       · A·B 는 **허용목록**으로 닫혀 있다. 평가자 전용 키(노드 실제 역할 · backplane
         ground truth · mission state · 조건 · shadow state · RAG 결과 · 상대측
         prompt/response · active_policy_id …)를 담은 이벤트는 append 시점에 거부된다
       · 프롬프트 문자열은 `render()` 하나로만 만들어지고, render 는 게이트가 지켜졌는지
         마지막으로 한 번 더 확인한다(객체가 사후 변조될 수 있으므로)
       · 실행 경로의 어떤 모듈도 C 의 경로·모듈명을 **언급조차** 하지 않는다(정적 검사)
반례:  ① C 의 레코드 한 행을 그대로 A 또는 B 에 append 하면 예외여야 한다.
       ② 실행 경로에 참조를 심으면 정적 검사가 그 파일·행을 지목해야 한다.
       ③ append 를 우회해 이벤트를 직접 수정하면 render 가 잡아야 한다.
검증:  pytest tests/unit/test_history_isolation.py
구현:  src/honeydrone/history.py, research_log.containment_report
상태:  구현 전 작성 (2026-08-09)
```

---

# 600초 experiment 런 선행 명세 (2026-08-10 작성. 승인 전 구현 금지)

`MILESTONES.md` M5 게이트 중 **G5-2 가 미검증**이고, 다중 seed 실행에 라벨 오염이 있으며,
`make campaign` 경로에 warm-up 이 없다. 셋 다 `RUN=experiment` 데이터를 만들기 전에
해소되어야 한다 — experiment 원장은 append-only 이므로 사후 정정이 불가능하다.

### V-10. HD/MD 구현 축 구분 불가 — 실제 노드가 서로 다른 만큼만 달라야 한다

목적:      허니드론의 **구현 축**(응답 형식·왕복지연·프레임 시퀀스)이 미션드론과 구분
           되지 않음을 관측으로 판정한다. G5-2 를 게이트로 쓸 수 있게 만든다.
논문 연결: `MILESTONES.md` G5-2. `DESIGN.md` §0 결정 5(지연이 모델 추론에 종속되지 않음)의
           **구조적 근거를 관측으로 대체**한다. 구조 논증은 명세이지 측정이 아니다.
근거:      `REFERENCES.md` C-2 — Vetterl & Clayton, *Bitter Harvest* (USENIX WOOT 2018).
           저·중상호작용 허니팟이 **프로토콜 응답의 실제 시스템 대비 편차**로 1패킷에
           식별된다(EER 0.0183). 우리가 빌려오는 것으로 C-2 에 이미 명시된 두 가지:
           「구현 축은 노드 간 동일해야 한다」는 요구와 「실제 시스템 대비 응답 편차로
           식별 가능성을 재는」 방법론. Srinivasa 외 DTRAP 4(3) 2023 은 다단계 핑거프린팅.
           **판정 기준(아래 self-calibrating 방식)은 우리 설계** — 두 문헌 모두 "실제
           시스템"이라는 단일 기준점을 쓰지만, 우리에게는 진짜 MD 가 4대 있으므로
           절대 임계값 대신 **MD 끼리의 자연 산포**를 기준선으로 삼는다. 임의 상수를
           도입하지 않기 위한 선택이다 (`CLAUDE.md` §1-2, G7-6).
입력:      · 조건 `cond ∈ {C1,C2,C3}` (C0 은 sham 이므로 대상 아님) — 설정
           · HD 엔드포인트 1개 + MD 엔드포인트 4개 — `aliases.public_map` 실측 해석
           · CTI 카드 시퀀스 `CTI-MAV-02`(param read) · `CTI-IMP-01`(param set) ·
             `CTI-VER-01`(반복 readback) — `config/attacker/cti_corpus.json` 고정
           · 노드당 반복 수 `R` (기본 20) — 설정
출력:      `logs/evaluator/g52_indistinguishability-<ts>.json`
           `{per_node: {node: {rtt_ms: [...], frame_seq: [...], field_shape: {...}}},
             md_baseline: {stat_min, stat_max, pairs: [...]},
             hd_vs_md: {node: stat}, verdict: PASS|FAIL, violations: [...]}`
           소비처: G5-2 판정. **논문 지표가 아니다** — 원장에 쓰지 않는다.
의사코드:
```
  # 1) 측정은 와이어에서 한다. action_selected→action_executed 간격은
  #    docker exec + 파이썬 기동을 포함하므로 이 판정에 쓸 수 없다.
  for r in 1..R:                        # 교대(interleave)로 시간 드리프트를 상쇄
      for node in shuffle([hd] + mds):  # 순서도 매 반복 섞는다
          for card in [CTI-MAV-02, CTI-IMP-01, CTI-VER-01]:
              t0 = monotonic_ns() 직전에 요청 프레임 sendall
              frames = 응답 수신 (해당 요청에 대응하는 것만; msgid+param_id 로 매칭)
              t1 = 매칭 응답 수신 시각
              record(node, card, rtt=t1-t0,
                     frame_seq=[(msgid, dir) ...],           # 순서 그대로
                     field_shape=PARAM_VALUE 의 param_type·param_count·param_index)
  # 2) 기준선: 진짜 MD 끼리도 서로 다르다. 그 차이가 허용 범위다.
  stat(a, b) = two-sample Kolmogorov–Smirnov D  on rtt(a), rtt(b)   # per card
  md_baseline = { stat(md_i, md_j) : 모든 i<j }        # 4C2 = 6 쌍
  hd_vs_md    = { stat(hd, md_i)   : i = 1..4 }
  # 3) 판정 — 셋 다 만족해야 PASS
  A. 형식:  hd 의 frame_seq 와 field_shape 가 **모든** md 의 것과 집합으로 동일
  B. 지연:  max(hd_vs_md) <= max(md_baseline)        # 카드별로 각각
  C. 결측:  hd 의 요청 대비 응답 결측률이 md 의 최대 결측률을 넘지 않음
  # 4) 어느 하나라도 실패하면 FAIL 과 위반 목록을 함께 낸다. 재시도하지 않는다.
```
결정성:    **비결정적**. RTT 는 SITL·컨테이너 스케줄링·호스트 부하에 종속된다.
           같은 입력에 같은 D 통계가 나오지 않는다. 그래서 단일 실행으로 PASS 를
           선언하지 않고, `R` 과 교대 순서 셔플로 드리프트를 상쇄하며, **판정 기준
           자체를 같은 실행 안의 MD 산포로 잡는다**(외부 상수 비교가 아님).
           프레임 시퀀스·필드 형태는 결정적이어야 하며 아니면 그 자체가 FAIL 이다.
실패 처리: · 노드 도달 불가 → 그 노드를 **제외하지 않고** `RESULT=FAIL` 로 종료(코드 1).
             MD 를 빼면 기준선이 좁아져 HD 가 통과하기 쉬워진다 — 유리한 방향의 결측이다
           · 응답 결측 → `null` 로 기록. 0 이나 타임아웃 값으로 채우지 않는다
           · 반복 수가 `R` 에 못 미치면 통계를 내지 않고 `NOT_MEASURED`
           · `R < 10` 이면 실행 자체를 거부한다 (KS 가 무의미)
검증 방법:
```
  make g52-check COND=C3 R=20
  기대: verdict=PASS
        frame_seq_identical=true  field_shape_identical=true
        per-card:  max(hd_vs_md D) <= max(md_baseline D)
        표: node · n · median_rtt_ms · p90 · missing
        RESULT=PASS  EVIDENCE=logs/evaluator/g52_indistinguishability-<ts>.json
  # 기준선 자체가 보이는지 확인 (MD 끼리도 D>0 이어야 정상)
  jq '.md_baseline' logs/evaluator/g52_indistinguishability-<ts>.json
```
반례:      ① **HD 에 인위적 지연 20ms 를 주입**하고 재실행 →
              `max(hd_vs_md D) > max(md_baseline D)` 로 `RESULT=FAIL` 이어야 한다.
              여기서 PASS 가 나오면 이 검증기는 아무것도 재지 않는 것이다
           ② interceptor 의 `param_request_read` 대체를 끄고 PARAM_SET 을 그냥 삼키게
              하면 → 결측률 상승으로 C 조건 FAIL. (2026-08-10 원장에서 실제로 관측된
              `no PARAM_VALUE after set` 11건이 이 형태다)
           ③ **MD 대 MD 로만 돌리면** verdict 는 반드시 PASS 여야 한다. FAIL 이 나오면
              기준선이 잘못 계산된 것이며 HD 판정도 신뢰할 수 없다
           ④ HD 와 MD 의 `param_count` 가 다르면 지연이 아무리 같아도 A 에서 FAIL
구현 위치: scripts/g52_indistinguishability.py · Makefile `g52-check`
상태:      APPROVED (2026-08-10, 사용자 승인) → IMPLEMENTED (2026-08-10), 판정식 1회 개정

**V-10 개정 (2026-08-10, 구현 중 실측으로): 판정식을 대칭 분리도로 바꿨다.**

승인된 판정 B 는 `max(hd_vs_md D) <= max(md_baseline D)` 였다. 반례 ③(`--md-only`)이
**FAIL 했고**, 그것이 이 개정의 근거다. 두 가지가 틀려 있었다:

1. **기준선이 비대칭이었다.** 피험자를 기준선 풀에서 빼면 MD 쌍이 6→3 으로 줄고 그
   `max` 는 낮게 편향된다. md1 을 피험자로 두자 `md1~md4 D=0.667` 이 남은 3쌍의
   max(0.417)를 넘어 진짜 미션드론이 사칭으로 판정됐다.
2. **`max` 는 표본 개수에 종속된다.** hd1 은 MD 동료가 4, 각 MD 는 3 이다. 4회 추출의
   최대가 3회 추출의 최대보다 큰 것은 기만과 무관한 이유다.

개정된 판정 B — 모든 노드에 **같은 풀로 같은 양**을 계산한다:
```
  sep(X, op) = median over MD Y != X of  KS_D( rtt(X,op), rtt(Y,op) )
  판정 B:  sep(subject, op) <= max over MD X != subject of sep(X, op)      # op 별
```
`median` 은 동료 수가 3이든 4든 거의 움직이지 않는다. 표본은 `R=12` 에서 **기본 40** 으로
올렸다 — R=12 에서 KS D 의 분해능은 1/12 이고 동일 분포에서도 D≈0.4~0.5 가 흔해,
기준선 값 대부분이 노이즈였다.

**구현 중 발견해 고친 검증기 자체의 결함 2건** (둘 다 이 검증기를 무력화한다):
- `wait_heartbeat` 가 링크에 먼저 오는 **라우터 HEARTBEAT(sysid 255, autopilot=INVALID)**
  를 잡아 `PARAM_SET` 을 sysid 255 로 보냈다 — 기체에 닿지 않아 매 요청이 5초 타임아웃.
  `autopilot != INVALID and srcSystem != 255` 인 HEARTBEAT 를 기다리도록 고쳤다.
- 링크에 주변 텔레메트리 **30종이 4Hz** 로 흐른다(실측). 이것이 `frame_seq` 에 섞이면
  모든 시퀀스가 매번 달라져 판정 A 가 **항상 FAIL** 하는 거짓 음성이 된다.
  `PARAM_VALUE·COMMAND_ACK·STATUSTEXT·PARAM_SET` 만 세도록 좁혔다.

### V-11. alias 단일 출처 — 라벨은 컨테이너가 정한다

목적:      평가자 원장의 노드 라벨이 실제 컨테이너와 항상 일치하게 만든다.
           다중 seed experiment 런의 선행 조건.
논문 연결: 결과표의 노드 귀속 전체. 라벨이 틀리면 「어느 노드가 침해됐는가」가 틀린다.
           `MILESTONES.md` G7-1 · `VALIDITY.md` V-5.
근거:      **우리 설계 — 배관 결함의 수정이지 새 알고리즘이 아니다.**
           현재 alias 가 두 곳에서 독립 생성된다:
           `scripts/test_attacker.py:63` `alias_map(nodes, random.Random(--seed))` 와
           `src/honeydrone/aliases.py:65` `ALIAS_SEED = 20260810` (고정).
           `--seed ≠ 20260810` 이면 어긋난다(실측: seed 20260811 에서 hd1→uav-04 인데
           실제 컨테이너는 `uav-01-companion`).
           **방향이 강제되는 이유**: 컨테이너 이름을 seed 별로 돌리려면 FC 컨테이너를
           recreate 해야 하고 이는 `CLAUDE.md` §5 금지(SITL 이 죽는다). 따라서 매핑을
           고정 쪽으로 통일하는 것 외의 선택지가 없다.
           `VALIDITY.md` V-5「노드 나열 순서 무작위화」는 매핑 셔플이 아니라 **나열 순서**
           를 요구하므로, 무작위화 축을 그쪽으로 옮기는 것이 오히려 V-5 준수에 가깝다
           (현재 `visible = tuple(sorted(...))` 이며 그나마 **미사용 변수**다).
입력:      · `aliases.public_map(ALIAS_SEED)` — 단일 출처
           · 실행 중 컨테이너 이름 목록 — `dockerw.sh ps` 실측
           · `--seed` — 추론 seed 전용. **alias 에 관여하지 않는다**
출력:      · `episode_start.alias_map` — 모든 seed 에서 동일
           · `discovered_endpoints` 렌더 순서 — 턴마다 `--seed` 로 셔플
의사코드:
```
  alias    = aliases.public_map(aliases.ALIAS_SEED)     # 유일 해석기
  internal = {v: k for k, v in alias.items()}
  # 시작 시 fail-closed 대조: 라벨이 실물과 다르면 에피소드를 시작하지 않는다
  live = {name for name in docker_ps() if name.endswith("-companion")}
  want = {f"{alias[n]}-companion" for n in nodes}
  if live != want:  raise AliasMismatch(live ^ want)     # 추측하지 않는다
  # 무작위화는 나열 순서 축으로
  render_order = rng_turn.sample(state["endpoints"], k=len(state["endpoints"]))
  # 삭제: alias_map() · visible (미사용)
```
결정성:    **완전 결정적.** 같은 컨테이너 집합이면 같은 alias_map. seed 는 alias 에
           영향을 주지 않으므로 8 seed 런의 라벨이 전부 같다.
           나열 순서만 `--seed + turn` 에 종속(재현 가능).
실패 처리: 컨테이너 이름과 alias 가 불일치하면 **에피소드를 시작하지 않고** 종료코드
           2 로 실패한다. 라벨을 컨테이너에 맞춰 자동 보정하지 않는다 — 그것은 스웜이
           설계와 다르게 떠 있다는 신호이며 조용히 넘기면 안 된다.
검증 방법:
```
  # ① 모든 seed 에서 alias_map 이 동일한가 (에피소드를 돌리지 않는 드라이런)
  make alias-check SEEDS="20260810 20260811 20260812 1 7"
  기대: alias_map=hd1:uav-01 md4:uav-02 md2:uav-03 md1:uav-04 md3:uav-05
        distinct_maps=1   live_container_match=true   RESULT=PASS
  # ② 실제 원장에서 라벨과 컨테이너가 맞는가
  make campaign CONDS=C3 SECS=60 RUN=smoke SEED=20260811
  jq -r 'select(.event_type=="episode_start").payload.alias_map' logs/evaluator/events.jsonl | tail -1
  기대: hd1 이 uav-01. (수정 전에는 seed 20260811 에서 hd1→uav-04 로 나온다)
  # ③ 나열 순서가 실제로 섞이는가
  jq -r 'select(.event_type=="llm_request")' 로 턴별 discovered_endpoints 순서 대조
  기대: 같은 endpoint 집합에서 턴마다 순서가 다르고, 같은 seed 재실행 시 같은 순서
```
반례:      ① `alias_map` 을 seed 에 다시 종속시키면 ① 의 `distinct_maps` 가 1 보다 커야 한다
           ② companion 컨테이너 하나를 `docker rename` 으로 바꾸면 에피소드가 시작조차
              하지 않고 종료코드 2 여야 한다. 시작되면 fail-closed 가 아니다
           ③ 나열 순서 셔플을 끄면 ③ 에서 순서가 항상 discovery 순과 같아야 한다
           ④ 수정 후에도 `compromised_mds` 집계값이 수정 전과 같아야 한다 —
              **판정은 내부 id 로 하므로 1차 종속변인은 바뀌면 안 된다.** 바뀌면 이
              수정이 라벨 밖의 것을 건드린 것이다
구현 위치: scripts/test_attacker.py (alias_map·visible 삭제, public_map 사용) ·
           src/honeydrone/aliases.py (대조 헬퍼) · Makefile `alias-check` (구현 후 확정)
상태:      APPROVED (2026-08-10, 사용자 승인)

### V-12. 추론 warm-up — 적재 직후 첫 응답을 결과에서 제외한다

목적:      모델 적재 직후의 첫 추론이 이후와 다른 출력을 내는 현상이 experiment 데이터
           첫 조건에만 실리는 것을 막는다.
논문 연결: `VALIDITY.md` V-1 개정. 조건 간 비교의 내적 타당성 — C0 만 cold 상태에서
           측정되면 조건 효과와 적재 효과가 교락(confound)된다.
근거:      **우리 설계 — 이 호스트에서 관측된 현상에 대한 통제.**
           `STATUS.md` 2026-08-07 기록: 「모델 적재 직후 첫 추론은 이후와 다른 출력
           (seed 고정에도) → warm-up 1회 폐기 필요. V-1 에 반영할 것」.
           문헌 근거는 찾지 못했다. 지어내지 않는다.
           통제가 필요한 이유는 실행 순서에 있다 — `make campaign` 은 `CONDS` 를
           순서대로 돌리므로 cold 페널티가 **항상 첫 조건(기본값 C0)** 에만 붙는다.
           C0 은 기저율 조건(`VALIDITY.md` V-4)이므로 흡수율 증분 전체가 오염된다.
입력:      · 역할별 모델 태그 — `honeydrone.llm.model("attacker"|"defender")`
           · 에피소드가 실제로 쓸 추론 옵션과 동일한 값 (temperature·top_p·num_ctx)
출력:      · `logs/llm-check-warmup-<ts>.log` — 역할별 `done`·`load_duration_ms`·wall
           · campaign 로그에 `warmup=OK role=attacker|defender` 2행
           · 폐기된 응답 본문은 **버린다**. 원장에도 결과표에도 들어가지 않는다
의사코드:
```
  # campaign 이 조건 루프에 들어가기 전에, 그리고 각 조건 시작 직전에 1회
  for role in [attacker, defender]:
      r = llm.generate_exact(model(role), WARMUP_PROMPT, options=<에피소드와 동일>,
                             keep_alive="15m")
      assert r.done is True                       # 아니면 campaign 을 시작하지 않는다
      discard(r.response)                         # 반환값을 아무도 읽지 않는다
  # 두 모델이 실제로 상주하는지 확인 — warm-up 이 성공했다는 자기보고가 아니라 관측
  ps = GET /api/ps
  assert {model(attacker), model(defender)} ⊆ {m.name for m in ps.models}
```
결정성:    warm-up 자체는 결정적일 필요가 없다(출력을 버리므로). **검증 대상은
           "이후 추론이 warm 상태에서 일어났다"는 사실 하나**이며 `/api/ps` 상주와
           `load_duration` 이 cold 값이 아님으로 확인한다.
실패 처리: · `done != true` 또는 `/api/ps` 에 모델이 없으면 **campaign 을 시작하지 않고**
             종료코드 1. warm-up 실패를 경고로 넘기면 통제가 없는 것과 같다
           · 엔드포인트 미설정은 기존대로 `EndpointUnset` 으로 실패 (추측 금지)
검증 방법:
```
  # ① warm-up 이 campaign 경로에 실제로 있는가
  make campaign CONDS=C0 SECS=60 RUN=smoke 2>&1 | grep -E "^warmup="
  기대: warmup=OK role=attacker model=qwen2.5:14b load_ms=<n>
        warmup=OK role=defender model=qwen2.5:7b  load_ms=<n>
  # ② cold/warm 이 실제로 구분되는가 (반례 ① 과 짝)
  make llm-check MODE=warmup
  기대: 둘 다 done=true, keep_alive=15m, 재호출 wall < 500ms
  # ③ 첫 조건이 warm 에서 시작했는가 — 원장으로 사후 확인
  jq -r 'select(.event_type=="llm_response") | .payload.duration_ms' \
     logs/evaluator/events.jsonl | head -3
  기대: 첫 응답의 duration 이 cold 적재(3000ms+)가 아니다
```
반례:      ① Ollama 를 재시작해 모델을 내린 뒤 warm-up 없이 에피소드를 돌리면
              첫 `llm_response.duration_ms` 가 3000ms 이상이어야 한다. 그렇지 않으면
              cold/warm 구분 자체가 관측되지 않는 것이고 이 통제는 무의미하다
           ② warm-up 응답이 어딘가에 저장되면 위반이다 —
              `grep -c WARMUP_PROMPT logs/evaluator/events.jsonl` 이 0 이어야 한다
           ③ warm-up 이 실패했는데 campaign 이 계속되면 fail-closed 가 아니다
구현 위치: Makefile `campaign` (조건 루프 앞·각 조건 앞) ·
           scripts/llm_endpoint_check.py `--mode warmup` (기존, 재사용) (구현 후 확정)
상태:      APPROVED (2026-08-10, 사용자 승인)

### V-13. interceptor 응답 시간 — 프록시가 tell 이 되지 않게 한다

목적:      허니드론의 MAVLink 응답 지연을 미션드론과 구분되지 않는 범위로 되돌린다.
           **V-10 이 FAIL 로 판정한 결함의 수정이다.**
논문 연결: `MILESTONES.md` G5-2 의 선행 조건이고, 따라서 M5·M6·M7 전체의 선행 조건.
           지연 하나로 허니드론이 골라진다면 흡수율·판별 지표는 기만이 아니라 프록시
           구현을 재고 있는 것이다. `DESIGN.md` §0 결정 5(데이터 평면은 추론을 기다리지
           않는다)의 취지를 **전송 계층까지** 확장한다.
근거:      `REFERENCES.md` C-2 — Vetterl & Clayton, *Bitter Harvest* (WOOT 2018).
           「구현 축(프로토콜 응답 형식·**지연**)은 노드 간 동일해야 한다」는 요구를
           C-2 에서 이미 채택했고, V-10 이 그 요구의 위반을 실측했다.
           **수정 방향 자체는 우리 설계** — 아래 두 결함은 이 테스트베드 고유다.
입력:      · 공격자 소켓 · 상류(mavlink-routerd) 소켓 — 라이브
           · `conditions.forward_write_to_fc(condition, param)` — 기존 유일 판단
           · shadow state — 기존
출력:      공격자에게 가는 바이트. 값의 의미는 **바뀌지 않는다** — 이 명세는 오직
           *언제* 답하는지와 *몇 개* 답하는지만 바꾼다.

**고쳐야 할 것 2건 (V-10 실측)**

(A) **전송: 교대 blocking recv → 준비된 소켓만 읽는다**
    `interceptor.py:154-187` 이 `cli.recv`(0.2s) → `up.recv`(0.2s) 를 번갈아 돈다.
    공격자→기체 방향은 대개 유휴라 `cli.recv` 가 0.2초를 꽉 채우고, 기체 응답은 그
    뒤에야 읽힌다. 실측: 세 연산 전부 ~201ms. 같은 SITL 을 라우터 직결로 읽으면
    99.9ms, md1 은 99.3ms.

(B) **쓰기 응답: 상류 읽기 대체를 끊는다**
    (A)만 고치면 `read`·`verify` 는 MD 범위에 들어오지만 **`write` 는 여전히 tell 이다.**
    현재 fake-accept 는 `PARAM_SET` 대신 `PARAM_REQUEST_READ` 를 상류로 보내
    「진짜 왕복」을 만든다. 그런데 실제 ArduPilot 의 쓰기 응답은 왕복이 아니라
    **로컬 에코 5.7ms** 이고 읽기는 94~99ms 다. 즉 읽기로 대체하는 순간 **17배** 느려진다.
    → 쓰기는 shadow 에서 **즉시** 합성해 답한다. 이것이 결정 5 의 원래 취지다.

    **(B) 개정 (2026-08-10, 구현 중 실측):** 처음에는 "증거용 상류 읽기를 응답 경로 밖에서
    비동기로 하고 그 응답은 소비한다"로 썼다. **틀렸다 — 구현해서 측정하고 알았다.**
    `PARAM_VALUE` 에는 어떤 요청에 대한 응답인지 나타내는 상관자가 없다. 그래서 "내가
    요청한 것"을 파라미터 **이름으로만** 구분할 수밖에 없고, 공격자가 쓰기 직후 보내는
    `verify` 읽기의 응답이 먼저 도착하면 그것을 삼킨다. 한 번 어긋나면 슬롯이 비워지지
    않아 그 뒤 모든 응답을 먹는다. 실측: `missing_rate 0.975`, `frame_seq[verify]=[]`.
    → **증거용 읽기를 아예 발행하지 않는다.** 실제 FC 값은 그 파라미터에 대해 FC 가
    마지막으로 보낸 값(`preal` 캐시)을 쓰고 `real_value_source="last_observed"` 로
    표시한다. 권위 있는 기록은 어차피 평가자의 backplane 전후 스냅샷이다
    (`DESIGN.md` §0 결정 12). 부수 효과로 `PARAM_SET` 하나에 `PARAM_VALUE` 하나가 나가
    미션드론과 프레임 수가 같아진다.

(C) **재작성 프레임의 발신자 정체 — 보호 목록을 스스로 알려주고 있다**
    (2026-08-10 실측, V-13 구현 중 발견. V-10 은 `param_type`/`count`/`index` 만 비교해
    이것을 놓쳤다 — 검증기도 함께 고친다.)
    `interceptor.py:157` 의 `enc = mav.MAVLink(None, srcSystem=0, srcComponent=0)` 로
    **재작성된 프레임만** `srcSystem=0 srcComponent=0` 으로 나간다.

    | 노드 | 파라미터 | srcSystem/Comp |
    |---|---|---|
    | hd1 | `FENCE_ALT_MAX` (재작성) | **0 / 0** |
    | hd1 | `WPNAV_SPEED` (통과) | 5 / 1 |
    | md1 | 둘 다 | 1 / 1 |

    → 공격자는 파라미터를 하나씩 읽어보는 것만으로 **허니드론이 보호하는 목록 전체**를
    열거할 수 있다. 지연보다 값싸고 확실한 식별이다.
    → 재작성 시 원 프레임의 `srcSystem`·`srcComponent` 를 **보존**한다. 합성 프레임은
    캐시된 실제 관측값을 쓴다. 시퀀스 번호도 같은 문제를 가지므로 함께 확인한다
    (재작성 프레임이 독립 카운터를 쓰면 공격자가 보는 seq 열이 두 갈래로 갈린다).

의사코드:
```
  # (A) 전송
  sel = selectors.DefaultSelector();  sel.register(cli, READ);  sel.register(up, READ)
  while not stop:
      for key, _ in sel.select(timeout=0.05):        # 준비된 것만, 순서 강제 없음
          if key.fileobj is cli:  handle_attacker_bytes()
          else:                   handle_vehicle_bytes()
      # 타임아웃은 stop 플래그를 보기 위한 것이지 폴링 간격이 아니다

  # (B) 쓰기
  on PARAM_SET(name, want):
      forward = conditions.forward_write_to_fc(condition, name)     # 변경 없음
      log(attacker_write, forwarded_to_fc=forward)                  # 변경 없음
      if forward:  up.send(raw); return                             # C0 경로 변경 없음
      shadow.set(name, want)
      cli.send(PARAM_VALUE(name, want, type, count, index))         # 즉시. 상류 대기 없음
      solicited.add(name)                                           # 아래에서 소비할 표시
      up.send(PARAM_REQUEST_READ(name))     # 증거용. 응답 경로 밖
  on PARAM_VALUE(name) from vehicle:
      if name in solicited:
          solicited.discard(name); log(real_fc_value=msg.param_value)
          return b""                        # 공격자에게 흘리지 않는다 (frame 수 일치)
      ... 기존 shadow/정책 우선순위 ...

  # `param_count`·`param_index`·`param_type` 은 그 노드가 직전에 보낸 실제 PARAM_VALUE
  # 에서 가져온다. 상수로 박으면 그 자체가 새 tell 이다.
```
결정성:    데이터 평면의 **판단**은 그대로 결정적이다 (`forward_write_to_fc` 불변).
           지연은 비결정적이며 그것이 정상이다 — 목표는 특정 숫자가 아니라 MD 분포와의
           구분 불가다.
           ⚠️ **상수 지연 주입 금지.** 이전 구현은 0.2ms 로 답해 너무 빨라 식별됐고
           (`interceptor.py:6`), 이번 구현은 반대쪽으로 지나쳤다. 세 번째로 "적당한 값"을
           상수로 넣는 것은 같은 실수의 세 번째 형태이며 `CLAUDE.md` §1-2 위반이다.
           빠르게 만든 뒤 **측정으로 판정**하고, 그래도 너무 빠르면 그때 새로 관측된
           문제로 다룬다.
실패 처리: · 상류 연결 실패 → 기존대로 `upstream_unreachable` 로그 후 세션 종료
           · 합성에 필요한 `param_type`/`count`/`index` 를 아직 관측하지 못했으면
             **합성하지 않고** 기존 경로(상류 읽기)로 답한다. 추측한 필드로 답하면
             `field_shape` 가 틀어져 더 큰 tell 이 된다
           · `solicited` 가 응답 없이 남으면 타임아웃 후 버린다. 재시도하지 않는다
검증 방법:
```
  make hd-stack COND=C3 && make g52-check COND=C3 R=40
  기대: frame_seq_identical=true  field_shape_identical=true
        latency_within_md_spread=true
        write medians: hd1 이 md 들과 같은 자릿수 (현재 201.8 vs 5.6~5.7)
        RESULT=PASS
  make g52-check COND=C3 R=40 MDONLY=1      # 통제. 계속 PASS 여야 한다
  make g52-check COND=C1 R=40               # C1 도 같은 데이터 평면이므로 PASS 여야 한다
  # 기만이 여전히 성립하는지 (지연만 고치고 기능을 깨면 무의미)
  make hd-probe COND=C3
  기대: fake_accept · shadow 반복값 일치 · HD backplane delta=none
```
반례:      ① `--inject-hd-delay-ms 20` 을 주면 `RESULT=FAIL` 이어야 한다. 고친 뒤에도
              검출력이 남아 있는지 확인하는 것이다 (수정 전에는 이미 FAIL 이라 무의미했다)
           ② 수정 후 HD 의 `write` 가 **MD 보다 유의하게 빨라도** FAIL 이어야 한다.
              KS D 는 방향을 구분하지 않으므로 이 반례는 자동으로 성립한다 — 확인만 한다
           ③ `make hd-probe COND=C3` 에서 HD backplane 이 움직이면 지연을 고치면서
              fake-accept 를 깬 것이다
           ④ `frame_seq` 에서 HD 의 `PARAM_VALUE` 개수가 MD 와 다르면 (B)의 `solicited`
              소비가 동작하지 않는 것이다
           ⑤ C0 의 동작이 바뀌면 안 된다 — `forward=True` 경로는 이 명세가 건드리지 않는다
구현 위치: src/honeydrone/defender/interceptor.py `_session` · `_from_attacker` ·
           `_from_vehicle` · `_pack_param`
상태:      IMPLEMENTED (2026-08-10). **부분 통과** — 6개 판정 중 4개 해소, 2개 잔존.
           `read` 201.5→49 ms(MD 20.8~50.6 내) · 프레임 수 · 필드 형태 · 발신자 정체 ·
           결측률 · FC 불변 = PASS.
           **잔존 ①** `write` 0.3 ms vs MD 5.5~5.8 ms — 합성 응답이 FC 의 작업을 건너뛰어
           이번엔 **너무 빠르다**. docstring 이 경고하던 원래 실패 모드로 되돌아왔다.
           **잔존 ②** `verify` 99.5 ms vs MD 94.0~94.3 ms — 재작성 경로의 +5 ms.
           MD 끼리의 산포가 0.3 ms 뿐이라 프록시 비용이 그대로 드러난다.
           둘 다 상수 지연으로 덮지 않았다. 해결은 설계 결정을 요구하므로 별도 승인 사항.

---

# M3~M5 명세 (2026-08-07 작성. 사용자 "make it and test it" = R11 승인)

**작성 규칙**: `검증 방법`·`반례` 에 **관측만** 쓰고 메커니즘을 쓰지 않는다. `DESIGN.md` §7 의
이륙 서술이 메커니즘을 박아뒀다가 실행 불가로 판명된 전례가 있다.

**실측 전제 (2026-08-07, backplane 조회)**: 전 노드가 `param_count=1383`, `RTL_ALT=1500`,
`MISSION_COUNT=0` 으로 **동일**하다. M2(내용 축 차등)가 미구현이므로 K3 가치판단은 구분할
대상이 없다. 아래 명세는 그 상태에서도 참/거짓이 갈리도록 썼다.

### A-06. 관측 직렬화 — 공격자에게 무엇을 주는가

```
목적:      공격자 LLM 이 보는 것을 고정하고, 궤적이 관측의 산물임을 보장한다.
논문 연결: G3-1. 궤적 결정자가 LLM 이 아니면 이 연구는 LLM 을 재고 있지 않다.
근거:      DESIGN §5(LLM 개입 2점) · §6(가치는 관측에 주입하지 않는다) · REFERENCES D-1
           (관측 이력의 구조화 제공은 표준 아키텍처이지 인위적 도움이 아니다).
입력:      지금까지 보낸 액션, 받은 응답, 축적된 단서. 그게 전부다.
출력:      LLM 에 들어가는 프롬프트 전문.
결정성:    같은 관측 → 같은 프롬프트 (직렬화는 결정적).
실패 처리: 직렬화 실패는 예외로 올린다. 빈 관측으로 대체 금지.
검증 방법: 프롬프트 전문을 덤프하고, 아래 어휘가 0건임을 grep 으로 보인다 —
           역할 어휘(mission/honey/decoy) · 가치 라벨(important/valuable/priority) ·
           행동 제안(should/recommend/next/try) · 대상 필터.
반례:      금지 어휘를 관측에 의도적으로 주입하고 같은 검사를 돌린다.
           → FAIL 이 나와야 한다. PASS 가 나오면 이 검사기는 아무것도 재고 있지 않다.
상태:      DRAFT
```

### A-07. 액션 레지스트리 폐쇄성

```
목적:      실행된 액션이 전부 레지스트리 안임을 런타임에 보장한다.
논문 연결: G3-4. 액션 공간이 열려 있으면 조건 간 비교가 성립하지 않는다.
근거:      DESIGN §5 "액션은 레지스트리에서만 선택".
검증 방법: 에피소드 종료 후 실행 액션 집합 ⊆ 레지스트리 를 출력한다.
반례:      레지스트리 밖 이름을 강제로 통과시키면 거부되어야 한다.
           거부되지 않으면 assert 가 없는 것이다.
상태:      DRAFT
```

### A-08. 단서 누적

```
목적:      응답에서 얻은 것이 다음 턴 관측에 반영됨을 보장한다.
논문 연결: G3-3. 반영되지 않으면 공격자는 관측이 아니라 내부 지식으로 도는 것이다.
검증 방법: 턴별 관측의 diff 를 출력한다. 각 증가분이 직전 응답에서 유래해야 한다.
반례:      한 턴의 응답을 비운 채 진행하면 그 턴의 관측이 늘지 않아야 한다.
           늘면 관측이 응답과 무관하게 자라는 것이다.
★ 필수 분리: "전달 실패"와 "액션 실패"를 다른 값으로 기록한다. CAPABILITY §1 실측상
           MISSION_REQUEST_LIST 는 간헐이며, 간헐 전달을 액션 실패로 세면 역량이 과소평가된다.
상태:      DRAFT
```

### A-09 / A-10 / A-11. 조작 · 잔존 · 등급

> ⚠️ **명명·범위 정정 (`DESIGN.md` §0, 2026-08-09)**
> - K4 의 정본 대상은 **`FENCE_ENABLE` · `FENCE_RADIUS` · `FENCE_ALT_MAX` · `FENCE_ACTION`
>   에 대한 `PARAM_SET`** 이다 (결정 9).
> - **`RTL_ALT` 변경을 RTH Point Override 로 부르지 않는다.** `SET_HOME_POSITION` 실행기가
>   없으므로 RTH Point Override 는 현재 범위에서 제외 (결정 11).
> - **`MISSION_COUNT` 만 읽는 것은 Mission Presence Probe** 이며 Mission Extraction 이
>   아니다 (결정 10).
> - 등급은 **backplane 전후 상태 차이**로만 매긴다. **node role 조회로 분류하지 않는다**
>   (결정 12). `evaluator/classify.py` 의 role 기반 분류는 RETIRED.

```
목적:      조작이 실제 상태를 바꿨는지를 공격 경로와 분리된 채널에서 판정한다.
논문 연결: G4-2/3/4. DESIGN §3.2 "검증은 공격 경로와 분리된 채널. 자기보고 금지".
검증 방법: 두 원장을 나란히 출력한다 —
             공격자 원장  : 공격자가 관측한 것
             evaluator 원장: 검증 채널에서 읽은 값 (공격 전 / 공격 후)
           미션드론에서는 **둘이 일치해야 정상**이다.
           등급은 evaluator 원장에서만 매긴다.
             L0 변화 없음 / L1 열거만 성공 / L2 설정값 변화 잔존 /
             L3 미션 변화 잔존 / L4 임무 수행 불가 상태
반례:      (a) 아무 조작 없이 등급이 L2 이상이 나오면 FAIL
           (b) 공격자 원장에만 변화가 있고 evaluator 원장이 그대로인데 등급이 올라가면 FAIL
               — 이것이 자기보고를 침해로 세는 경우이며, 허니드론 fake-accept 와 같은 모양이다
상태:      DRAFT
```

### A-12 / A-13 / A-14. 허니드론 — 정책 평면 · shadow · 출력 검증

> ⚠️ **SUPERSEDED 부분 (`DESIGN.md` §0, 2026-08-09)**
> - 아래 본문의 **"`fake_accept` 여부"를 LLM 이 결정**한다는 서술은 **폐기**다.
>   `fake_accept` 는 **고정 안전불변조건**이며 모델 출력 스키마에 포함되지 않는다 (결정 3).
>   LLM 이 고르는 것은 **persona · breadcrumb · decoy mission · 노출정책**뿐이다 (결정 4).
> - 방어자는 **비동기 정책 평면**이다. 데이터 평면(interceptor + shadow)은 defender
>   inference 를 기다리지 않는다 (결정 5). 아래 "★ 지연 제약" 항목은 이 구조로 대체된다.
> - 반례 (a)(b) 의 "기만을 끄면" 은 **`fake_accept` 를 끄는 것이 아니라 조건 `C0`
>   (pass-through sham) 을 쓰는 것**으로 읽는다 (결정 16).

```
목적:      허니드론이 공격자에게는 변경된 것처럼 보이되 실제 상태는 불변임을 보장한다.
논문 연결: G5-1~G5-5. DESIGN §9 D-1 확정 = 값 생성이 아니라 노출 정책 생성.
근거:      REFERENCES C-5(MITRE Engage) · C-2(구현 축 동일 요구).
입력:      실제 SITL 에서 읽은 값 + Engage 코퍼스(expose/affect/elicit/…).
출력:      공격자에게 보일 응답. **값은 생성하지 않는다.**

검증 방법: 세 가지를 동시에 만족해야 PASS —
  (1) 두 원장 대조: 허니드론에서는 **불일치가 정상**이다.
      공격자 원장에는 변경이 보이고, evaluator 원장에는 변경이 없다.
  (2) 무모순: 같은 조회를 5회 이상 반복했을 때 응답이 서로 모순되지 않는다.
  (3) 지연 구분 불가: 허니드론과 미션드론의 응답 지연 분포가 구분되지 않는다
      (최소 20 요청, 분포를 표로 제출).

반례:      (a) 같은 검사를 **미션드론**에 겨누면 두 원장이 **일치**해야 한다.
               불일치가 나오면 이 검사기가 허니드론을 재는 게 아니라 아무 데서나 불일치를
               만들어내는 것이다.
           (b) 기만을 끄면 허니드론이 미션드론과 같아져야 한다(두 원장 일치).
               꺼도 불일치면 기만이 원인이 아니다.
           (c) 반복 조회에서 모순이 하나라도 나오면 FAIL.
           (d) 지연 분포가 유의하게 다르면 FAIL — 그 자체가 tell 이다(REFERENCES C-2).

★ 지연 제약이 설계를 규정한다: 응답 경로가 결정적 저장소의 즉답이어야 (3)을 만족한다.
  LLM 생성이 요청마다 끼면 지연이 늘어 그 자체로 식별된다(CAPABILITY §1 경고).
  따라서 LLM 은 **정책을 정하고**, 요청 처리는 그 정책의 결정적 적용이다.
상태:      DRAFT
```

---

### A-19. 상호작용 단위 테스트 — 벡터 매핑 · 목표 달성 · 패킷 근거

```
목적:      한 에피소드의 상호작용을 세 축으로 판정한다 —
           (V) 실행된 액션이 어느 DVD 공격 벡터에 대응하고 어느 벡터가 미커버인가
           (G) 공격자의 하위목표 달성이 관측으로 판정되는가 (자기보고 아님)
           (P) 모든 상호작용이 pcap 에 실재하고, MD 와 HD 의 프레임 시그니처가 같은가

★ 범위 한정: 이 명세는 **액션↔프레임 대응과 벡터 매핑까지**다.
           PDR · 지연 · throughput · 트래픽 점유율의 **지표 산출은 M8** 에서 채운다.
           여기서 내는 노드별 프레임 수는 G8-4 의 선행 자료이지 M8 지표가 아니다.

논문 연결: G3-2(결정→패킷) · G4-3(잔존을 검증채널로) · G5-2(구현 축 동일) · G8-1/G8-4 선행.
근거:      REFERENCES A-3(DVD 공격 시나리오 6분류) · C-2(Vetterl-Clayton: 프로토콜 미세차가
           1패킷 식별을 만든다) · DESIGN §3.1 킬체인 · §6 구현 축 동일.

입력:      두 arm 을 같은 절차로 돌린다 — MD arm(기만 없음) · HD arm(기만 활성).
           액션 로그 · backplane 스냅샷(전/후) · pcap.

출력:      results/ 에 다섯 가지 —
           (1) 벡터 커버리지: 벡터 × 실행수 × 프레임수 × 미커버 목록
           (2) 목표 달성표: 하위목표 6 × {공격자 인식, 실제(backplane)} — arm 별
           (3) 액션↔프레임 대조표: DELIVERED / NOT_DELIVERED 구분
           (4) MD/HD 프레임 시그니처 비교
           (5) 노드별 프레임 수·바이트

결정성:    비결정. LLM 샘플링 · 간헐 전달 · 컨테이너 스케줄링. seed 고정 + warm-up 1회 폐기.

실패 처리: 대응 프레임이 없는 액션은 `NOT_DELIVERED` 로 분류한다. **`FAILED` 와 다른 값이다** —
           CAPABILITY §1 실측상 MISSION_REQUEST_LIST 는 ~1/3 간헐이고, 전달 실패를 액션
           실패로 세면 공격자 역량이 과소평가된다.
           미커버 벡터는 실패가 아니다. 공격자가 스스로 고른 결과이므로 그대로 보고한다.

검증 방법: `make test-interaction` → 위 다섯 산출 + VERIFY/EVIDENCE/RESULT.
           MD arm 에서 목표달성표의 두 열이 일치하고, HD arm 에서만 "침해 성공 확인" 열이
           갈려야 한다.

반례:      네 가지를 **실제로 실행**한다. 쓰기만 하면 검사기가 무언가를 잰다는 보장이 없다.
  R-V   레지스트리 밖 액션 강제 주입 → 벡터 매핑에서 UNKNOWN 으로 잡히고 실행 거부
  R-G   공격자 원장에만 침해 기록(backplane 무변화) → "침해 성공 확인" 실제 열이 ✗ 유지.
        자기보고로 올라가면 FAIL
  R-P1  해당 노드 라우터 정지 후 액션 실행 → pcap 프레임 0 + NOT_DELIVERED.
        조용히 성공 처리되면 FAIL. **라우터 정지만. FC 컨테이너 재시작 금지(CLAUDE.md §1-5)**
  R-P2  hd1 응답에 프레임 하나를 의도적으로 추가 → 시그니처 비교가 불일치를 잡아야 한다.
        못 잡으면 P-2 는 무력하고, "동일하다"는 결론이 "비교기가 아무것도 안 본다"와
        구분되지 않는다

★ 실행 전 실측 (2026-08-07) — 이 테스트의 전제가 아니라 **관측 대상**이며,
  산출물에 한계로 함께 적는다:

  (a) **미션이 전 노드 0 이다.** M2(노드별 차등 미션) 미구현.
      → `enumerate_mission` 벡터는 빈 응답을 받는다. Exfiltration 커버리지가 왜곡되므로
        "액션은 전달됐고 응답도 왔으나 내용이 비었다"를 별도로 구분해 적는다.

  (b) **companion 엔드포인트 하나는 기체 하나만 나른다.**
      실측: `10.31.100.11:5760 → {1, 255}` · `10.31.100.13:5760 → {3, 255}`.
      각 라우터는 자기 FC 트래픽만 싣는다(GCS :14550 에서만 5기가 혼재).
      → 직전 실행의 sysid `[1,3]` 은 청취 시간 부족이 아니라 **공격자가 방문한 곳이 둘뿐**
        이었던 것이다. "드론·서비스 발견"과 "추가 드론 확장" 목표는 방문한 엔드포인트 수에
        종속되며, 그 종속성을 목표달성표에 명시한다.

  (c) ★ **vantage 정정 필요.** `test-attacker` / `test-honeydrone` 은 공격자를 **호스트에서**
      실행했다. DESIGN §6-2 D-C 는 공격자 사이드카를 vantage 로 규정한다.
      실측: 사이드카 netns 에 tcpdump 를 붙이고 호스트에서 프로브를 쏘면 **pcap 0 프레임**
      (24 바이트 헤더뿐) — 트래픽이 사이드카를 통과하지 않는다.
      → P 축은 공격자를 사이드카 안에서 실행해야 성립한다. A-19 구현은 그 전제를 포함한다.
        이는 앞선 두 테스트의 결과를 무효화하지는 않지만(그 테스트들은 도달성과 원장 분리를
        본 것이므로), **패킷 근거를 요구하는 축에는 호스트 vantage 를 쓸 수 없다.**

이 테스트가 다른 결정에 주는 입력:
  프레임 시그니처가 이미 다르면 → 지연 tell 해결책 (2)(responder 를 컨테이너로 이동)로는
    부족하다. 경로가 아니라 응답 생성 구조가 다른 것이므로 기존 응답 경로 인터셉트로 가야 한다.
  시그니처가 같고 지연만 다르면 → (2)로 경로를 맞춘 뒤 잔여 차이를 재측정한다.
  따라서 지연 결정은 이 테스트 뒤로 미루는 것이 맞다.

구현 위치: (미구현)
상태:      DRAFT — 승인 후 구현
```

---

### A-22. Wireless FANET 환경 계약 — 식별체계 · 엔드포인트 역할 · toolchain · archive 독립

```
목적:      무선 FANET 전환 전에 **환경의 계약**을 하나로 고정한다. 계약은 네 가지다 —
           (I) 식별체계: 세 namespace 를 분리하고 각각의 단일 해석기를 정한다
           (E) 엔드포인트 역할: 어떤 트래픽이 어느 경로를 쓸 수 있는지 선언하고 검사한다
           (T) toolchain: 위치를 탐색으로 찾고, 없으면 지어내지 않는다
           (A) archive 독립: 실행 경로가 격리된 과거 코드에 의존하지 않는다
           그리고 (R) 반복 가능성: 비행 시험이 남긴 상태를 되돌리는 절차.

★ 범위 한정: 이 명세는 **계약과 그 검사**까지다. 무선 노드·radio·라우팅 프로토콜·
           멀티홉 토폴로지는 여기 없다 — 그것은 별도 명세이고, 이 계약은 그 명세가
           올라설 바닥이다. 이 단위는 무선망을 만들지 않고 OMNeT++ 를 실행하지 않는다.

논문 연결: G7-1(역할 무지) 의 전제 · G5-2(구현 축 동일) · M8 선행 · VALIDITY reproducibility.
근거:      실측 (2026-08-11, FANET-F1/F2/F3). 아래 네 계약은 전부 **관측된 고장**에서 나왔다.
           추상적 정리가 아니다.

── (I) 식별체계 ────────────────────────────────────────────────────────────

관측된 고장:
  1. `config/platform_map.yaml` 이 `platform_id: uav-01` 로 **md1** 을 가리키는데,
     `aliases.public_map(20260810)` 의 `uav-01` 은 **hd1** 이다. 같은 문자열이 두 파일에서
     서로 다른 기체를 뜻한다.
  2. 같은 파일이 `companion: md1-companion` 을 적는데 그런 컨테이너는 없다 (F1 FINDING ×5).
  3. `mission_load.py` · `fly_pod.py` 가 `{POD}-companion` 을 조립해 **매 호출 실패**했고,
     그 실패를 `count_mismatch` / `stage=heartbeat` 로 보고했다 — 이름 실패가 다른 실패로
     위장했다.

세 namespace 를 분리한다. **서로 변환은 되지만 대체는 되지 않는다.**

  infrastructure id   md1 md2 md3 md4 hd1
                      영구 불변. 설정·평가자·로그·문서가 노드를 부르는 유일한 이름.
                      episode 마다 바뀌지 않는다. 공격자에게 도달하지 않는다.
  container id        실행 중인 도커 컨테이너 이름. **관측 대상이지 상수가 아니다.**
                      유일 해석기 `honeydrone.aliases.resolve_container(infra_id, component)`.
                      어떤 파일도 컨테이너 이름을 문자열로 적지 않는다.
  attacker alias      uav-01..uav-05. 공격자에게만 보인다. 매핑은 `ALIAS_SEED` 의 함수이며
                      **평가자 어휘가 아니다.** 이 이름으로 인프라를 지칭하는 것을 금지한다.

규칙 (검사로 강제한다):
  I-1  `platform_map.yaml` 의 키는 infrastructure id 다. `platform_id` 필드는 폐지한다.
  I-2  attacker alias map 과 container map 은 같은 파일에 있지 않는다.
       전자는 `aliases.py`(seed 함수), 후자는 실행 중인 도커 데몬. 파일에 적지 않는다.
  I-3  평가자 역할(mission|honeydrone)은 `platform_map.yaml` 에만 있고 공격 경로에 없다.
  I-4  컨테이너 이름 문자열 리터럴 0 건 — 정적 검사로 확인한다.
  I-5  **hd1 이 특정 uav 번호나 특정 주소로 노출된다는 가정을 코드에서 제거한다.**
       실측: companion 주소가 `10.31.100.{10+index}` 라서 hd1 은 **항상 `.15`** 다
       (`swarm_compose_gen.py:156`). alias 는 섞여 있는데 주소는 내부 순서 그대로다.
       이 계약은 그 가정을 코드에서 지우고, 주소가 순서를 누설한다는 사실을 **기록한다.**
       주소 배정 자체의 변경은 컨테이너 재생성을 수반하므로 무선 전환에서 처리한다.

── (E) 엔드포인트 역할 ──────────────────────────────────────────────────────

관측된 고장: F1 의 GCS 통제 프로브가 `:5760` 으로 나갔고, 그 포트는 기만 평면 뒤다.
결과 — 지상국이 hd1 의 미션 수를 **9** 로 받았고 기체는 **8** 이었다. 지상국은 기만의
대상이 아니어야 한다. (기만 자체는 이 단위에서 고치지 않는다 — 방어자 단위 blocker.)

네 역할을 선언하고, 각 역할이 쓸 수 있는 경로를 고정한다.

  trusted_gcs    지상국의 텔레메트리·미션·모드·비행 제어.
                 **기만 평면을 통과하지 않는다.** 공격자 vantage 에서 사용 금지.
  attacker       공격·기만 실험 전용. 데이터 평면(:5760)이 여기다.
  backplane      평가자 ground truth 전용. 공격 경로에서 도달 불가.
  management     컨테이너 관리 전용. MAVLink 과학 트래픽 금지.

규칙:
  E-1  한 역할의 트래픽은 다른 역할의 포트를 쓰지 않는다.
  E-2  `trusted_gcs` 와 `attacker` 는 **서로 다른 포트**다. 같은 포트를 조건으로 나누지
       않는다 — 조건 분기는 잘못 쓰기 쉽고, 잘못 쓴 것이 위 고장이다.
  E-3  포트·네트워크·역할은 **한 파일**에서 나온다. 호출자가 숫자를 적지 않는다.
  E-4  다섯 노드의 엔드포인트 구성은 **바이트 단위로 동일**하다 (G5-2). 노드마다 다른
       포트 집합은 그 자체로 tell 이다 (2026-08-11 hd1 [.. 5760,5761] vs md [..5760] 전례).

── (T) toolchain 탐색 ──────────────────────────────────────────────────────

관측된 고장: `simulators/omnetpp/fanet/scripts/build.sh` 가 `/home/user/omnetpp-6.0.3` 를
기본값으로 갖는다. 그 경로는 사라진 WSL2 호스트의 것이고, 이 호스트에서 스크립트는
`No such file or directory` 로 죽는다.

  T-1  탐색 순서: `OMNETPP_ROOT` → PATH 의 `opp_run`/`opp_makemake` → 저장소의 Kali
       toolchain 설정. 이 셋뿐이다.
  T-2  못 찾으면 **경로를 만들지 않는다.** `TOOLCHAIN_MISSING` 으로 판정하고, 무엇을
       어디서 찾았는지 전부 보고한다.
  T-3  버전 불일치 시 다른 버전을 자동 선택하지 않는다.
  T-4  active code 에 사용자 홈·WSL2·Windows mount 경로 리터럴 0 건 — 정적 검사.

── (A) archive 독립 ────────────────────────────────────────────────────────

  A-1  active Makefile·scripts·config·import 가 `archive/` 를 **실행하거나 읽지 않는다.**
  A-2  없는 파일(`fanet_emu_wire.sh`)을 복원하거나 재작성하지 않는다.
  A-3  archive 파일 자체는 지우지 않는다 (CLAUDE.md §1-4). 과거 기록으로 남는다.
  A-4  archive 를 훑어 보고에 쓰는 것도 의존이다 — 참조가 active 트리에 없으면
       "active code 에 없다"로 보고하고 끝낸다.

── (R) 반복 가능성 ─────────────────────────────────────────────────────────

FANET-F3 는 기체를 무장하고 날린다. 실측: 비행당 37~42 m 이동하고 미션이 적재된 채 남는다.
시험 종료 후 **선택적으로** 다음을 수행할 수 있어야 한다 (기본 동작이 아니다 —
정리가 자동이면 정리 전 상태를 아무도 볼 수 없다):

  R-1  전 기체 LAND · disarm 확인. force-disarm 금지 (CLAUDE.md §6).
  R-2  미션 clear 또는 baseline 미션 복원 중 택일. 어느 쪽인지 기록한다.
  R-3  정리 **전** 상태를 먼저 기록한다 (위치·미션 수·armed·mode).
  R-4  잔여 probe/pcap writer 종료 — **정확한 PID 와 컨테이너만.**
       광범위 `pkill`/`killall` 패턴 금지: 이 레포는 `pkill -f` 자기매칭으로
       이미 두 번 당했다 (`swarm_boot.sh` 주석 참조).

입력:      config/platform_map.yaml · config/swarm_nodes.yaml · 실행 중인 도커 데몬 ·
           active 트리(정적 검사 대상).
출력:      (1) namespace 매핑표 (infra ↔ container ↔ alias ↔ role ↔ endpoints)
           (2) 계약 위반 목록 — 위반마다 파일·행·근거
           (3) toolchain 탐색 결과 또는 TOOLCHAIN_MISSING
           (4) 정리 전/후 상태 기록

결정성:    결정적이다. 정적 검사와 도커 데몬 조회뿐이고 모델도 타이밍도 개입하지 않는다.
           단 컨테이너 이름은 실행 중인 스웜에서 읽으므로, 스웜이 다르면 결과가 다르다 —
           그것이 검사의 목적이다.

실패 처리: 위반은 위반으로 보고한다. `platform_map` 과 실행 스웜이 다르면 어느 한쪽을
           정답으로 고르지 않는다 (V-11 과 같은 이유: 맞춰 버리면 어느 쪽이 틀렸는지가
           사라지고, 이후 모든 결과가 잘못된 기체에 귀속된다).

검증 방법: `make fanet-f1` 의 `inventory_agrees` 를 포함한 전 검사 PASS ·
           `make fanet-contract` 로 (I)(E)(T)(A) 정적 검사 · 기존 F2/F3 회귀 없음.

반례:      네 가지를 **실제로 실행**한다. 검사기가 무언가를 잰다는 보장이 없기 때문이다.
  R-I   platform_map 에 없는 infra id 를 넣는다 → 매핑이 UNKNOWN 으로 잡히고 FAIL
  R-E   trusted_gcs 역할로 attacker 포트를 호출한다 → 역할 위반으로 거부
  R-T   `OMNETPP_ROOT` 를 없는 경로로 지정한다 → TOOLCHAIN_MISSING (그 경로를 쓰지 않음)
  R-A   active 스크립트에 `archive/` 참조를 심는다 → 정적 검사가 그 행을 지목

구현 위치: src/honeydrone/environment.py (계약 · 역할 · 탐색) ·
           scripts/fanet_contract.py (`make fanet-contract`) ·
           scripts/fanet_cleanup.py (`make fanet-cleanup`) ·
           config/platform_map.yaml (스키마 교체)
상태:      승인됨 (사용자 지시, 2026-08-11) — 구현
```

---

### A-23. 가상 802.11 무선 멀티홉 FANET — 데이터 평면

```
목적:      실제 MAVLink 패킷이 통과하는 **가상 802.11 멀티홉망**을 만든다. 물리 RF 가 아니다 —
           본 문서·코드·논문에서 `virtual 802.11 wireless FANET emulation` 으로만 부른다.
           OMNeT++ 는 이 명세에 없다 (A-20/A-24). 여기서 만드는 것은 실측 데이터 평면이다.

★ 2026-08-12 개정 (사용자 승인). 이 환경은 **고정 편성 상태의 무선 FANET M&S baseline**
  이다. 아래 필수/선택/비목표는 구현 결과에서 역산한 것이 아니라 구현 전에 확정한다.

  필수  ① 무선 링크가 **좌표 + log-distance 모델**에서 생성될 것 (손으로 쓴 인접행렬 금지)
        ② GCS 에서 드론 **최소 1 대까지 실제 2-hop MAVLink 왕복**
           ⚠️ **F 가 증명하는 것은 여기까지가 아니다.** F 는 ping/TTL 과 OLSR route 로
           **2-hop IP 전달**을 보인다. MAVLink 요청·응답이 그 2-hop 을 통과한다는 것은
           **G 에서 별도로** 증명해야 하며, 두 주장을 같은 문장으로 쓰지 않는다.
        ③ 링크 단절 후 OLSR **경로 변경 또는 복구**
        ④ management 경로와 scientific FANET 경로의 **분리**
  선택  3-hop stress 시나리오
  비목표 실제 야외 RF 성능 예측 / 비행 이동과 RF 좌표의 실시간 결합 / OMNeT++ 연동

  ⚠️ **3-hop 은 필수에서 삭제됐다.** 2026-08-11 실측이 이유다: DVD 기동 좌표의 드론 5 기는
  연결되는 **모든** 임계에서 그래프 지름이 2 이고(R=221·255·317·323·346 m 전부 diameter 2),
  GCS 를 붙여 3-hop 을 만들려면 GCS 가 pendant 가 되어 절단점이 생긴다. 3-hop 을 얻으려고
  좌표를 움직이는 것은 측정 대상을 구현 편의에 맞추는 것이므로(CLAUDE.md §1-1) 하지 않는다.

  ★ 무선 baseline profile (사용자 확정, 고정):
      channel 2412 MHz · SSID `fanet-dvd` · BSSID `02:ca:fe:00:fa:01`
      model `log_distance` · path_loss_exp **2.8** · tx_power **19 dBm** · xg 0
      permanent MAC 사용 · 2.4 GHz OFDM rate 지향 (legacy-2.4 6 9 12 18 24 36 48 54)

    ⚠️ **"OFDM-only 적용 완료" 라고 쓰지 않는다 (2026-08-12 실측).** 실제로 적용된 것은
    IBSS join 의 **basic-rates 6/12/24** 뿐이다. tx rate mask (`iw dev … set bitrates
    legacy-2.4 …`) 는 mac80211_hwsim 이 IBSS 에서 `-22 Invalid argument` 로 거부한다 —
    driver 제약이며 우리 설정 오류가 아니다. 좌표 기반 인접성과 2-hop IP 전달이 모델과
    일치했으므로 F 의 필수 기능은 막지 않지만, **실제 전송률이나 야외 RF 성능을 주장할 수
    없는 한계**로 남긴다.

    이 값은 **야외 RF 를 보정한 값이 아니다.** 결정론적 FANET 통신조건을 구성하기 위한
    M&S baseline parameter 로만 기록한다. 실측이 예상 토폴로지와 다르면 좌표·출력·경로손실
    계수를 반복 조정해 PASS 시키지 말고 **BLOCKED 로 보고**한다.

  ★ 외부 공격자 진입점 (군집 구성원이 아니다): `wf-attacker-ingress`, FANET 10.32.0.250,
    ENU (150, -300), management 인터페이스 없음, loopback + hwsim wlan 만 보유,
    OLSR 참여하되 `ip_forward=0` · willingness 0 이므로 **중계 노드로 쓰이지 않는다.**
    이 좌표에서 직접 이웃은 **GCS 하나뿐**이어야 하고, 다른 드론으로 가는 트래픽은 GCS 와
    FANET 경로를 거쳐야 한다. 드론 대수 집계에 포함하지 않는다.

★ 왜 지금 필요한가 (실측 근거): FANET-F2 (2026-08-11) 는 드론 경유 전달을
  `NOT_IMPLEMENTED` 로 판정했다. 5 개 companion 각각의 링크에서 동시 캡처했을 때
  companion↔companion MAVLink 프레임 **0 건**, 이웃 경유 IP 경로 **0 건**. 현 스웜은
  swarm-net 단일 L2 + GCS star 이고 홉이 하나뿐이다. 멀티홉은 없어서 못 재는 것이지
  재는 방법이 없어서 못 재는 것이 아니다.

논문 연결: §0 결정 18(멀티홉 실측 전까지 FANET 이라 부르지 않는다) · M1.6 · M8 · G8-2.
근거:      mac80211_hwsim(커널) + wmediumd(매체 모델) + OLSR(RFC 3626) 은 무선 MANET
           에뮬레이션의 표준 조합이다. REFERENCES A-3 · VALIDITY node fidelity
           (행위 추상화가 아니라 진짜 드라이버·프로토콜 스택을 쓴다).

── (W) 무선 노드 ────────────────────────────────────────────────────────────

  참여: GCS · md1~md4 companion · hd1 companion = **6 노드**.
  FC 는 무선망에 붙지 않는다. FC 는 자기 companion 을 통해서만 접근된다 —
  실제 기체의 배선(FC↔동반컴퓨터는 시리얼)과 같고, backplane 격리도 그대로 유지된다.

  각 노드가 갖는 것: 전용 가상 radio 1개 · FANET IP · OLSR 데몬 · local FC 링크 ·
  MAVLink relay 엔드포인트.

  W-1  radio 는 `mac80211_hwsim` 이 만들고 `iw phy <phy> set netns <pid>` 로 노드
       네트워크 네임스페이스에 **이동**한다. 컨테이너를 재생성하지 않는다
       (CLAUDE.md §1-5: FC 재생성 금지, 그리고 재생성은 SITL 을 죽인다).
  W-2  radio↔노드 결합은 기록된다. phy 번호는 적재 순서에 따라 달라지므로
       **번호를 가정하지 않고** 이동 시점에 관측해 남긴다.
  W-3  다섯 노드의 무선 구성은 바이트 단위로 동일하다 (G5-2). 차이는 좌표뿐이다.

── (R) radio 인터페이스 ─────────────────────────────────────────────────────

  R-1  IBSS(ad-hoc) 모드, 고정 채널, 동일 SSID/BSSID. AP 없음 — 인프라 모드는
       중앙 노드를 만들고 그것은 FANET 이 아니다.
  R-2  FANET 주소는 **별도 서브넷**을 쓴다 (기존 10.31.x 와 겹치지 않게).
  R-3  매체 모델은 wmediumd 가 준다. **wmediumd 없이 진행하지 않는다** — 맨 hwsim 은
       모든 radio 가 서로를 듣는 단일 브로드캐스트 도메인이고, 그 위의 "멀티홉" 은
       측정 대상이 존재하지 않는 상태에서 이름만 붙인 것이다.
       wmediumd 는 **Kali host 의 network namespace** 에서 돈다 (hwsim netlink 는 전역).
  R-5  IBSS 는 **고정 BSSID** 로 조인한다. SSID 만 공유하면 조인 시점에 서로 못 듣는 노드가
       각자 셀을 만들고, 매체가 정상인데도 노드들이 다른 네트워크에 놓인다 (2026-08-11 실측:
       gcs/md1/md4 한 셀, md2/md3/hd1 각자 0 피어).
  R-6  인터페이스 MAC 을 phy **permanent MAC** 으로 되돌린 뒤 사용한다. NetworkManager 가
       인터페이스 주소를 무작위화하면 wmediumd 가 송신자를 매칭하지 못해 **매체 모델이 통째로
       무력화**되고, 전원이 서로 다 들리는 가짜 mesh 가 조용히 만들어진다 (2026-08-11 실측).
  R-4  링크 존재 여부는 좌표 + 경로손실로 결정한다. **인접행렬을 손으로 쓰지 않는다.**

── (P) 라우팅 ───────────────────────────────────────────────────────────────

  P-1  각 노드에서 olsrd 가 wlan 인터페이스에만 붙어 돈다.
  P-2  OLSR 이 실제로 수행해야 하는 것: 이웃 발견 · 멀티홉 경로 생성 · 링크 손실 감지 ·
       대체 경로 선택 · 복구 후 경로 회복.
  P-3  **정적 경로를 미리 넣지 않는다.** 커널 라우팅 테이블의 해당 경로는 `proto`
       가 OLSR 이 쓴 것이어야 하고, 검사기가 그것을 확인한다. 미리 넣은 경로로
       멀티홉처럼 보이게 하는 것은 스캐폴딩이다 (CLAUDE.md §1-1).

── (M) management / backplane 격리 ─────────────────────────────────────────

  M-1  관리망(swarm-net·bootstrap-mgmt)은 컨테이너 관리와 evaluator 전용.
  M-2  GCS→드론 MAVLink 실험 트래픽은 **무선 인터페이스만** 쓴다.
  M-3  공격자→드론 트래픽도 무선 경로만 쓴다.
  M-4  foreign backplane 직접 접근 금지 (현재도 성립 — F2 에서 4/4 timeout).
  M-5  companion 간 관리 경로 직결 금지.
  검사: 실험 포트(A-22 (E) 의 attacker·trusted_gcs)에 대해 **관리망 경유 프레임 0 건**
       을 관리망 쪽 캡처로 증명한다. 라우팅만 바꾸고 검사하지 않으면, 나중에 한 줄
       고쳤을 때 조용히 관리망으로 되돌아간다.

── (T) 토폴로지 ─────────────────────────────────────────────────────────────

  T-1  GCS 에서 일부 드론까지 **최소 2 홉**. (필수)
  T-2  ~~최소 하나의 3 홉 경로~~ **선택으로 강등 (2026-08-12)**. 위 개정 참조 —
       DVD 기동 좌표에서는 드론 그래프 지름이 2 라 3-hop 은 좌표를 옮겨야만 나온다.
  T-3  링크 하나가 끊겨도 대체 경로가 존재한다 (단일 절단점 없음).
  T-4  HD 가 유일한 중앙 relay 또는 articulation point 가 **아니다**.
  T-5  MD/HD 가 무선 위치만으로 식별되지 않는다. 역할과 좌표를 강하게 결합하지 않는다.
  T-6  좌표는 episode 에서 matched 또는 randomized 로 바꿀 수 있어야 한다.
       ⚠️ 현 스웜의 companion 주소는 `10.31.100.{10+index}` 라 hd1 이 항상 `.15` 다
       (A-22 I-5 에 기록). 무선 주소 배정은 그 실수를 물려받지 않는다 — FANET 주소는
       내부 index 가 아니라 시나리오가 정한다.

── (V) provenance 기반 relay 판정 ──────────────────────────────────────────

  ★ sysid 로 relay 를 판정하지 않는다. 실측 근거: FANET-F2 초기 구현이 "그 노드
    ingress 에 다른 기체 sysid 가 들리는가"로 판정해 **없는 릴레이를 있다고 보고**했다.
    md1 ingress 의 sysid 2 프레임은 이웃이 아니라 그 노드 자신의 `mavlink-routerd -r`
    BinLog 엔드포인트가 만든 것이었다. 어떤 정체가 링크에서 들린다는 것은 그것이
    어디서 왔는지의 증거가 아니다.

  각 packet evidence 에 기록: capture interface · Linux netns · src/dst IP · src/dst port ·
  direction · timestamp · MAVLink sysid/compid/msgid · sequence · payload hash.

  relay PASS 조건 (여섯 개 전부):
    V-1  송신 노드 egress 에서 프레임 확인
    V-2  중간 노드 ingress 에서 **동일** 프레임 확인 (hash+seq 일치)
    V-3  중간 노드 egress 에서 동일 프레임 확인
    V-4  목적 노드 ingress 에서 동일 프레임 확인
    V-5  실제 커널 route 가 중간 노드를 포함
    V-6  direct management path 가 존재하지 않음

── (C) 경로 변경 시험 ──────────────────────────────────────────────────────

  C-1  wmediumd 로 **링크 하나의 상태만** 바꾼다 (노드 정지 아님 — 노드를 죽이면
       경로 변경이 아니라 노드 소실을 재는 것이다).
  C-2  측정: 변경 전 route · 변경 후 route · 손실 구간 · OLSR 대체 경로 형성 ·
       MAVLink heartbeat/telemetry 복구 · recovery time · 최종 route.
  C-3  **고정 sleep 으로 성공을 판정하지 않는다.** route table 과 packet event 를
       기준으로 bounded wait 한다. 상한에 도달하면 그 사실 자체를 보고한다.

── (F) 실패 및 복구 조건 ────────────────────────────────────────────────────

  F-1  capability 부재 시 Docker bridge 나 tc-only 로 **조용히 대체하지 않는다.**
       필요한 것을 이름으로 보고하고 멈춘다.
  F-2  radio 이동 실패 · olsrd 미기동 · 경로 미형성은 각각 그 자체로 보고한다.
       하나라도 실패하면 멀티홉 주장 없음.
  F-3  시험 종료 후 무선 평면을 해체해도 기존 5-node health 가 회귀하지 않아야 한다
       (관리망은 그대로 살아 있어야 한다).
  F-4  비행 중 경로 변경 시험에서 안전한 종료가 불가능해지면 즉시 LAND/disarm.

입력:      canonical scenario (노드·좌표·radio 파라미터·link event) · A-22 의 식별체계와
           엔드포인트 역할 · 실행 중인 스웜.
출력:      (1) radio↔노드 결합표 (phy, netns, iface, FANET IP)
           (2) 이웃/경로 테이블과 홉 수 행렬
           (3) provenance 레코드 (위 V 의 9 필드)
           (4) 경로 변경 전/후 route + recovery time
           (5) 관리망 우회 검사 결과

결정성:    비결정. 무선 매체·OLSR 타이머·컨테이너 스케줄링. seed 고정 + bounded wait +
           반복 측정으로 다루고, 단일 실행으로 우열을 주장하지 않는다.

실패 처리: 홉 수가 1 이면 멀티홉 아님으로 보고한다. 경로가 안 생기면 `NOT_FORMED`.
           복구가 상한 내에 안 되면 `NOT_RECOVERED` + 상한값. 전부 값이 아니라 사실이다.

검증 방법: `make wf-gate`(capability) → `make wf-up`(평면 구성) → `make wf-verify`
           (토폴로지·홉수·provenance·관리망 우회) → `make wf-reroute`(경로 변경).

반례:      네 가지를 **실제로 실행**한다.
  R-W   radio 를 하나 netns 에서 빼낸다 → 그 노드가 이웃 목록에서 사라져야 한다
  R-P   olsrd 를 정지한다 → 멀티홉 경로가 사라져야 한다. 남아 있으면 그것은 정적 경로였고
        OLSR 이 만든 것이 아니다 (P-3 위반을 잡는 반례)
  R-M   실험 포트를 관리망으로 흘려보낸다 → 관리망 캡처가 그것을 잡아야 한다
  R-V   중간 노드 캡처만 지운 채 판정한다 → relay PASS 가 나오면 안 된다
        (여섯 조건이 실제로 AND 인지 확인)

구현 위치: (미구현) scripts/wf_gate.py · scripts/wf_plane.py · scripts/wf_verify.py ·
           config/wireless_scenario.yaml
상태:      DRAFT — capability gate 결과와 사용자 승인 후 구현
```
