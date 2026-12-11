"""Fig 10 (Paper 2, v3 revision): confirmation time per operation on Sepolia, v2 (20 Nov 2026) vs v3 (10 Dec 2026).
Same five operations, 20 transactions each per version. Gas is in Table 7, so only latency is shown.
Usage: python3 fig_latency_v2_v3.py benchmark_results_v2.json benchmark_results_v3.json out_prefix
"""
import sys, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

v2 = json.load(open(sys.argv[1])); v3 = json.load(open(sys.argv[2])); out = sys.argv[3]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "axes.edgecolor": "#52514e", "xtick.color": "#52514e",
    "ytick.color": "#52514e", "savefig.dpi": 600, "savefig.bbox": "tight"})
OPS = ["createBatch", "approveBatch", "advanceStage", "markExpired", "markDisposed"]
SER = [("v2", v2, [d for d in v2["details"]], "#9aa3ad", -0.2),
       ("v3", v3, [d for d in v3["details"] if d.get("part") == "A"], "#2a78d6", 0.2)]
fig, ax = plt.subplots(figsize=(6.2, 3.5))
rng = np.random.default_rng(0)
for name, _, rows, col, off in SER:
    for i, o in enumerate(OPS):
        t = np.array([d["confirmationTimeMs"] for d in rows if d["operation"] == o]) / 1000
        assert len(t) == 20, (name, o, len(t))
        ax.plot(i + off + rng.uniform(-0.09, 0.09, len(t)), t, "o", ms=3.6, color=col, alpha=0.85,
                mec="white", mew=0.4, label=f"{name} transaction" if i == 0 else None)
        ax.plot(i + off, np.median(t), "_", ms=14, mew=2.2, color="#1f1f1f",
                label="Median" if (i == 0 and name == "v3") else None)
        ax.text(i + off, 1500, f"{int((t > 60).sum())}", ha="center", va="center", fontsize=7, color=col)
ax.text(0.0, 1.0, "Numbers at top: transactions taking > 60 s", transform=ax.transAxes, ha="left", va="bottom", fontsize=7, color="#52514e")
ax.axhline(12, color="#52514e", ls=":", lw=1, label="12 s slot")
ax.set_yscale("log"); ax.set_ylim(2, 2600)
ax.set_xlim(-0.75, len(OPS) - 0.45)
ax.set_xticks(range(len(OPS)), OPS, rotation=20, ha="right")
ax.set_ylabel("Confirmation time (s, log scale)")
ax.grid(axis="x", visible=False)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.27), ncol=4, fontsize=7.5)
fig.tight_layout()
for e in ("png", "pdf"):
    fig.savefig(f"{out}.{e}")
