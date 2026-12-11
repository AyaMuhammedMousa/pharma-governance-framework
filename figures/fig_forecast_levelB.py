import sys, json, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
d = json.load(open(sys.argv[1])); out = sys.argv[2]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,
  "axes.grid":True,"grid.color":"#e4e3df","grid.linewidth":0.6,"axes.axisbelow":True,"legend.frameon":False,
  "axes.edgecolor":"#52514e","xtick.color":"#52514e","ytick.color":"#52514e","savefig.dpi":300,"savefig.bbox":"tight"})
S = [("Prophet","Prophet","#2a78d6","o",2.2),("Naive","Naive","#eb6834","s",1.4),("SeasonalNaive","Seasonal naive","#1baf7a","^",1.4),
     ("ETS","ETS(A,Ad,A)","#eda100","D",1.4),("SARIMA","SARIMA","#6250d6","v",1.4)]
W = d["windows"]; x = list(range(1, len(W)+1))
fig, ax = plt.subplots(figsize=(6.6, 3.3))
ax.axhline(1, color="#52514e", ls="--", lw=1)
for k, lab, c, mk, lw in S:
    m = d["mean_across_windows"][k]
    ax.plot(x, [r[k]["MASE"] for r in W], color=c, marker=mk, ms=7, lw=lw, mec="white", mew=1,
            label=f"{lab} (mean {m['MASE']:.3f}, SD {m['MASE_sd']:.3f})", zorder=5 if k=="Prophet" else 3)
ax.set_xticks(x, [f"W{r['window']}\n{r['test_start'][:7]}" for r in W])
ax.set_ylabel("MASE (lower is better)"); ax.set_ylim(0.3, 1.5)
ax.text(4.42, 1.01, "MASE = 1", ha="right", va="bottom", fontsize=7.5, color="#52514e")
ax.legend(loc="upper left", fontsize=7.5); ax.grid(axis="x", visible=False)
for e in ("png","pdf"): fig.savefig(f"{out}.{e}")
