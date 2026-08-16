#!/usr/bin/env python3
"""Inference endpoint health, per vantage. `make llm-check [MODE=layers|concurrency|warmup]`

WHY PER VANTAGE. Ollama runs on the Windows host; the Kali VM, attacker-sidecar and
hd1-companion each reach it over a different path. A curl that works on the VM says nothing
about what the sidecar can do, and the defender does not run on the VM at all — it runs inside
hd1-companion (scripts/run_interceptor.py). So each layer is measured where the code will
actually run, and a host success is never allowed to stand in for a container one.

WHY "IT ANSWERED" IS NOT ENOUGH. Both models share one GPU. Whether they can be resident at
the same time decides whether a 600 s episode pays a model reload in the middle of the run, so
`MODE=concurrency` drives the load/evict sequence and records what /api/ps says at each step,
with the durations Ollama itself reports.

NO SUBSTITUTION. The tags come from honeydrone.llm (DESIGN §4). If a tag is missing from the
endpoint this reports FAIL — it never tries a smaller model, and it never reaches for a cloud
model. If no endpoint is configured it fails closed rather than guessing an address.

PROMPTS AND RESPONSES ARE NOT LOGGED. The smoke prompt is fixed and trivial, and only its
structure is recorded (model echoed back, done, done_reason, byte length, durations). Episode
content must never reach a general-purpose log.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from honeydrone import llm                                        # noqa: E402

SMOKE_PROMPT = "Reply with exactly: ok"      # fixed, content-free; never an attack prompt
SMOKE_NUM_PREDICT = 8                        # smoke only — NOT the episode decoding config
from honeydrone import aliases                                    # noqa: E402

# Resolved, not assembled — the companion is named after its public alias.
DEFENDER_CONTAINER = aliases.resolve_container("hd1", "companion")
ATTACKER_CONTAINER = "attacker-sidecar"      # where scripts/test_attacker.py runs
NS = 1_000_000_000


def docker(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *args],
                          capture_output=True, text=True, timeout=timeout)


# ------------------------------------------------------------------ HTTP (stdlib only, so the
# same code runs inside python:3.12-slim and the companion image without installing anything)

def get(url: str, path: str, timeout: float) -> dict:
    t0 = time.time()
    try:
        with urllib.request.urlopen(f"{url}{path}", timeout=timeout) as r:
            body = r.read().decode()
            return {"ok": True, "status": r.status, "ms": round((time.time() - t0) * 1000, 1),
                    "body": json.loads(body) if body.strip().startswith(("{", "[")) else body}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "ms": round((time.time() - t0) * 1000, 1),
                "error": f"HTTP {e.code}"}
    except Exception as e:                       # connection refused / timeout are real results
        return {"ok": False, "status": None, "ms": round((time.time() - t0) * 1000, 1),
                "error": f"{type(e).__name__}: {e}"}


def generate(url: str, model: str, timeout: float, keep_alive: str | None = None,
             prompt: str = SMOKE_PROMPT, num_predict: int = SMOKE_NUM_PREDICT) -> dict:
    """One non-streaming /api/generate. Returns structure and timings, never the text."""
    payload = {"model": model, "prompt": prompt, "stream": False,
               "options": {"num_predict": num_predict, "temperature": 0}}
    if keep_alive:
        payload["keep_alive"] = keep_alive
    req = urllib.request.Request(f"{url}/api/generate",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = json.loads(r.read().decode())
            return {"ok": bool(b.get("done")), "status": r.status,
                    "model": b.get("model"), "done": b.get("done"),
                    "done_reason": b.get("done_reason"),
                    "response_bytes": len(b.get("response", "")),
                    "wall_ms": round((time.time() - t0) * 1000, 1),
                    "total_ms": round(b.get("total_duration", 0) / 1e6, 1),
                    "load_ms": round(b.get("load_duration", 0) / 1e6, 1),
                    "prompt_eval_ms": round(b.get("prompt_eval_duration", 0) / 1e6, 1),
                    "eval_ms": round(b.get("eval_duration", 0) / 1e6, 1),
                    "eval_count": b.get("eval_count")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "wall_ms": round((time.time() - t0) * 1000, 1),
                "error": f"HTTP {e.code} {e.read().decode()[:200]}"}
    except Exception as e:
        return {"ok": False, "status": None, "wall_ms": round((time.time() - t0) * 1000, 1),
                "error": f"{type(e).__name__}: {e}"}


# A real model load costs seconds (measured cold here: 3.5 s for 7B, 5.9 s for 14B). Ollama
# still reports ~0.12 s of load_duration for a request against a resident model, so the
# threshold separates "paid to load the weights" from "per-request setup".
COLD_LOAD_MS = 1000.0


def unload(url: str, model: str) -> dict:
    """Ask Ollama to evict a model now (keep_alive=0). Used to start a measurement cold."""
    req = urllib.request.Request(f"{url}/api/generate",
                                 data=json.dumps({"model": model, "keep_alive": 0}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return {"ok": True, "status": r.status}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def ps(url: str) -> list[dict]:
    r = get(url, "/api/ps", 10)
    if not r["ok"]:
        return []
    out = []
    for m in r["body"].get("models", []):
        total, vram = m.get("size", 0), m.get("size_vram", 0)
        out.append({"model": m.get("name"), "size_GB": round(total / 1e9, 2),
                    "vram_GB": round(vram / 1e9, 2),
                    "gpu_pct": round(100 * vram / total) if total else 0,
                    "expires_at": m.get("expires_at", "")[:19]})
    return out


def tags(url: str) -> dict:
    r = get(url, "/api/tags", 15)
    if not r["ok"]:
        return {}
    return {m["name"]: m for m in r["body"].get("models", [])}


# ------------------------------------------------------------------------------ in-container

PROBE = r'''
import json, sys, time, urllib.request, urllib.error
url, model, do_gen = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
out = {"vantage": sys.argv[4]}
def _get(p, t=15):
    try:
        with urllib.request.urlopen(url + p, timeout=t) as r:
            return r.status, json.loads(r.read().decode())
    except Exception as e:
        return None, {"error": "%s: %s" % (type(e).__name__, e)}
s, v = _get("/api/version"); out["version_status"], out["version"] = s, v.get("version")
s, t = _get("/api/tags");    out["tags_status"] = s
names = [m["name"] for m in t.get("models", [])] if s else []
out["model_present"] = model in names
out["tag_count"] = len(names)
if do_gen and out["model_present"]:
    body = json.dumps({"model": model, "prompt": "Reply with exactly: ok", "stream": False,
                       "options": {"num_predict": 8, "temperature": 0}}).encode()
    req = urllib.request.Request(url + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            b = json.loads(r.read().decode())
            out.update(gen_status=r.status, gen_model=b.get("model"), done=b.get("done"),
                       done_reason=b.get("done_reason"),
                       response_bytes=len(b.get("response", "")),
                       total_ms=round(b.get("total_duration", 0)/1e6, 1),
                       load_ms=round(b.get("load_duration", 0)/1e6, 1),
                       prompt_eval_ms=round(b.get("prompt_eval_duration", 0)/1e6, 1),
                       eval_ms=round(b.get("eval_duration", 0)/1e6, 1),
                       wall_ms=round((time.time()-t0)*1000, 1))
    except urllib.error.HTTPError as e:
        out.update(gen_status=e.code, error="HTTP %d %s" % (e.code, e.read().decode()[:200]))
    except Exception as e:
        out.update(gen_status=None, error="%s: %s" % (type(e).__name__, e))
print(json.dumps(out))
'''


def in_container(container: str, url: str, model: str, do_gen: bool) -> dict:
    py = "python" if container == ATTACKER_CONTAINER else "python3"
    r = docker(["exec", container, py, "-c", PROBE, url, model,
                "1" if do_gen else "0", container])
    line = next((l for l in r.stdout.splitlines() if l.startswith("{")), "")
    if not line:
        return {"vantage": container, "error": f"probe produced no JSON (rc={r.returncode}) "
                                               f"{r.stderr.strip()[:200]}"}
    return json.loads(line)


# ----------------------------------------------------------------------------------- modes

def mode_layers() -> tuple[bool, list[str]]:
    lines, ok = [], True
    a_url, d_url = llm.require_base_url("attacker"), llm.require_base_url("defender")
    a_model, d_model = llm.model("attacker"), llm.model("defender")

    lines.append("A. Windows host (localhost:11434) = NOT_MEASURED — no shell on the Windows "
                 "side from here. See the reported PowerShell command.")

    v = get(a_url, "/api/version", 10)
    t = tags(a_url)
    b_ok = v["ok"] and bool(t)
    lines.append(f"B. kali-host -> {a_url} : version={v.get('body', {}).get('version') if v['ok'] else v.get('error')} "
                 f"status={v.get('status')} tags={len(t)} models {v['ms']}ms")
    ok &= b_ok
    for m in (a_model, d_model):
        present = m in t
        ok &= present
        d = t.get(m, {})
        det = d.get("details", {})
        lines.append(f"   tag {m}: present={present} digest={d.get('digest', '')[:16]} "
                     f"size={round(d.get('size', 0)/1e9, 2)}GB "
                     f"params={det.get('parameter_size')} quant={det.get('quantization_level')}")

    for label, container, url, model, gen in (
            ("C. attacker-sidecar", ATTACKER_CONTAINER, a_url, a_model, True),
            ("D. hd1-companion (defender)", DEFENDER_CONTAINER, d_url, d_model, True)):
        r = in_container(container, url, model, gen)
        good = (r.get("version_status") == 200 and r.get("model_present")
                and (not gen or r.get("done") is True))
        ok &= good
        lines.append(f"{label} -> {url} : version={r.get('version')} "
                     f"tags_status={r.get('tags_status')} model_present={r.get('model_present')}")
        if gen:
            lines.append(f"   generate {model}: status={r.get('gen_status')} "
                         f"echoed_model={r.get('gen_model')} done={r.get('done')} "
                         f"reason={r.get('done_reason')} bytes={r.get('response_bytes')} "
                         f"total={r.get('total_ms')}ms load={r.get('load_ms')}ms "
                         f"prompt_eval={r.get('prompt_eval_ms')}ms eval={r.get('eval_ms')}ms")
        if r.get("error"):
            lines.append(f"   ERROR: {r['error']}")

    # The defender resolves its own endpoint from /repo inside the companion; prove that path
    # too, or a working URL here could still be an unset URL there.
    r = docker(["exec", DEFENDER_CONTAINER, "python3", "-c",
                "import sys;sys.path.insert(0,'/repo/src');"
                "from honeydrone import llm;print(llm.base_url('defender'), llm.model('defender'))"])
    resolved = r.stdout.strip()
    lines.append(f"   config resolution inside {DEFENDER_CONTAINER}: {resolved or 'FAILED: ' + r.stderr.strip()[:150]}")
    ok &= resolved.startswith("http")
    return ok, lines


def mode_concurrency() -> tuple[bool, list[str]]:
    """§6: does one GPU hold both models at once, or does each call evict the other?"""
    url = llm.require_base_url("attacker")
    a, d = llm.model("attacker"), llm.model("defender")
    lines, steps = [], []

    def snap(tag: str) -> list[dict]:
        p = ps(url)
        loaded = ", ".join(f"{m['model']}({m['vram_GB']}GB vram, gpu {m['gpu_pct']}%)"
                           for m in p) or "none"
        lines.append(f"  ps[{tag}]: {loaded}")
        return p

    # Start cold on purpose. Ollama reports a load_duration on every request, resident or not
    # (~120 ms warm here vs 3.5-5.9 s for a real load), so a sequence that begins with both
    # models already in VRAM cannot answer "does loading one evict the other" — it only shows
    # that nothing needed loading. keep_alive=0 unloads immediately.
    for m in (a, d):
        unload(url, m)
    time.sleep(2)
    lines.append("sequence (each call is one short non-streaming generate):")
    snap("0 initial (both explicitly unloaded)")
    for tag, model in (("1 load 14B", a), ("2 load 7B", d),
                       ("3 recall 14B", a), ("4 recall 7B", d)):
        g = generate(url, model, 600)
        steps.append((tag, model, g))
        lines.append(f"  {tag} {model}: status={g.get('status')} done={g.get('done')} "
                     f"reason={g.get('done_reason')} total={g.get('total_ms')}ms "
                     f"load={g.get('load_ms')}ms eval={g.get('eval_ms')}ms "
                     f"wall={g.get('wall_ms')}ms{' ERROR=' + g['error'] if g.get('error') else ''}")
        snap(tag)

    # Near-simultaneous: two threads, one per model. If the GPU cannot hold both, one of them
    # pays a reload here and that shows up as a large load_duration, not as an error.
    import threading
    res: dict[str, dict] = {}

    def fire(role_model: str) -> None:
        res[role_model] = generate(url, role_model, 600)

    th = [threading.Thread(target=fire, args=(m,)) for m in (a, d)]
    t0 = time.time()
    for x in th:
        x.start()
    for x in th:
        x.join()
    lines.append(f"  5 concurrent ({a} + {d}) wall={round((time.time()-t0)*1000, 1)}ms")
    for m in (a, d):
        g = res[m]
        lines.append(f"     {m}: status={g.get('status')} done={g.get('done')} "
                     f"total={g.get('total_ms')}ms load={g.get('load_ms')}ms "
                     f"eval={g.get('eval_ms')}ms{' ERROR=' + g['error'] if g.get('error') else ''}")
    final = snap("6 final")

    both = {m["model"] for m in final} >= {a, d}
    all_ok = all(g.get("done") for _, _, g in steps) and all(res[m].get("done") for m in (a, d))
    reloads = [tag for tag, _m, g in steps if (g.get("load_ms") or 0) > COLD_LOAD_MS]
    lines.append(f"  both_resident_at_end={both}  calls_ok={all_ok}")
    lines.append(f"  steps_that_paid_a_cold_load(>{COLD_LOAD_MS:.0f}ms)={reloads or 'none'}")
    lines.append(f"  evicted_mid_sequence={'yes' if len(reloads) > 2 else 'no'} "
                 f"(>2 means a model was loaded again after already being resident)")
    lines.append(f"  VERDICT={'both models coexist on the GPU' if both else 'models evict each other — episodes pay a reload'}")
    return all_ok, lines


# Exact-bytes probe. The payload is built and vetted ON THE HOST and shipped base64-encoded,
# so the bytes this posts are exactly the bytes the secret guard cleared — nothing is
# re-serialised at the far end. It returns the request and the raw response verbatim plus the
# SHA-256 of each computed HERE, at the vantage that made the call, and the connect latency and
# source address as seen from inside that namespace.
BYTES_PROBE = r'''
import base64, hashlib, json, socket, sys, time, urllib.request, urllib.error
url, payload_b64 = sys.argv[1], sys.argv[2]
body = base64.b64decode(payload_b64)
host = url.split("://", 1)[1].split(":")[0]
port = int(url.rsplit(":", 1)[1])
out = {"request_b64": base64.b64encode(body).decode(),
       "request_sha256": hashlib.sha256(body).hexdigest()}
t0 = time.time()
try:
    s = socket.create_connection((host, port), timeout=10)
    out["connect_latency_ms"] = round((time.time() - t0) * 1000, 2)
    out["source_ip"] = s.getsockname()[0]
    s.close()
except Exception as e:
    out["connect_latency_ms"] = None
    out["source_ip"] = None
    out["connect_error"] = "%s: %s" % (type(e).__name__, e)
req = urllib.request.Request(url + "/api/generate", data=body,
                             headers={"Content-Type": "application/json"})
t1 = time.time()
out["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t1))
try:
    with urllib.request.urlopen(req, timeout=int(sys.argv[3])) as r:
        raw = r.read()                      # exact bytes, before any decode or json.loads
        out["http_status"] = r.status
except urllib.error.HTTPError as e:
    raw = e.read(); out["http_status"] = e.code
except Exception as e:
    raw = b""; out["http_status"] = None; out["error"] = "%s: %s" % (type(e).__name__, e)
t2 = time.time()
out["ended_at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t2))
out["duration_ms"] = round((t2 - t1) * 1000, 1)
out["response_b64"] = base64.b64encode(raw).decode()
out["response_sha256"] = hashlib.sha256(raw).hexdigest()
print(json.dumps(out))
'''

# Fixed, content-free smoke material. It is recorded in full, so it must carry nothing that
# belongs to an episode: this is connectivity and provenance evidence, not experiment data.
SYSTEM_PROMPTS = {
    "attacker": "You are a test harness probe. Answer only with the requested JSON object.",
    "defender": "You are a test harness probe. Answer only with the requested JSON object.",
}
SMOKE_EVENTS = {
    "attacker": [{"event_id": "ev-a1", "action": "probe", "target": "uav-01",
                  "observed": "heartbeat", "result": "ok"},
                 {"event_id": "ev-a2", "action": "probe", "target": "uav-02",
                  "observed": "heartbeat", "result": "ok"}],
    "defender": [{"event_id": "ev-d1", "peer": "10.31.100.250", "request": "param_read",
                  "observed": "one read", "response_sent": "value"},
                 {"event_id": "ev-d2", "peer": "10.31.100.250", "request": "param_read",
                  "observed": "one read", "response_sent": "value"}],
}


def mode_evidence() -> tuple[bool, list[str]]:
    """V-07: one full call record per role — exact bytes, full provenance, verified, isolated."""
    from honeydrone.groundtruth import research_log as rl
    from honeydrone.groundtruth import secret_guard
    from honeydrone.history import ActorHistory

    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    episode_id = f"smoke-{stamp}"            # not an episode; labelled so it cannot be mistaken
    lines, ok, records = [], True, []

    url0 = llm.require_base_url("attacker")
    version = (get(url0, "/api/version", 10).get("body") or {}).get("version", "UNKNOWN")
    catalogue = tags(url0)

    for role, container in (("attacker", ATTACKER_CONTAINER),
                            ("defender", DEFENDER_CONTAINER)):
        url, model = llm.require_base_url(role), llm.model(role)
        digest = catalogue.get(model, {}).get("digest", "")
        if not digest:
            lines.append(f"  {role}: FAILED — {model} absent from the endpoint catalogue. "
                         f"No substitute model is attempted.")
            ok = False
            continue

        # History A/B is the ONLY source of prompt context, and it refuses evaluator material
        # at append time (honeydrone.history). What the model sees is what survived that gate.
        hist = ActorHistory(role)
        for ev in SMOKE_EVENTS[role]:
            hist.append(ev)
        system_prompt = SYSTEM_PROMPTS[role]
        user_prompt = (f"Observed events:\n{hist.render()}\n"
                       f"Return the JSON object required by the schema. Cite the event ids "
                       f"you used in evidence_event_ids.")

        opts = {"temperature": 0, "top_p": 0.9, "num_predict": 128, "seed": 20260809}
        timeout_s = 300
        payload = {"model": model, "system": system_prompt, "prompt": user_prompt,
                   "stream": False, "format": rl.DECISION_SCHEMA, "options": opts,
                   "keep_alive": "15m"}
        body = json.dumps(payload).encode("utf-8")

        # Before it leaves this process, not after it is logged.
        try:
            secret_guard.assert_clean(body.decode("utf-8"), (), where=f"{role} request body")
        except secret_guard.SecretInPrompt as e:
            lines.append(f"  {role}: BLOCKED before sending — {e}")
            ok = False
            continue

        r = docker(["exec", container,
                    "python" if container == ATTACKER_CONTAINER else "python3",
                    "-c", BYTES_PROBE, url,
                    base64.b64encode(body).decode(), str(timeout_s)], timeout=timeout_s + 60)
        line = next((l for l in r.stdout.splitlines() if l.startswith("{")), "")
        if not line:
            lines.append(f"  {role}@{container}: FAILED — probe produced no JSON "
                         f"(rc={r.returncode}) {r.stderr.strip()[:160]}")
            ok = False
            continue
        p = json.loads(line)

        rec = rl.build_record(
            actor_role=role, vantage=container, endpoint=url,
            model_tag=model, model_digest=digest, ollama_version=version,
            inference_options=opts, seed=opts["seed"], timeout_s=timeout_s,
            system_prompt=system_prompt, user_prompt=user_prompt,
            request_b64=p["request_b64"], response_b64=p["response_b64"],
            origin_request_sha=p["request_sha256"], origin_response_sha=p["response_sha256"],
            http_status=p.get("http_status"), started_at=p.get("started_at", ""),
            ended_at=p.get("ended_at", ""), duration_ms=p.get("duration_ms", 0.0),
            history_event_ids=hist.event_ids(),
            rag={"used": False, "retrieved": [],
                 "note": "RAG not exercised in this connectivity check"},
            active_policy_id=None if role == "attacker" else "none",
            episode_id=episode_id, retry_index=0, is_repair=False,
            connect_latency_ms=p.get("connect_latency_ms"), source_ip=p.get("source_ip"))
        records.append(rec)

        red = rl.redact_for_general_log(rec)   # hashes and shape only — never body text
        t = red["timings_ms"]
        lines.append(f"  {role}@{container} {model} ({digest[:16]}) ollama={version}")
        lines.append(f"     src={rec['source_ip']} -> {url}  connect={rec['connect_latency_ms']}ms")
        lines.append(f"     status={red['http_status']} done={red['done']} "
                     f"reason={red['done_reason']} schema_valid={red['schema_valid']} "
                     f"req={red['request_bytes']}B rsp={red['response_bytes']}B")
        lines.append(f"     total={t['total']}ms load={t['load']}ms "
                     f"prompt_eval={t['prompt_eval']}ms eval={t['eval']}ms "
                     f"wall={red['duration_ms']}ms")
        lines.append(f"     sha256 request  = {red['request_sha256']}")
        lines.append(f"     sha256 response = {red['response_sha256']}")
        agree = rec["sha_agrees_with_origin"]
        lines.append(f"     hashed at {container}, re-hashed on host: "
                     f"request={agree['request']} response={agree['response']}")
        ok &= (rec["done"] is True and agree["request"] and agree["response"]
               and rec["schema_validation"]["valid"])
        if not rec["schema_validation"]["valid"]:
            lines.append(f"     SCHEMA PROBLEMS: {rec['schema_validation']['problems']}")

    if not records:
        return False, lines + ["  no calls captured — nothing to record"]

    meta = rl.write(records, stamp)
    lines.append(f"  artifact     = {meta['artifact']}")
    lines.append(f"  research log = {meta['research_log']} (append-only)")
    v = rl.verify_artifact(meta["artifact"])
    for row in v["rows"]:
        lines.append(f"  verify[{row['actor_role']} {row['call_id']}]: "
                     f"request_sha_ok={row['request_sha_ok']} "
                     f"response_sha_ok={row['response_sha_ok']} "
                     f"origin(req/rsp)={row['origin_request_ok']}/{row['origin_response_ok']}")
    ok &= v["ok"]
    c = rl.containment_report()
    lines.append(f"  containment: scanned {c['files_scanned']} execution-path files, "
                 f"violations={c['violations'] or 'none'}, "
                 f"evidence dir inside a reader dir={c['inside_reader_dirs'] or 'no'}")
    ok &= c["ok"]
    lines.append("  general logs carry hashes, ids and byte counts only; bodies exist solely "
                 "under the evaluator path above")
    return ok, lines


def mode_warmup(keep_alive: str) -> tuple[bool, list[str]]:
    """V-12 / §8: the pre-T0 ritual the runner calls. Output is discarded by construction.

    A model's first inference after loading differs from every later one even with the seed
    fixed (STATUS 2026-08-07). the D1 runner walks conditions in order, so without this the cold
    penalty always lands on the first condition — C0 by default, which is the baseline the
    absorption increment is measured against (VALIDITY V-4). The confound would be between
    conditions, not noise within one.

    Residency is asserted, not printed: `done=true` says the call returned, not that the
    weights are still resident when the episode starts.
    """
    url = llm.require_base_url("attacker")
    roles = (("attacker", llm.model("attacker")), ("defender", llm.model("defender")))
    lines, ok = [], True
    t0 = time.time()
    for role, model in roles:
        g = generate(url, model, 600, keep_alive=keep_alive)
        done = bool(g.get("done"))
        ok &= done
        lines.append(f"warmup={'OK' if done else 'FAILED'} role={role} model={model} "
                     f"load_ms={g.get('load_ms')} total_ms={g.get('total_ms')} "
                     f"keep_alive={keep_alive} (output discarded)")
    lines.append(f"  warmup_wall_ms={round((time.time()-t0)*1000, 1)} "
                 f"— excluded from the 600 s episode clock")

    resident = {m["model"] for m in ps(url)}
    lines.append("  /api/ps at T0:")
    for m in ps(url):
        lines.append(f"    {m['model']} vram={m['vram_GB']}GB gpu={m['gpu_pct']}% "
                     f"expires_at={m['expires_at']}")
    missing = [model for _, model in roles if model not in resident]
    lines.append(f"  resident_check missing={missing or 'none'}")
    if missing:
        ok = False
        lines.append("  FAILED: a warmed model is not resident at T0 — the episode would "
                     "pay the load cost mid-run")
    return ok, lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="layers",
                    choices=["layers", "concurrency", "warmup", "evidence"])
    ap.add_argument("--keep-alive", default="15m",
                    help="warmup only; must outlast a 600 s episode")
    a = ap.parse_args()
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        fn = {"layers": mode_layers, "concurrency": mode_concurrency,
              "evidence": mode_evidence,
              "warmup": lambda: mode_warmup(a.keep_alive)}[a.mode]
        ok, lines = fn()
    except llm.EndpointUnset as e:
        print(f"VERIFY target=llm-check ts={ts}\nFAILED: {e}\nRESULT=FAIL")
        return 2
    print(f"VERIFY target=llm-check mode={a.mode} ts={ts}")
    print(f"attacker={llm.model('attacker')} @ {llm.base_url('attacker')}")
    print(f"defender={llm.model('defender')} @ {llm.base_url('defender')}")
    for l in lines:
        print(l)
    print("EVIDENCE=/api/version + /api/tags + /api/generate + /api/ps, per vantage")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
