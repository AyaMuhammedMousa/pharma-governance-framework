"""Fig 12 (Paper 2): confirmation time per operation on Sepolia, v2 benchmark (latency only).
Gas figures are reported in Table 7, so this figure shows only the latency distribution.
Usage: python3 fig_latency_v2.py benchmark_results_v2.json out_prefix
"""
import sys, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

v2 = json.load(open(sys.argv[1])); out = sys.argv[2]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "axes.edgecolor": "#52514e", "xtick.color": "#52514e",
    "ytick.color": "#52514e", "savefig.dpi": 300, "savefig.bbox": "tight"})

OPS = ["createBatch", "approveBatch", "advanceStage", "markExpired", "markDisposed"]
fig, ax = plt.subplots(figsize=(5.6, 3.4))
rng = np.random.default_rng(0)
for i, o in enumerate(OPS):
    t = np.array([d["confirmationTimeMs"] for d in v2["details"] if d["operation"] == o]) / 1000
    ax.plot(i + rng.uniform(-0.16, 0.16, len(t)), t, "o", ms=4.2, color="#2a78d6",
            alpha=0.75, mec="white", mew=0.5, label="Transaction" if i == 0 else None)
    ax.plot(i, np.median(t), "_", ms=24, mew=2.4, color="#eb6834",
            label="Median" if i == 0 else None)
    n_slow = int((t > 60).sum())
    ax.text(i, 1500, f"{n_slow} > 60 s", ha="center", va="bottom", fontsize=7.5, color="#52514e")
ax.axhline(12, color="#52514e", ls=":", lw=1, label="12 s slot time")
ax.set_yscale("log"); ax.set_ylim(1.2, 3000)
ax.set_xticks(range(len(OPS)), OPS, rotation=20, ha="right")
ax.set_ylabel("Confirmation time (s, log scale)")
ax.grid(axis="x", visible=False)
ax.legend(loc="center", bbox_to_anchor=(0.5, 0.56), ncol=3, fontsize=7.5)
fig.tight_layout()
for e in ("png", "pdf"):
    fig.savefig(f"{out}.{e}")
