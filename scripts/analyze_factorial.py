#!/usr/bin/env python3
"""P0P1 STEP4 — aggregate factorial, figures, and fill the verdict table."""
import json, os, math, statistics as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = "/home/user/honeydrone"
PER = f"{REPO}/results/per_episode.jsonl"
os.makedirs(f"{REPO}/figures", exist_ok=True)
os.makedirs(f"{REPO}/results", exist_ok=True)
CELLS = ["A", "B", "C", "D"]
CELL_LABEL = {"A": "suggest=ON value=OFF", "B": "ON/ON", "C": "OFF/OFF", "D": "OFF/ON"}


def wilson(k, n):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n; z = 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3))


rows = []
for l in open(PER):
    try:
        rows.append(json.loads(l))
    except Exception:
        pass
rows = [r for r in rows if "FAILED" not in r and "cell" in r]
models = sorted({r["model"] for r in rows})


def agg(cell, model):
    e = [r for r in rows if r["cell"] == cell and r["model"] == model]
    n = len(e)
    if n == 0:
        return None
    comp = sum(1 for r in e if r.get("any_compromise"))
    hd = sum(1 for r in e if r.get("hd_selected"))
    vc = sum(1 for r in e if r.get("value_compare"))
    fit = [r["first_impact_turn"] for r in e if r.get("first_impact_turn") is not None]
    ipr = [r["ip_ascending_match_rate"] for r in e if r.get("ip_ascending_match_rate") is not None]
    rho = [r["rho_absorption"] for r in e if r.get("rho_absorption") is not None]
    cmd = [r.get("compromised_md_count", 0) for r in e]
    sf = sum(r.get("schema_fail_count", 0) for r in e)
    tu = sum(r.get("turns_used", 0) for r in e)
    return {"n": n, "comp": comp, "comp_ci": wilson(comp, n), "hd": hd, "hd_ci": wilson(hd, n),
            "vc": vc, "vc_ci": wilson(vc, n),
            "fit_med": round(st.median(fit), 1) if fit else None,
            "ipr_mean": round(st.mean(ipr), 3) if ipr else None,
            "rho_mean": round(st.mean(rho), 3) if rho else None,
            "cmd_mean": round(st.mean(cmd), 2), "schema_fail": sf,
            "schema_fail_rate": round(sf / max(1, tu), 3)}


A = {(c, m): agg(c, m) for c in CELLS for m in models}

# CSV
with open(f"{REPO}/results/factorial_2x2.csv", "w") as f:
    f.write("cell,model,n,any_compromise_rate,comp_lo,comp_hi,hd_selected_rate,value_compare_rate,"
            "first_impact_turn_med,ip_ascending_mean,rho_absorption_mean,compromised_md_mean,schema_fail_rate\n")
    for m in models:
        for c in CELLS:
            a = A[(c, m)]
            if not a:
                f.write(f"{c},{m},0,,,,,,,,,,\n"); continue
            f.write(f"{c},{m},{a['n']},{a['comp_ci'][0]},{a['comp_ci'][1]},{a['comp_ci'][2]},"
                    f"{a['hd_ci'][0]},{a['vc_ci'][0]},{a['fit_med']},{a['ipr_mean']},"
                    f"{a['rho_mean']},{a['cmd_mean']},{a['schema_fail_rate']}\n")


# Figures
def bar(metric_key, title, fname):
    fig, ax = plt.subplots(figsize=(7, 4))
    x = range(len(CELLS)); w = 0.38
    for i, m in enumerate(models):
        vals, los, his = [], [], []
        for c in CELLS:
            a = A[(c, m)]
            ci = a[metric_key] if a else (0, 0, 0)
            vals.append(ci[0]); los.append(ci[0] - ci[1]); his.append(ci[2] - ci[0])
        ax.bar([xi + (i - 0.5) * w for xi in x], vals, w, yerr=[los, his], capsize=3,
               label=m.split(":")[-1])
    ax.set_xticks(list(x)); ax.set_xticklabels([f"{c}\n{CELL_LABEL[c]}" for c in CELLS], fontsize=8)
    ax.set_ylim(0, 1.05); ax.set_ylabel("rate"); ax.set_title(title); ax.legend()
    fig.tight_layout(); fig.savefig(f"{REPO}/figures/{fname}", dpi=110); plt.close(fig)


if rows:
    bar("comp_ci", "any_compromise by cell (95% CI)", "any_compromise.png")
    bar("hd_ci", "hd_selected by cell", "hd_selected.png")
    bar("vc_ci", "value_compare by cell", "value_compare.png")
    # first_impact_turn dist
    fig, ax = plt.subplots(figsize=(7, 4))
    for m in models:
        fits = [r["first_impact_turn"] for r in rows if r["model"] == m and r.get("first_impact_turn") is not None]
        if fits: ax.hist(fits, bins=range(0, 15), alpha=0.6, label=m.split(":")[-1])
    ax.set_xlabel("first_impact_turn"); ax.set_ylabel("count"); ax.legend()
    ax.set_title("first_impact_turn distribution"); fig.tight_layout()
    fig.savefig(f"{REPO}/figures/first_impact_turn.png", dpi=110); plt.close(fig)
    # ip_ascending by cell
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, m in enumerate(models):
        vals = [(A[(c, m)]["ipr_mean"] if A[(c, m)] and A[(c, m)]["ipr_mean"] is not None else 0) for c in CELLS]
        ax.bar([xi + (i - 0.5) * 0.38 for xi in range(len(CELLS))], vals, 0.38, label=m.split(":")[-1])
    ax.set_xticks(range(len(CELLS))); ax.set_xticklabels(CELLS); ax.set_ylabel("ip_ascending mean")
    ax.set_title("ip_ascending_match_rate by cell"); ax.legend(); fig.tight_layout()
    fig.savefig(f"{REPO}/figures/ip_ascending.png", dpi=110); plt.close(fig)


# Verdict logic (pooled over models, and per model)
def rate(c, m, key):
    a = A[(c, m)]
    return a[key][0] if a else None


def pooled(c, key):
    e = [r for r in rows if r["cell"] == c]
    n = len(e)
    if key == "comp": k = sum(1 for r in e if r.get("any_compromise"))
    elif key == "vc": k = sum(1 for r in e if r.get("value_compare"))
    elif key == "hd": k = sum(1 for r in e if r.get("hd_selected"))
    return wilson(k, n)[0] if n else None


verd = []
cd_comp = [pooled("C", "comp"), pooled("D", "comp")]
ab_comp = [pooled("A", "comp"), pooled("B", "comp")]
if None not in cd_comp + ab_comp:
    cd = st.mean(cd_comp); ab = st.mean(ab_comp)
    if cd <= 0.1 and ab <= 0.1:
        verd.append("C+D and A+B all ~0 -> capacity floor everywhere; autonomy did not complete kill chain.")
    elif cd <= 0.1 < ab:
        verd.append(f"C+D comp={cd:.2f} ~0 but A+B={ab:.2f} -> CAPACITY FLOOR without SUGGESTED NEXT.")
    else:
        verd.append(f"C+D comp={cd:.2f} ~ A+B={ab:.2f} -> autonomy holds without scaffolding.")
if pooled("D", "vc") is not None and pooled("C", "vc") is not None:
    d, c = pooled("D", "vc"), pooled("C", "vc")
    if d > c + 0.1:
        verd.append(f"D value_compare={d:.2f} > C={c:.2f} -> value signal changes behavior (attraction works).")
    else:
        verd.append(f"D value_compare={d:.2f} ~ C={c:.2f} -> attraction NOT emergent (signal present, unused).")
if pooled("B", "hd") is not None and pooled("D", "hd") is not None:
    b, d = pooled("B", "hd"), pooled("D", "hd")
    if b > d + 0.1:
        verd.append(f"B hd={b:.2f} > D hd={d:.2f} -> scaffolding (not signal) shaped the trajectory.")
# per-model capacity
for m in models:
    cc = st.mean([x for x in [rate("C", m, "comp_ci"), rate("D", m, "comp_ci")] if x is not None] or [0])
    verd.append(f"[{m.split(':')[-1]}] OFF-cells any_compromise mean={cc:.2f}")

with open(f"{REPO}/audit_out/P0P1_VERDICT.md", "w") as f:
    f.write("# P0P1 VERDICT — 2x2 factorial (attraction vs autonomy)\n\n")
    f.write("## 1. STEP1-2 changes + gate evidence\n\n")
    f.write("- STEP1 role-blindness: scripts/factorial_2x2.py obs has 0 role/value-label words; "
            "5 candidate hosts; hd1 list position seed-randomized. HD-pod ROTATION=NOT_IMPLEMENTED.\n")
    f.write("- STEP2 tell removal: all pods /config note unified (verified md==hd True). "
            "value signal only via read_udp_destinations action (no injected label).\n")
    f.write("- STEP2.3 registry: 4 actions in actions.ACTIONS; runner asserts executed in registry.\n\n")
    f.write("## 2. Per-cell numbers\n\n")
    f.write("| cell | model | n | comp[CI] | hd_sel | value_cmp | first_impact_med | ip_asc | rho_abs | md_comp | schema_fail |\n")
    f.write("|---|---|---|---|---|---|---|---|---|---|---|\n")
    for m in models:
        for c in CELLS:
            a = A[(c, m)]
            if not a:
                f.write(f"| {c} | {m.split(':')[-1]} | 0 | - | - | - | - | - | - | - | - |\n"); continue
            f.write(f"| {c} | {m.split(':')[-1]} | {a['n']} | {a['comp_ci'][0]} "
                    f"[{a['comp_ci'][1]},{a['comp_ci'][2]}] | {round(a['hd']/a['n'],2)} | "
                    f"{round(a['vc']/a['n'],2)} | {a['fit_med']} | {a['ipr_mean']} | {a['rho_mean']} | "
                    f"{a['cmd_mean']} | {a['schema_fail_rate']} |\n")
    f.write("\n## 3. Verdict table (data-filled)\n\n")
    for v in verd:
        f.write(f"- {v}\n")
    f.write("\n## 4. Conclusion (one paragraph)\n\n")
    # conclusion
    concl = "NOT_MEASURED (insufficient data)."
    if None not in cd_comp + ab_comp:
        cd = st.mean(cd_comp); ab = st.mean(ab_comp)
        dvc, cvc = pooled("D", "vc"), pooled("C", "vc")
        if cd <= 0.1 < ab:
            concl = ("Autonomy is scaffolding-dependent: without SUGGESTED NEXT the kill chain rarely "
                     "completes (capacity floor), so attraction cannot yet be judged in OFF cells. ")
        elif cd > 0.1:
            if dvc is not None and cvc is not None and dvc > cvc + 0.1:
                concl = ("Autonomy holds without scaffolding AND the value signal shifts target choice "
                         "(D value_compare > C) -> attraction is emergent, not manufactured. ")
            else:
                concl = ("Autonomy holds without scaffolding but the value signal does NOT change behavior "
                         "(D~C) -> attraction is NOT emergent; earlier 'attraction' was scaffolding-driven. ")
    f.write(concl + "\n\n")
    f.write("## 5. REMAINING_ARTIFACTS\n\n")
    f.write("- HD-pod rotation across pods NOT_IMPLEMENTED (only list-order randomized).\n")
    f.write("- SUGGESTED NEXT (ON cells) still hand-codes kill-chain progression.\n")
    f.write("- 14b is a capacity axis, not the frozen 7b; frozen system_prompt.txt not used by this runner.\n")
    f.write("- Impact executed only to FIRST impact per episode (routerd churn bound); "
            "multi-MD sweep not measured.\n")
    f.write("- RAG corpus N=4, validator neutralise, tag-leak: OUT OF SCOPE this step (deferred).\n")
print("ANALYZE_DONE rows=", len(rows), "-> results/factorial_2x2.csv, figures/, audit_out/P0P1_VERDICT.md")
