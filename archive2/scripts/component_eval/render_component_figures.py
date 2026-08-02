#!/usr/bin/env python3
"""Render the four component-level evaluation figures (H1, H2, A1, A2).

Component-level (standalone) results ONLY. These figures must NOT be presented as
closed-loop or FANET-integrated results. The FANET interaction figure (network-condition x
Verified Decoy-Goal reach) is a separate, future figure and is never mixed in.

Fixed metric denominators (spec section 2):
  Response Validity        : all defender attempts
  Grounded Response Rate   : validly-generated defender responses
  Consistency Rate         : responses that had a non-empty history
  Follow-up Enablement Rate: eligible turns (turns that COULD surface a cue)
  Valid Action Rate        : all attacker decisions
  Grounded Follow-up Rate  : decisions that required an artifact/credential id
  Goal Completion Rate     : valid episodes
  Stage Reach Rate         : valid episodes

Usage:
  python scripts/component_eval/render_component_figures.py \
      --honeydrone-csv results/component_eval/honeydrone_component_results.csv \
      --attacker-csv   results/component_eval/attacker_component_results.csv \
      --output-dir     results/component_eval/figures --no-synthetic
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# --- shared style ----------------------------------------------------------
CONDITIONS = ["D0", "D-R", "D-L", "D-LR"]
COND_LABEL = {
    "D0": "D0\nStatic/basic",
    "D-R": "D-R\nRule + retrieval",
    "D-L": "D-L\nLLM + history",
    "D-LR": "D-LR\nLLM + hist + retr",
}
# colour-blind-safe categorical palette (Okabe-Ito subset)
COND_COLOR = {"D0": "#999999", "D-R": "#0072B2", "D-L": "#E69F00", "D-LR": "#009E73"}
METRIC_COLOR = {
    "m1": "#0072B2",
    "m2": "#009E73",
    "m3": "#E69F00",
    "m4": "#CC79A7",
}
SCEN_ORDER = ["Artifact discovery", "Credential reuse", "Protected access"]
STAGE_LABELS = ["Recon /\nStatus", "Artifact\nRead", "Credential\nUse", "Protected\nAccess"]

plt.rcParams.update(
    {
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "-",
        "axes.axisbelow": True,
        "figure.dpi": 110,
    }
)


def _pct(series: pd.Series) -> float:
    """Mean of a 0/1 or boolean series as a percentage; NaN-safe, empty->nan."""
    s = pd.to_numeric(series, errors="coerce").dropna()
    return float(s.mean() * 100.0) if len(s) else float("nan")


def _bar_labels(ax, bars, values, fmt="{:.0f}%"):
    for b, v in zip(bars, values):
        if np.isnan(v):
            continue
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, fmt.format(v), ha="center", va="bottom", fontsize=9)


def _disclaimer(ax, text: str) -> None:
    ax.annotate(text, xy=(0.5, 1.015), xycoords="axes fraction", ha="center", va="bottom",
                fontsize=8.5, style="italic", color="#666666")


def _save(fig, outdir: Path, stem: str) -> None:
    fig.savefig(outdir / f"{stem}.png", dpi=300, bbox_inches="tight")
    fig.savefig(outdir / f"{stem}.pdf", bbox_inches="tight")  # vector
    plt.close(fig)
    print(f"  wrote {stem}.png (300 dpi) + {stem}.pdf (vector)")


def _to_bool(df: pd.DataFrame, col: str) -> pd.Series:
    return df[col].map({True: 1, False: 0, "True": 1, "False": 0, 1: 1, 0: 0})


# --- H1: Honeydrone response quality --------------------------------------
def fig_h1(hd: pd.DataFrame, outdir: Path) -> None:
    metrics = ["Response\nValidity", "Grounded\nResponse", "Consistency", "Follow-up\nEnablement"]
    mkeys = ["m1", "m2", "m3", "m4"]
    per_cond: dict[str, list[float]] = {}
    for cond in CONDITIONS:
        sub = hd[hd["condition"] == cond]
        if sub.empty:
            per_cond[cond] = [float("nan")] * 4
            continue
        validity = _pct(_to_bool(sub, "response_valid"))
        valid_only = sub[_to_bool(sub, "response_valid") == 1]
        grounded = _pct(_to_bool(valid_only, "grounded_response")) if not valid_only.empty else float("nan")
        with_hist = valid_only[valid_only["has_history"] == 1] if "has_history" in valid_only else valid_only
        consistency = 100.0 - _pct(_to_bool(with_hist, "contradiction")) if not with_hist.empty else float("nan")
        eligible = sub[_to_bool(sub, "followup_eligible") == 1]
        followup = _pct(_to_bool(eligible, "followup_enabled")) if not eligible.empty else float("nan")
        per_cond[cond] = [validity, grounded, consistency, followup]

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    x = np.arange(len(metrics))
    width = 0.2
    for i, cond in enumerate(CONDITIONS):
        vals = per_cond[cond]
        bars = ax.bar(x + (i - 1.5) * width, vals, width, label=cond, color=COND_COLOR[cond], edgecolor="white", linewidth=0.5)
        _bar_labels(ax, bars, vals)
    ax.set_xticks(x)
    ax.set_xticklabels(metrics)
    ax.set_ylabel("Episode-level rate (%)")
    ax.set_ylim(0, 108)
    ax.set_title("H1 · Honeydrone component-level response quality", pad=26)
    _disclaimer(ax, "Component-level (standalone) — not a closed-loop / FANET-integrated result")
    ax.legend(title="Defender condition", ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.30), frameon=False)
    _save(fig, outdir, "fig_h1_honeydrone_quality")


# --- H2: quality-cost trade-off -------------------------------------------
def fig_h2(hd: pd.DataFrame, outdir: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.6, 5.6))
    for cond in CONDITIONS:
        sub = hd[hd["condition"] == cond]
        if sub.empty:
            continue
        tokens = pd.to_numeric(sub["input_tokens"], errors="coerce") + pd.to_numeric(sub["output_tokens"], errors="coerce")
        mean_tokens = float(tokens.mean())
        eligible = sub[_to_bool(sub, "followup_eligible") == 1]
        followup = _pct(_to_bool(eligible, "followup_enabled")) if not eligible.empty else 0.0
        ax.scatter(mean_tokens, followup, s=230, color=COND_COLOR[cond], edgecolor="black", linewidth=0.7, zorder=3)
        ax.annotate(cond, (mean_tokens, followup), xytext=(8, 6), textcoords="offset points", fontweight="bold")
    ax.set_xlabel("Mean tokens per response  (input + output)")
    ax.set_ylabel("Follow-up enablement rate (%)")
    ax.set_ylim(-5, 105)
    ax.set_title("H2 · Honeydrone quality–cost trade-off", pad=26)
    ax.margins(x=0.15)
    _disclaimer(ax, "Upper-left = high engagement at low inference cost.  Component-level (standalone).")
    _save(fig, outdir, "fig_h2_honeydrone_efficiency")


# --- A1: attacker decision quality ----------------------------------------
def fig_a1(atk: pd.DataFrame, outdir: Path) -> None:
    valid_dec = atk[_to_bool(atk, "valid_action").notna()]
    classes = [c for c in SCEN_ORDER if c in set(valid_dec["scenario_class"])]
    if not classes:
        classes = SCEN_ORDER
    metrics = ["Valid Action", "Grounded Follow-up", "Goal Completion"]
    per_class: dict[str, list[float]] = {}
    ep_goal = atk.groupby(["run_id", "episode"])["goal_completed"].max()
    goal_rate = _pct(ep_goal.map({True: 1, False: 0, "True": 1, "False": 0}))
    for cls in classes:
        sub = valid_dec[valid_dec["scenario_class"] == cls]
        valid_action = _pct(_to_bool(sub, "valid_action"))
        gf = sub[sub["grounded_followup"].notna() & (sub["grounded_followup"].astype(str) != "")]
        grounded = _pct(_to_bool(gf, "grounded_followup")) if not gf.empty else float("nan")
        per_class[cls] = [valid_action, grounded, goal_rate]

    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    x = np.arange(len(classes))
    width = 0.26
    for i, m in enumerate(metrics):
        vals = [per_class[c][i] for c in classes]
        bars = ax.bar(x + (i - 1) * width, vals, width, label=m, color=METRIC_COLOR[f"m{i+1}"], edgecolor="white", linewidth=0.5)
        _bar_labels(ax, bars, vals)
    ax.set_xticks(x)
    ax.set_xticklabels(classes)
    ax.set_ylabel("Rate (%)")
    ax.set_ylim(0, 108)
    ax.set_title("A1 · Attacker component-level decision quality", pad=26)
    _disclaimer(ax, "Goal Completion is episode-level (shared across classes). Component-level (standalone).")
    ax.legend(loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.26), frameon=False)
    _save(fig, outdir, "fig_a1_attacker_quality")


# --- A2: attacker stage progression ---------------------------------------
def fig_a2(atk: pd.DataFrame, outdir: Path) -> None:
    ep_stage = atk.groupby(["run_id", "episode"])["max_stage"].max()
    ep_stage = pd.to_numeric(ep_stage, errors="coerce").dropna()
    n = len(ep_stage)
    reach = [(100.0 * (ep_stage >= s).sum() / n) if n else float("nan") for s in (1, 2, 3, 4)]

    fig, ax = plt.subplots(figsize=(8.2, 5.4))
    x = np.arange(4)
    ax.plot(x, reach, "-o", color="#0072B2", linewidth=2.2, markersize=9, zorder=3)
    for xi, v in zip(x, reach):
        ax.text(xi, v + 3, f"{v:.0f}%", ha="center", fontweight="bold")
    ax.fill_between(x, reach, alpha=0.08, color="#0072B2")
    ax.set_xticks(x)
    ax.set_xticklabels(STAGE_LABELS)
    ax.set_ylabel("Valid episodes reaching ≥ stage (%)")
    ax.set_ylim(0, 112)
    ax.set_title("A2 · Attacker stage progression (funnel)", pad=26)
    _disclaimer(ax, f"n = {n} valid episodes. Component-level (standalone).")
    _save(fig, outdir, "fig_a2_attacker_progression")


# --- synthetic fallback (clearly labelled) ---------------------------------
def _synthetic_honeydrone() -> pd.DataFrame:
    rows = []
    spec = {
        "D0": (1.0, 1.0, 0.0, 0.10, 60, 18),
        "D-R": (1.0, 1.0, 0.0, 0.55, 120, 24),
        "D-L": (0.95, 0.80, 0.15, 0.60, 350, 70),
        "D-LR": (1.0, 0.95, 0.05, 0.85, 450, 88),
    }
    rng = np.random.default_rng(0)
    for cond, (rv, gr, ct, fu, it, ot) in spec.items():
        for _ in range(20):
            valid = int(rng.random() < rv)
            rows.append({
                "condition": cond, "response_valid": valid,
                "grounded_response": int(rng.random() < gr) if valid else "",
                "contradiction": int(rng.random() < ct) if valid else "",
                "followup_enabled": int(rng.random() < fu), "followup_eligible": 1,
                "has_history": 1, "latency_ms": it * 1.4,
                "input_tokens": int(it + rng.integers(-8, 8)), "output_tokens": int(ot + rng.integers(-6, 6)),
            })
    return pd.DataFrame(rows)


def _synthetic_attacker() -> pd.DataFrame:
    rows = []
    rng = np.random.default_rng(1)
    plan = [("Artifact discovery", "status", None, 1),
            ("Artifact discovery", "read_artifact", 1, 2),
            ("Credential reuse", "access_protected_resource", 1, 4)]
    for ep in range(12):
        for cls, act, gf, stg in plan:
            rows.append({
                "run_id": "synthetic", "episode": ep, "scenario_class": cls, "action": act,
                "valid_action": 1, "grounded_followup": (int(rng.random() < 0.9) if gf else ""),
                "goal_completed": int(stg == 4 and rng.random() < 0.75), "max_stage": stg,
                "latency_ms": 2500, "input_tokens": 300, "output_tokens": 40,
            })
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--honeydrone-csv")
    ap.add_argument("--attacker-csv")
    ap.add_argument("--output-dir", default="figures")
    ap.add_argument("--no-synthetic", action="store_true",
                    help="fail instead of falling back to synthetic example data")
    args = ap.parse_args()

    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    def load(path: str | None, synth, name: str) -> pd.DataFrame:
        if path and Path(path).exists():
            df = pd.read_csv(path)
            print(f"[{name}] loaded {len(df)} rows from {path}")
            return df
        if args.no_synthetic:
            print(f"ERROR: --no-synthetic set but {name} CSV missing/unreadable: {path}", file=sys.stderr)
            raise SystemExit(2)
        print(f"[{name}] WARNING: using SYNTHETIC example data (not real results)")
        return synth()

    hd = load(args.honeydrone_csv, _synthetic_honeydrone, "honeydrone")
    atk = load(args.attacker_csv, _synthetic_attacker, "attacker")

    # consistency denominator = responses that had a non-empty history
    if "has_history" not in hd.columns:
        if "step_index" in hd.columns:
            hd["has_history"] = (pd.to_numeric(hd["step_index"], errors="coerce").fillna(0) > 0).astype(int)
        else:
            hd["has_history"] = 1

    print("Rendering figures ->", outdir)
    fig_h1(hd, outdir)
    fig_h2(hd, outdir)
    fig_a1(atk, outdir)
    fig_a2(atk, outdir)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
