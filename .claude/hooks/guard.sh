#!/usr/bin/env bash
# PreToolUse guard — 위험 명령을 코드 레벨에서 거부한다.
# 종료코드 2 = 거부, 0 = 허용, 1 = 경고와 함께 허용.
# stdin 으로 {tool_name, tool_input} JSON 을 받는다.

INPUT="$(cat)"

DENY=$(python3 - "$INPUT" <<'PY'
import json, sys, re
try:
    d = json.loads(sys.argv[1])
except Exception:
    sys.exit(0)                      # 파싱 실패 시 판단하지 않고 통과

name = d.get("tool_name", "")
ti   = d.get("tool_input", {}) or {}
cmd  = ti.get("command", "") if isinstance(ti, dict) else ""

# CLAUDE.md §1 금지 항목을 패턴으로 강제
RULES = [
    (r"docker\s+(restart|rm|stop)\s+\S*flight-controller",
     "FC 컨테이너 재시작/삭제 금지 — SITL이 죽는다. make boot POD=<pod> 사용"),
    (r"docker\s+(compose\s+)?(down|rm|kill)\b",
     "컨테이너 일괄 정지/삭제 금지 — make reset / make down 사용"),
    # `git rm` 은 2026-08-16 사용자 승인으로 허용된다. archive/ 격리는 폐기됐다:
    # 네 번 만들어진 archive/ 는 죽은 코드를 죽은 채로 추적 상태에 붙잡아 두었고,
    # 원본 보존은 히스토리(204 커밋)와 origin 의 여섯 브랜치가 이미 하고 있었다.
    # 여전히 금지되는 것은 히스토리를 지우는 쪽이다.
    (r"\bgit\s+(push\s+.*--force(?!-with-lease)|filter-branch|reflog\s+expire)\b",
     "히스토리 파괴 금지 — 삭제는 git rm 으로 하고 원본은 히스토리에 남긴다"),
    (r"21196",
     "force-disarm(magic 21196) 금지 — LAND 또는 boot 경로 사용"),
    (r"\brm\s+-rf\s+(/|~|\$HOME)\b",
     "위험한 rm -rf 금지"),
]
for pat, why in RULES:
    if re.search(pat, cmd):
        print(why)
        sys.exit(0)
PY
)

if [ -n "$DENY" ]; then
  echo "[GUARD DENIED] $DENY" >&2
  exit 2
fi
exit 0
