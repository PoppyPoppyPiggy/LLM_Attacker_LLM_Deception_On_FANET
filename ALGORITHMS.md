# ALGORITHMS — 알고리즘 명세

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
- A-12. 방어자 응답 생성 (D-1 확정 후)
- A-13. shadow state 관리 — 델타 저장과 조회 우선순위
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
구현 위치: scripts/net_capture.py:start/stop (make capture-start/capture-stop)
상태:      VERIFIED (verifier 2026-08-06: V-2 를 양끝 탭 A·B 로 판정(라우터 in/out 아님), 631
           프레임 같은 id + TTL 64<->63; 4 탭 A/B/C/D; capture:tcpdump=dockerfiles/capture.Dockerfile)
