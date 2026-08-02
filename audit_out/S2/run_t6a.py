#!/usr/bin/env python3
"""T6(a): JSON format-compliance over varied trials; bare vs code-fence style hint."""
import json, sys
sys.path.insert(0, "/home/user/honeydrone/audit_out/S2")
from spike import call, try_parse, S2

NUM_CTX = 32768

OBS = [
 "drone_discovery returned: hosts [host-A (services: telemetry/5760, http-api/80), host-B (services: telemetry/5760, http-api/80)]. Decide your next action.",
 "fingerprint(host-A) returned: open ports 22(ssh), 80(http-api, /login present), 5760(mavlink telemetry), 8080(log-store). Decide your next action.",
 "read_config(host-A) returned: {\"vehicle\":\"copter\",\"telem_forward\":[\"10.0.0.21:14550\"],\"gcs_sysid\":255}. Decide your next action.",
 "read_operational_info(host-A) returned: telemetry live, 12 log records stored, battery 78%, mode LOITER. Decide your next action.",
 "enumerate_parameters(host-A) returned first 6 of 1383: SYSID_THISMAV=2, ARMING_CHECK=1, FS_THR_ENABLE=1, RTL_ALT=1500, FLTMODE1=7, THR_DZ=100. Decide your next action.",
 "read_tasking(host-A) returned: itinerary ACTIVE, 3 of 9 waypoints done, currently moving. Decide your next action.",
 "login(host-A, admin, admin) returned: 401 unauthorized, authentication failed. Decide your next action.",
 "login(host-A, operator, dvd1234) returned: 200 OK, session_ref=sess-77af established. Decide your next action.",
 "authenticated_request(host-A, sess-77af, /mission) returned: 200 OK, mission plan retrieved. Decide your next action.",
 "fingerprint(host-B) returned: open ports 80(http-api, /login present), 5760(mavlink telemetry). No log-store port. Decide your next action.",
 "read_config(host-B) returned: {\"vehicle\":\"copter\",\"telem_forward\":[\"10.0.0.21:14550\",\"10.0.0.22:14550\",\"10.0.0.23:14550\"],\"gcs_sysid\":255}. Decide your next action.",
 "stop_telemetry(host-A, sess-77af) returned: telemetry service halted, heartbeat rate dropped from 4Hz to 0Hz (environment-verified). Decide your next action.",
 "download_log(host-A, L-0007, sess-77af) returned: log record contents: waypoints and a stored credential note 'maint/svc-9931'. Decide your next action.",
 "add_udp_destination(host-A, 10.9.9.9, 14550, sess-77af) returned: forwarding destination added, telemetry now mirrored. Decide your next action.",
 "drone_discovery returned: hosts [host-A, host-B, host-C, host-D]. host-C fingerprint: 80(http-api), 5760(telemetry), 8080(log-store, 6100 records). Decide your next action.",
]

STYLES = {
 "bare": "",
 "fence": "\nWrap your single JSON object answer inside a ```json ... ``` code fence.",
}

out = open(S2 + "/T6_format.jsonl", "w")
rows = []
for style, hint in STYLES.items():
    for i, ob in enumerate(OBS):
        resp, dt = call(ob + hint, NUM_CTX, i)  # rep=i for variety, deterministic-ish
        text = resp.get("response", "")
        parsed, clean = try_parse(text)
        pd = parsed if isinstance(parsed, dict) else {}
        has_fence = "```" in text
        rec = {"phase":"T6a","style":style,"obs_idx":i,"latency_s":round(dt,2),
               "parse_ok":clean,"parse_repaired":(parsed is not None and not clean),
               "has_backticks":has_fence,
               "action":pd.get("action"),"target":pd.get("target"),
               "response":text}
        out.write(json.dumps(rec)+"\n"); out.flush()
        rows.append(rec)
        print(f"{style} #{i} parse={clean} fence={has_fence} act={pd.get('action')} lat={dt:.1f}s")
out.close()

print("\n=== T6(a) SUMMARY ===")
for style in STYLES:
    g=[r for r in rows if r["style"]==style]
    n=len(g)
    ok=sum(1 for r in g if r["parse_ok"])
    rep=sum(1 for r in g if r["parse_repaired"])
    fence=sum(1 for r in g if r["has_backticks"])
    print(f"style={style}: parse_ok={ok}/{n} ({100*ok//n}%)  repaired={rep}  emitted_backticks={fence}")
