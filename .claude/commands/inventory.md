---
description: 코드 인벤토리를 갱신하고 의심 코드를 스캔한다
---

1. make audit-suspicious 를 실행한다
2. 결과의 각 히트를 실제로 코드를 읽고 REAL / MOCK / UNCERTAIN 판정한다
   (스캐너 출력을 그대로 옮기지 마라)
3. INVENTORY_TEMPLATE.md 양식에 따라 INVENTORY.md 를 갱신한다
4. make _selfcheck 로 Makefile 도달 불가 스크립트를 확인한다

분류 기준은 DESIGN.md §7(폐기) / §8(유지) 를 쓴다.
기존 md 문서를 근거로 인용하지 마라. grep 결과와 파일:라인만 근거다.

마지막에 §8 요약과 §9 사용자 확인 필요 항목을 대화로 보고하라.
