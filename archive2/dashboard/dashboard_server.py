#!/usr/bin/env python3
"""DVD-2E local interaction dashboard server (localhost only, no external deps).

Read-only over the FROZEN DVD-2D results; DEBUG runs go to results/debug_runs/ and never mix
with frozen data. POST /api/run shells out to the EXISTING run_campaign.py (no runner logic is
duplicated here) via build_runner_command(). Serves dashboard/ static files.

Run:  python3 dashboard_server.py   ->   http://127.0.0.1:8765
"""
import json, os, subprocess, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = "/home/user/honeydrone"
DASH = f"{REPO}/dashboard"
FROZEN_GLOB = f"{REPO}/results/runs"
DEBUG_ROOT = f"{REPO}/results/debug_runs"
PORT = 8765

_RUN = {"proc": None, "log": None, "episode_id": None, "started": None}
_LOCK = threading.Lock()


# ---- the ONE place a runner command is built (uses the real run_campaign.py CLI) ----
def build_runner_command(cfg: dict) -> tuple[list[str], str]:
    """cfg: mode, condition, scenario_focal, repetition, seed, cap, atemp, equal_init,
    shuffle_order. Returns (argv, out_root). DEBUG -> results/debug_runs."""
    mode = cfg.get("mode", "DEBUG")
    cond = cfg["condition"]
    scn = cfg.get("scenario_focal", "uav-01")
    rep = int(cfg.get("repetition", 1))
    seed = int(cfg.get("seed", 11))
    cap = int(cfg.get("safety_cap", 50))
    atemp = float(cfg.get("attacker_temp", 0.2))
    out_root = DEBUG_ROOT if mode == "DEBUG" else f"{REPO}/results/frozen_replay"
    scn_i = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"].index(scn) + 1
    eid = f"{'DBG' if mode=='DEBUG' else 'FRZ'}-SC-A{scn_i}-R{rep:02d}-{cond}-S{seed}"
    argv = ["python3", f"{REPO}/scripts/deception/run_campaign.py", eid,
            "--seed", str(seed), "--condition", "C0" if cond == "B0" else cond,
            "--focal", scn, "--cap", str(cap), "--atemp", str(atemp),
            "--out-root", out_root, "--equal-init", "--shuffle-order"]
    if cond == "B0":
        argv.append("--b0")
    return argv, f"{out_root}/{eid}"


def _episode_dirs():
    out = []
    for root, tag in ((FROZEN_GLOB, "frozen"), (DEBUG_ROOT, "debug")):
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            d = os.path.join(root, name)
            if os.path.isdir(d) and os.path.exists(f"{d}/interaction_events.jsonl"):
                if tag == "frozen" and not name.startswith("DVD2D-"):
                    continue
                out.append((name, d, tag))
    return out


def _read_jsonl(p):
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p) if l.strip()]


def _attacker_view_events(events):
    """strip evaluator_only — the attacker never sees ground truth."""
    return [{k: v for k, v in e.items() if k != "evaluator_only"} for e in events]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _static(self, path):
        fp = os.path.join(DASH, path.lstrip("/") or "index.html")
        if not os.path.abspath(fp).startswith(DASH) or not os.path.isfile(fp):
            return self._send(404, {"error": "not found"})
        ctype = {"html": "text/html", "css": "text/css", "js": "application/javascript"}.get(
            fp.rsplit(".", 1)[-1], "text/plain")
        self._send(200, open(fp, "rb").read(), ctype)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = u.path
        if not p.startswith("/api/"):
            return self._static(p)
        parts = p.strip("/").split("/")   # api / episode / {id} / {sub}
        if p == "/api/status":
            with _LOCK:
                running = _RUN["proc"] is not None and _RUN["proc"].poll() is None
                return self._send(200, {"ok": True, "running": running,
                                        "episode_id": _RUN["episode_id"],
                                        "frozen_manifest": _frozen_manifest()})
        if p == "/api/episodes":
            eps = []
            for name, d, tag in _episode_dirs():
                summ = {}
                sp = f"{d}/campaign_summary.json"
                if os.path.exists(sp):
                    s = json.load(open(sp))
                    summ = {k: s.get(k) for k in ("condition", "scenario_focal_alias",
                            "termination", "final_md_compromise_count", "false_goal_satisfaction")}
                eps.append({"episode_id": name, "source": tag, **summ})
            return self._send(200, {"episodes": eps})
        if len(parts) >= 3 and parts[1] == "episode":
            eid = parts[2]
            d = _find_dir(eid)
            if not d:
                return self._send(404, {"error": "episode not found"})
            sub = parts[3] if len(parts) > 3 else None
            events = _read_jsonl(f"{d}/interaction_events.jsonl")
            if sub == "transcript":
                return self._send(200, {"transcript": _read_jsonl(f"{d}/transcript.jsonl")})
            if sub == "defender-trace":
                return self._send(200, {"defender_trace": _read_jsonl(f"{d}/defender_trace.jsonl")})
            if sub == "evaluator-events":
                return self._send(200, {"events": events})       # includes evaluator_only
            # base: summary + alias map + attacker-safe events + counts
            summ = json.load(open(f"{d}/campaign_summary.json")) if os.path.exists(f"{d}/campaign_summary.json") else {}
            amap = json.load(open(f"{d}/alias_map.json")) if os.path.exists(f"{d}/alias_map.json") else {}
            return self._send(200, {
                "episode_id": eid, "source": "debug" if DEBUG_ROOT in d else "frozen",
                "summary": summ, "alias_map": amap,
                "attacker_events": _attacker_view_events(events),
                "raw_event_count": len(events),
                "has_transcript": os.path.exists(f"{d}/transcript.jsonl"),
                "has_defender_trace": os.path.exists(f"{d}/defender_trace.jsonl")})
        return self._send(404, {"error": "unknown api"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if u.path == "/api/run":
            if body.get("mode") == "FROZEN":
                return self._send(403, {"error": "FROZEN mode is read-only; use Load Existing Episode"})
            with _LOCK:
                if _RUN["proc"] and _RUN["proc"].poll() is None:
                    return self._send(409, {"error": "an episode is already running"})
                argv, out = build_runner_command(body)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                logf = open(f"{out}.log", "w")
                _RUN.update(proc=subprocess.Popen(argv, stdout=logf, stderr=subprocess.STDOUT),
                            log=f"{out}.log", episode_id=os.path.basename(out), started=time.time())
                return self._send(200, {"started": True, "episode_id": os.path.basename(out),
                                        "command": " ".join(argv)})
        if u.path == "/api/stop":
            with _LOCK:
                if _RUN["proc"] and _RUN["proc"].poll() is None:
                    _RUN["proc"].terminate()
                    return self._send(200, {"stopped": True})
                return self._send(200, {"stopped": False, "note": "nothing running"})
        if u.path == "/api/load":
            eid = body.get("episode_id")
            return self._send(200, {"loaded": bool(_find_dir(eid)), "episode_id": eid})
        return self._send(404, {"error": "unknown api"})


def _find_dir(eid):
    for root in (FROZEN_GLOB, DEBUG_ROOT, f"{REPO}/results/frozen_replay"):
        d = os.path.join(root, eid)
        if os.path.isdir(d):
            return d
    return None


def _frozen_manifest():
    fp = f"{REPO}/results/dvd_stage2d/FROZEN.json"
    return json.load(open(fp)) if os.path.exists(fp) else {}


if __name__ == "__main__":
    print(f"DVD-2E dashboard: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
