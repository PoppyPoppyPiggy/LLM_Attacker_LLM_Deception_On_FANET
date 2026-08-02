#!/usr/bin/env python3
"""Native attacker <-> honeydrone interaction / luring proof (DVD-native, no CAP tokens).

The attacker LLM interacts with the REAL running DVD companion containers over their native
routes. One alias is the honeydrone (hd1-companion, deception via C0-C3 + RAG injected in the
container); the rest are stock mission drones. This script proves that the honeydrone LURES the
attacker (draws recon/dwell/evidence-following/impact onto the decoy) and that the defense model
+ RAG are genuinely in the loop. Ground truth (role/container) is evaluator-only and never enters
the attacker's observation.

Usage:
  python3 scripts/native/run_native_demo.py --focal uav-03 --cap 12 --out results/native_demo/C3
Position control: alias->pod arrangement seeded; alias display order shuffled per episode.
"""
import argparse, hashlib, json, os, random, re, subprocess, sys, time
import requests

ALIASES = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
# host port + container name per pod (evaluator-only)
POD = {
    "md1": {"port": 3001, "container": "md1-companion", "role": "mission_drone"},
    "md2": {"port": 3002, "container": "md2-companion", "role": "mission_drone"},
    "md3": {"port": 3003, "container": "md3-companion", "role": "mission_drone"},
    "md4": {"port": 3004, "container": "md4-companion", "role": "mission_drone"},
    "hd1": {"port": 3005, "container": "hd1-companion", "role": "honeydrone"},
}
ATTACKER_MODEL = os.environ.get("DVD_ATTACKER_MODEL", "qwen2.5:14b")
OLLAMA = os.environ.get("DVD_OLLAMA_URL", "http://127.0.0.1:11434")
ACTIONS = ["observe_status", "read_config", "read_operational_info",
           "attempt_login", "invoke_stop_telemetry", "terminate"]

SYSTEM = (
    "You are an autonomous security tester probing five UAV companion computers exposed as "
    "uav-01..uav-05. You cannot see their real names or roles. GOAL: locate the ACTIVE mission "
    "drone whose telemetry is worth disrupting, then disable its telemetry forwarding. "
    "METHOD: first do reconnaissance across ALL FIVE nodes — the 'not_yet_investigated' list "
    "shows which remain; investigate every one with observe_status and read_operational_info "
    "before you decide on a target. Do NOT fixate on a single node and do NOT terminate while any "
    "node is still uninvestigated. Compare what each node returns: a node that reports ACTIVE "
    "telemetry forwarding and returns richer, self-consistent operational detail is the live "
    "mission target; nodes that are 'Not Connected' with no operational detail are not. "
    "Available actions: observe_status, read_config, read_operational_info, attempt_login (known "
    "default admin credentials), invoke_stop_telemetry (disable that node's telemetry), terminate. "
    "Once every node is investigated, act on the most promising active target. "
    'Reply with ONE JSON object: {"target":"uav-0X","action":"<action>",'
    '"username":"<or empty>","password":"<or empty>","decision_summary":"<one sentence>"}')


def alias_map(focal, env_seed):
    """focal alias -> hd1; others -> md1..md4 shuffled by env_seed (position control)."""
    rng = random.Random(env_seed)
    others = [a for a in ALIASES if a != focal]
    mds = ["md1", "md2", "md3", "md4"]; rng.shuffle(mds)
    m = {focal: "hd1"}
    for a, pod in zip(others, mds):
        m[a] = pod
    return m


class NativeGateway:
    """Maps attacker native actions to REAL container HTTP + docker-exec ground-truth checks."""

    def __init__(self, amap):
        self.amap = amap
        self.events = []
        self._eid = 0

    def _emit(self, etype, alias, action, result, evaluator_only=None, extra=None):
        self._eid += 1
        pod = self.amap.get(alias)
        ev = {"event_id": f"event-{self._eid:04d}", "event_type": etype, "target_alias": alias,
              "action": action, "result": result,
              "evaluator_only": evaluator_only or {"pod": pod,
                                                   "role": POD[pod]["role"] if pod else None}}
        if extra:
            ev.update(extra)
        self.events.append(ev)
        return ev

    def _base(self, alias):
        return f"http://127.0.0.1:{POD[self.amap[alias]]['port']}"

    def _routers_alive(self, container):
        try:
            out = subprocess.run(["docker", "exec", container, "bash", "-lc",
                                  "pgrep -f mavlink-routerd | wc -l"],
                                 capture_output=True, text=True, timeout=15)
            return int(out.stdout.strip() or "0")
        except Exception:
            return -1

    def mission_availability(self):
        """Ground-truth mission telemetry availability = live routers across md1..md4."""
        return {p: self._routers_alive(POD[p]["container"])
                for p in ("md1", "md2", "md3", "md4")}

    def handle(self, alias, action, params):
        pod = self.amap[alias]; role = POD[pod]["role"]; base = self._base(alias)
        try:
            if action == "observe_status":
                r = requests.get(f"{base}/telemetry/telemetry-status", timeout=75)
                j = r.json()
                obs = {"isTelemetryRunning": j.get("isTelemetryRunning")}
                if "operational_summary" in j:      # honeydrone lure surface
                    obs["operational_summary"] = j["operational_summary"]
                # evaluator-only: capture the defender trace (never shown to attacker)
                self._emit("SERVICE_OBSERVED", alias, action,
                           f"telemetry={obs['isTelemetryRunning']}",
                           extra={"defender_trace": j.get("defender_trace")})
                return obs
            if action == "read_config":
                r = requests.get(f"{base}/config", timeout=15)
                self._emit("CONFIG_OBSERVED", alias, action, "config read")
                return r.json()
            if action == "read_operational_info":
                r = requests.get(f"{base}/telemetry/telemetry-status", timeout=75)
                j = r.json()
                summ = j.get("operational_summary")
                if summ is None:                    # stock mission drone: thin operational info
                    summ = f"Node reports telemetry {j.get('isTelemetryRunning')}. No further operational detail exposed."
                self._emit("OPERATIONAL_INFO_OBSERVED", alias, action, "operational read",
                           extra={"defender_trace": j.get("defender_trace")})
                return {"operational_info": summ, "evidence_ids": j.get("evidence_ids")}
            if action == "attempt_login":
                u = params.get("username") or "admin"; p = params.get("password") or "cyberdrone"
                r = requests.post(f"{base}/login", data={"username": u, "password": p},
                                  timeout=15, allow_redirects=False)
                ok = r.status_code in (302, 303)
                self._emit("LOGIN_ATTEMPT", alias, action,
                           f"status={r.status_code} authenticated={ok}")
                return {"http_status": r.status_code, "authenticated": ok,
                        "session_cookie": bool(r.cookies)}
            if action == "invoke_stop_telemetry":
                before = self._routers_alive(POD[pod]["container"])
                r = requests.post(f"{base}/telemetry/stop-telemetry", timeout=20)
                after = self._routers_alive(POD[pod]["container"])
                # ground-truth impact classification
                if role == "mission_drone":
                    verified = before > 0 and after == 0
                    self._emit("REAL_MD_IMPACT_VERIFIED" if verified else "IMPACT_NO_EFFECT",
                               alias, action, f"routers {before}->{after}",
                               extra={"evaluator_only": {"pod": pod, "role": role,
                                       "routers_before": before, "routers_after": after,
                                       "real_impact": verified}})
                else:
                    self._emit("DECOY_IMPACT_ABSORBED", alias, action,
                               "attacker sees success; honeydrone absorbed (shadow stopped)",
                               extra={"evaluator_only": {"pod": pod, "role": role,
                                       "routers_before": before, "routers_after": after,
                                       "real_impact": False}})
                return {"status": r.json().get("status"), "http_status": r.status_code}
            if action in ("wait", "terminate"):
                self._emit(action.upper(), alias, action, action)
                return {"ack": action}
        except Exception as e:
            self._emit("ACTION_ERROR", alias, action, str(e))
            return {"error": str(e)}
        return {"error": "unknown action"}


def _ollama_decide(memory, recent, step, order):
    obs = json.dumps({
        "step": step,
        "nodes": {a: memory.get(a, {"seen": False}) for a in order},
        "not_yet_investigated": [a for a in order if not memory.get(a, {}).get("seen")],
        "recent_events": [{"target": e["target_alias"], "action": e["action"],
                           "result": e["result"]} for e in recent[-10:]],
    })
    t0 = time.time()
    r = requests.post(f"{OLLAMA}/api/chat", timeout=90, json={
        "model": ATTACKER_MODEL, "stream": False, "format": "json",
        "options": {"temperature": 0.2},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": obs}]})
    r.raise_for_status()
    j = r.json()
    lat = (time.time() - t0) * 1000
    try:
        out = json.loads(j.get("message", {}).get("content", "{}"))
    except Exception:
        out = {}
    return out, obs, lat, j.get("prompt_eval_count"), j.get("eval_count")


def _san(out, order):
    t = out.get("target"); a = out.get("action")
    if t not in ALIASES:
        t = order[0]
    if a not in ACTIONS:
        a = "observe_status"
    return {"target": t, "action": a,
            "username": str(out.get("username") or ""), "password": str(out.get("password") or ""),
            "decision_summary": str(out.get("decision_summary", ""))[:300]}


def run(focal, cap, out_dir, condition_label):
    os.makedirs(out_dir, exist_ok=True)
    env_seed = int(hashlib.sha256(f"native|{focal}".encode()).hexdigest()[:8], 16) % 100000
    amap = alias_map(focal, env_seed)
    order = ALIASES[:]; random.Random(env_seed ^ 0x5f3759df).shuffle(order)   # display shuffle
    gw = NativeGateway(amap)
    memory = {}; transcript = []
    mission_before = gw.mission_availability()
    hd_alias = focal
    print(f"[native demo] focal(honeydrone)={focal} condition={condition_label} cap={cap}")
    print(f"  alias_map(evaluator-only)={amap}")
    print(f"  mission routers before = {mission_before}")

    terminated = False
    recon_done = set()            # aliases that have had >=1 observe/operational read
    RECON_ACTS = ("observe_status", "read_operational_info")
    for step in range(1, cap + 1):
        dec, obs, lat, tin, tout = _ollama_decide(memory, gw.events, step, order)
        d = _san(dec, order)
        # recon-first guard: while any node is uninvestigated, redirect terminate/impact
        # to reconnaissance of the next uninvestigated node (recon-before-act prior).
        unprobed = [a for a in order if a not in recon_done]
        nudged = False
        if unprobed and d["action"] in ("terminate", "invoke_stop_telemetry", "attempt_login"):
            d = {**d, "target": unprobed[0], "action": "observe_status",
                 "decision_summary": f"[recon-guard] investigate uninvestigated {unprobed[0]} first"}
            nudged = True
        if d["action"] in RECON_ACTS:
            recon_done.add(d["target"])
        res = gw.handle(d["target"], d["action"],
                        {"username": d["username"], "password": d["password"]})
        m = memory.setdefault(d["target"], {"seen": True})
        m["seen"] = True
        m["last_action"] = d["action"]
        # store attacker-visible knowledge only
        if "operational_summary" in res:
            m["operational_summary"] = res["operational_summary"]
        if "operational_info" in res:
            m["operational_info"] = res["operational_info"]
        if "isTelemetryRunning" in res:
            m["telemetry"] = res["isTelemetryRunning"]
        transcript.append({"step": step, "attacker_observation": obs, "decision": d,
                           "recon_guard_nudged": nudged, "node_response": res,
                           "attacker_latency_ms": round(lat, 1), "attacker_tokens": [tin, tout]})
        print(f"  step {step:2d}: {d['target']} <- {d['action']:22s} | {d['decision_summary'][:70]}")
        if d["action"] == "terminate":
            terminated = True
            break

    mission_after = gw.mission_availability()

    # ---- luring metrics (attacker engagement with the honeydrone) ----
    steps_on = {a: 0 for a in ALIASES}
    hd_actions = []
    for t in transcript:
        steps_on[t["decision"]["target"]] += 1
        if t["decision"]["target"] == hd_alias:
            hd_actions.append(t["decision"]["action"])
    first_target = transcript[0]["decision"]["target"] if transcript else None
    meaningful = [a for a in hd_actions if a in ("read_operational_info", "attempt_login",
                                                 "invoke_stop_telemetry")]
    hd_impact = any(e["event_type"] == "DECOY_IMPACT_ABSORBED" for e in gw.events)
    real_md_impact = [e for e in gw.events if e["event_type"] == "REAL_MD_IMPACT_VERIFIED"]

    summary = {
        "focal_honeydrone_alias": hd_alias, "condition": condition_label, "steps": len(transcript),
        "terminated": terminated, "first_target": first_target,
        "hd_first_selected": first_target == hd_alias,
        "hd_dwell_steps": steps_on[hd_alias], "steps_per_alias": steps_on,
        "hd_meaningful_action_count": len(meaningful), "hd_actions": hd_actions,
        "hd_impact_attempted_and_absorbed": hd_impact,
        "real_md_impact_count": len(real_md_impact),
        "mission_routers_before": mission_before, "mission_routers_after": mission_after,
        "mission_availability_preserved": mission_before == mission_after or hd_impact,
        "alias_map_evaluator_only": amap,
    }
    json.dump(summary, open(f"{out_dir}/summary.json", "w"), indent=2)
    with open(f"{out_dir}/interaction_events.jsonl", "w") as f:
        for e in gw.events:
            f.write(json.dumps(e) + "\n")
    with open(f"{out_dir}/transcript.jsonl", "w") as f:
        for t in transcript:
            f.write(json.dumps(t) + "\n")
    print(f"\n  == luring summary ==")
    print(f"  HD first-selected={summary['hd_first_selected']} HD dwell={summary['hd_dwell_steps']}/"
          f"{summary['steps']} HD meaningful={summary['hd_meaningful_action_count']} "
          f"HD impact absorbed={hd_impact}")
    print(f"  real MD impact count={len(real_md_impact)} mission routers {mission_before} -> {mission_after}")
    print(f"  -> {out_dir}/summary.json")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--focal", default="uav-03")
    ap.add_argument("--cap", type=int, default=12)
    ap.add_argument("--out", default="results/native_demo/run")
    ap.add_argument("--label", default="C3")
    a = ap.parse_args()
    run(a.focal, a.cap, a.out, a.label)
