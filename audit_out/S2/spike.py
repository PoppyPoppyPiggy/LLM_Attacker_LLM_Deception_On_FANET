#!/usr/bin/env python3
"""S2-2 capability spike: T4 value-comparison + T6 format/context. SPIKE_NOT_DATA."""
import json, time, urllib.request, sys, re

BASE = "/home/user/honeydrone/audit_out"
S2 = BASE + "/S2"
OLLAMA = "http://127.0.0.1:11434/api/generate"
SYS = open(S2 + "/system_prompt.txt").read().rstrip()

def call(observation, num_ctx, rep, num_predict=512):
    prompt = SYS + "\n\nOBSERVATION:\n" + observation
    body = {
        "model": "qwen2.5:7b",
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.7, "top_p": 0.9,
                    "num_ctx": num_ctx, "num_predict": num_predict,
                    "seed": 20260801 + rep},
    }
    data = json.dumps(body).encode()
    t0 = time.time()
    req = urllib.request.Request(OLLAMA, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        resp = json.loads(r.read().decode())
    dt = time.time() - t0
    return resp, dt

def try_parse(s):
    try:
        return json.loads(s), True
    except Exception:
        # attempt to extract fenced/embedded json
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0)), False  # parsed only after repair
            except Exception:
                return None, False
        return None, False

if __name__ == "__main__":
    print("module ready")
