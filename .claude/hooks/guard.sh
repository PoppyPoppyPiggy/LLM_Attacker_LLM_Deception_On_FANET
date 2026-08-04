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
    (r"\bgit\s+rm\b",
     "git rm 금지 — 제거는 git mv 로 archive/ 격리"),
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
