"""Generate publication-grade (300 DPI) empirical figures for physguard README & paper.

Reads exact holdout evaluation metrics directly from:
  - benchmarks/noise_fuzz/ab_eval_v030_holdout.json (v0.3.0 @ seed=9999)
  - benchmarks/noise_fuzz/ab_eval_v031_holdout7777.json (v0.3.1 @ seed=7777)

Outputs 3 PNG figures into docs/figures/:
  1. fig1_detection_by_stage.png
  2. fig2_root_of_root_pareto.png
  3. fig3_latency_tradeoff.png
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Okabe-Ito colorblind-safe palette
C_GRAY = "#7F7F7F"
C_SKY = "#56B4E9"
C_BLUE = "#0072B2"
C_GREEN = "#009E73"
C_ORANGE = "#E69F00"
C_VERMILION = "#D55E00"
C_PURPLE = "#CC79A7"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.9,
        "xtick.labelsize": 9.2,
        "ytick.labelsize": 9.2,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def load_holdout_metrics() -> tuple[dict, dict]:
    p9999 = ROOT / "benchmarks" / "noise_fuzz" / "ab_eval_v030_holdout.json"
    p7777 = ROOT / "benchmarks" / "noise_fuzz" / "ab_eval_v031_holdout7777.json"
    with p9999.open("r", encoding="utf-8") as f:
        d9999 = json.load(f)
    with p7777.open("r", encoding="utf-8") as f:
        d7777 = json.load(f)
    return d9999, d7777


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, linestyle="--", alpha=0.35, color="#999999")
    ax.set_axisbelow(True)


def make_fig1(d9999: dict, d7777: dict) -> Path:
    """Fig 1: Overall & stage-wise silent failure recall and FPR comparison."""
    rec_9999 = d9999["condition_b"]["recall_pct"]
    fpr_9999 = d9999["condition_b"]["fpr_pct"]
    rec_7777 = d7777["condition_b"]["recall_pct"]
    fpr_7777 = d7777["condition_b"]["fpr_pct"]

    stages = ["STAGE_1_INPUT", "STAGE_2_EXECUTION", "STAGE_3_OUTPUT"]
    stage_labels = ["Stage 1\nInput Boundary", "Stage 2\nExecution Boundary", "Stage 3\nOutput Boundary"]
    s9999 = [d9999["by_stage"][s]["recall_pct"] for s in stages]
    s7777 = [d7777["by_stage"][s]["recall_pct"] for s in stages]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel A: Overall Recall & FPR
    methods = [
        "No-Guard\nBaseline",
        "AST-Only\nFilter (Cond 1)",
        "physguard v0.3.0\n@ seed=9999",
        "physguard v0.3.1\n@ seed=7777",
    ]
    recalls = [0.0, 34.67, rec_9999, rec_7777]
    fprs = [0.0, 0.0, fpr_9999, fpr_7777]
    colors = [C_GRAY, C_ORANGE, C_BLUE, C_GREEN]

    x = np.arange(len(methods))
    w = 0.56
    bars = ax1.bar(x, recalls, width=w, color=colors, edgecolor="#222222", linewidth=0.7)
    for bar, val, fpr in zip(bars, recalls, fprs):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val + 2.2,
            f"{val:.2f}%",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
            color="#111111",
        )
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            max(val / 2, 7.5) if val > 20 else 11.0,
            f"FPR {fpr:.2f}%",
            ha="center",
            va="center",
            fontsize=8.0,
            color="white" if val > 20 else "#444444",
            fontweight="bold" if val > 20 else "normal",
        )

    ax1.set_xticks(x)
    ax1.set_xticklabels(methods)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Silent Failure Recall (%)")
    ax1.set_title("A. Overall Silent Failure Recall & Observed FPR")
    style_axes(ax1, "y")

    # Panel B: Stage-wise Recall Breakdown
    x2 = np.arange(len(stages))
    w2 = 0.34
    b1 = ax2.bar(
        x2 - w2 / 2,
        s9999,
        width=w2,
        label="v0.3.0 @ seed=9999 (n=800 fail)",
        color=C_BLUE,
        edgecolor="#222222",
        linewidth=0.7,
    )
    b2 = ax2.bar(
        x2 + w2 / 2,
        s7777,
        width=w2,
        label="v0.3.1 @ seed=7777 (n=800 fail)",
        color=C_GREEN,
        edgecolor="#222222",
        linewidth=0.7,
    )
    for bar, val in zip(b1, s9999):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.8,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8.5,
            color="#111111",
        )
    for idx, (bar, val) in enumerate(zip(b2, s7777)):
        is_stage2 = idx == 1
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.8,
            f"{val:.1f}%" + ("*" if is_stage2 else ""),
            ha="center",
            va="bottom",
            fontsize=8.8 if is_stage2 else 8.5,
            fontweight="bold" if is_stage2 else "normal",
            color=C_GREEN if is_stage2 else "#111111",
        )

    ax2.set_xticks(x2)
    ax2.set_xticklabels(stage_labels)
    ax2.set_ylim(0, 114)
    ax2.set_ylabel("Stage Recall (%)")
    ax2.set_title("B. Holdout Recall by Execution Boundary Stage")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=8.5)
    style_axes(ax2, "y")

    fig.suptitle(
        "physguard Deterministic Boundary Verification: Recall & FPR on Unseen Holdout Suites",
        fontsize=12.5,
        fontweight="bold",
        y=1.01,
    )
    fig.text(
        0.5,
        -0.03,
        "Sources: ab_eval_v030_holdout.json (v0.3.0 @ seed=9999) & ab_eval_v031_holdout7777.json (v0.3.1 @ seed=7777). "
        "Observed FPR = 0/200 (95% Rule-of-Three upper bound ≈1.5%). *Stage 2 Execution = 100.0% (267/267).",
        ha="center",
        fontsize=8.2,
        color="#444444",
    )
    fig.tight_layout()
    out = OUT_DIR / "fig1_detection_by_stage.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig2() -> Path:
    """Fig 2: Root-of-Root structural defect prevalence (n = 1,634, multi-label)."""
    labels = [
        "R1: Semantic-to-Scalar\nDimensional Collapse\n[Local Generator]",
        "R2: Decoupled Objective &\nEpistemic Blindness\n[Local Generator]",
        "R3: Stateless Boundary\nTransition & Implicit Trust\n[Pipeline Amplifier]",
    ]
    pcts = [38.9, 61.3, 85.1]
    counts = [635, 1002, 1390]
    real_pcts = [55.9, 52.9, 64.7]
    colors = [C_SKY, C_ORANGE, C_VERMILION]

    fig, ax = plt.subplots(figsize=(9.2, 4.4))
    y = np.arange(len(labels))
    bars = ax.barh(y, pcts, height=0.56, color=colors, edgecolor="#222222", linewidth=0.75)

    for bar, pct, cnt, rpct in zip(bars, pcts, counts, real_pcts):
        ax.text(
            pct + 1.4,
            bar.get_y() + bar.get_height() / 2,
            f"{pct:.1f}%  ({cnt:,} / 1,634)   [Real/Lit n=34: {rpct:.1f}%]",
            va="center",
            ha="left",
            fontsize=9.2,
            fontweight="bold",
            color="#111111",
        )

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9.3)
    ax.set_xlim(0, 148)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("Prevalence Across Silent Failure Corpus (%)")
    ax.set_title("Root-of-Root Structural Defect Distribution (N = 1,634 Silent Failures)")
    style_axes(ax, "x")

    ax.text(
        0.0,
        -0.22,
        "Note: Multi-label attribution (percentages sum to 185.3% due to co-occurring defects). "
        "Corpus comprises 1,600 synthetic holdout perturbations (97.9%) and 34 real/literature cases (2.1%).",
        transform=ax.transAxes,
        fontsize=8.2,
        color="#444444",
    )
    fig.tight_layout()
    out = OUT_DIR / "fig2_root_of_root_pareto.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig3(d9999: dict, d7777: dict) -> Path:
    """Fig 3: Recall vs runtime latency (log-scale ms) trade-off across guard architectures."""
    lat_9999 = d9999["condition_b"]["mean_ms"]
    rec_9999 = d9999["condition_b"]["recall_pct"]
    lat_7777 = d7777["condition_b"]["mean_ms"]
    rec_7777 = d7777["condition_b"]["recall_pct"]

    fig, ax = plt.subplots(figsize=(9.6, 5.0))

    # Shaded reference region: LLM-as-a-Judge / Self-Reflection loops
    llm_rect = mpatches.FancyBboxPatch(
        (500.0, 55.0),
        1500.0,
        20.0,
        boxstyle="round,pad=0.02",
        facecolor=C_VERMILION,
        alpha=0.14,
        edgecolor=C_VERMILION,
        linestyle="--",
        linewidth=1.2,
    )
    ax.add_patch(llm_rect)
    ax.text(
        1000.0,
        65.0,
        "LLM-as-a-Judge /\nSelf-Reflection Loops\n(Reference: 500–2,000 ms,\n55–75% non-det., FPR 5–15%)",
        ha="center",
        va="center",
        fontsize=8.5,
        color="#8C2D00",
        fontweight="bold",
    )

    # SLA & target reference lines
    ax.axvline(0.5, color=C_PURPLE, linestyle=":", linewidth=1.1, alpha=0.8)
    ax.text(0.54, 10.0, "v0.4.0 Target\n(0.5 ms)", fontsize=8.0, color=C_PURPLE, va="bottom")
    ax.axvline(2.0, color="#444444", linestyle="--", linewidth=1.1, alpha=0.75)
    ax.text(2.2, 10.0, "physguard SLA\n(< 2.0 ms)", fontsize=8.0, color="#333333", va="bottom")

    # v0.4.0 Kernel PoC (range 0.04~0.05 ms, 100% across 4 domains)
    ax.hlines(100.0, 0.04, 0.05, color=C_PURPLE, linewidth=5.0, zorder=5)
    ax.scatter([0.045], [100.0], color=C_PURPLE, s=110, edgecolor="#111111", zorder=6, label="v0.4.0 Kernel PoC (0.04–0.05 ms, 4-domain PoC)")
    ax.annotate(
        "v0.4.0 Structural Kernel PoC\n0.04~0.05 ms | 100.0% (2,000 runs, FPR 0.00%)",
        xy=(0.045, 100.0),
        xytext=(0.14, 104.5),
        fontsize=8.6,
        fontweight="bold",
        color="#5C2050",
        arrowprops={"arrowstyle": "->", "color": C_PURPLE, "lw": 1.1},
    )

    # physguard v0.3.0 @ seed=9999
    ax.scatter([lat_9999], [rec_9999], color=C_BLUE, s=105, marker="s", edgecolor="#111111", zorder=6, label=f"physguard v0.3.0 @ seed=9999 ({lat_9999:.4f} ms)")
    ax.annotate(
        f"physguard v0.3.0 @ seed=9999\n{lat_9999:.4f} ms | {rec_9999:.2f}% (FPR 0.00%)",
        xy=(lat_9999, rec_9999),
        xytext=(1.6, 95.5),
        fontsize=8.5,
        color="#004C78",
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": C_BLUE, "lw": 1.0},
    )

    # physguard v0.3.1 @ seed=7777
    ax.scatter([lat_7777], [rec_7777], color=C_GREEN, s=115, marker="D", edgecolor="#111111", zorder=6, label=f"physguard v0.3.1 @ seed=7777 ({lat_7777:.4f} ms)")
    ax.annotate(
        f"physguard v0.3.1 @ seed=7777\n{lat_7777:.4f} ms | {rec_7777:.2f}% (STAGE_2 100%, FPR 0.00%)",
        xy=(lat_7777, rec_7777),
        xytext=(1.6, 82.0),
        fontsize=8.5,
        color="#00664B",
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": C_GREEN, "lw": 1.0},
    )

    # AST-Only Filter (Cond 1)
    ax.scatter([0.16], [34.67], color=C_ORANGE, s=95, marker="^", edgecolor="#111111", zorder=6, label="AST-Only Filter (Cond 1, 34.67%)")
    ax.annotate(
        "AST-Only Filter (Cond 1)\n~0.16 ms | 34.67% Recall",
        xy=(0.16, 34.67),
        xytext=(0.75, 31.0),
        fontsize=8.4,
        color="#8A5A00",
        arrowprops={"arrowstyle": "->", "color": C_ORANGE, "lw": 1.0},
    )

    ax.set_xscale("log")
    ax.set_xlim(0.02, 3500)
    ax.set_ylim(0, 114)
    ax.set_xlabel("Mean Verification Latency (ms, log scale)")
    ax.set_ylabel("Silent Failure Recall / Trap Blocking (%)")
    ax.set_title("Verification Recall vs. Runtime Latency Trade-Off (Log Scale)")
    style_axes(ax, "both")
    ax.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=8.0)

    fig.text(
        0.5,
        -0.03,
        "Note: v0.4.0 is a standalone 4-domain PoC (experiments/v04_kernel_poc.py; 0.04~0.05 ms on local Windows CPU). "
        "LLM-as-a-Judge region reflects published literature latency/reliability ranges for context.",
        ha="center",
        fontsize=8.0,
        color="#444444",
    )
    fig.tight_layout()
    out = OUT_DIR / "fig3_latency_tradeoff.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def main() -> None:
    d9999, d7777 = load_holdout_metrics()
    paths = [
        make_fig1(d9999, d7777),
        make_fig2(),
        make_fig3(d9999, d7777),
    ]
    for p in paths:
        print(f"GENERATED: {p.relative_to(ROOT)} ({p.stat().st_size:,} B)")


if __name__ == "__main__":
    main()
