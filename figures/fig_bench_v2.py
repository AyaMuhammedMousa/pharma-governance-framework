import sys, json, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
a = json.load(open(sys.argv[1])); v2 = json.load(open(sys.argv[2])); out = sys.argv[3]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,
  "axes.grid":True,"grid.color":"#e4e3df","grid.linewidth":0.6,"axes.axisbelow":True,"legend.frameon":False,
  "axes.edgecolor":"#52514e","xtick.color":"#52514e","ytick.color":"#52514e","savefig.dpi":300,"savefig.bbox":"tight"})
OPS = ["createBatch","approveBatch","advanceStage","markExpired","markDisposed"]; P = a["per_operation"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 3.2), gridspec_kw={"width_ratios":[1.25,1]})
x = np.arange(len(OPS)); w = 0.38
pre = [P[o]["gas_local_pre_glamsterdam"]/1000 for o in OPS]; post = [P[o]["gas_sepolia_post_glamsterdam_v2"]/1000 for o in OPS]
a1.bar(x-w/2-0.01, pre, w, color="#9ec5f0", label="Pre-Glamsterdam schedule")
a1.bar(x+w/2+0.01, post, w, color="#2a78d6", label="Post-Glamsterdam (Sepolia, measured)")
for i,o in enumerate(OPS): a1.text(x[i]+w/2+0.01, post[i]+12, f"×{P[o]['gas_ratio_post_vs_pre']:.2f}", ha="center", fontsize=7.5, color="#0b0b0b")
a1.set_xticks(x, OPS, rotation=25, ha="right"); a1.set_ylabel("Gas used (thousands)"); a1.set_title("(a) Gas per operation", fontsize=9.5)
a1.legend(loc="upper right", fontsize=7.5); a1.grid(axis="x", visible=False)
rng = np.random.default_rng(0)
for i,o in enumerate(OPS):
    t = np.array([d["confirmationTimeMs"] for d in v2["details"] if d["operation"]==o])/1000
    a2.plot(i+rng.uniform(-0.15,0.15,len(t)), t, "o", ms=4, color="#2a78d6", alpha=0.7, mec="white", mew=0.5)
    a2.plot(i, np.median(t), "_", ms=22, mew=2.2, color="#eb6834", label="Median" if i==0 else None)
a2.set_yscale("log"); a2.set_xticks(range(len(OPS)), OPS, rotation=25, ha="right")
a2.set_ylabel("Confirmation time (s, log scale)"); a2.set_title("(b) Confirmation time (n = 20 each)", fontsize=9.5)
a2.axhline(12, color="#52514e", ls=":", lw=1, label="12 s slot time")
a2.legend(loc="center left", bbox_to_anchor=(0.0, 0.62), fontsize=7.5); a2.grid(axis="x", visible=False)
fig.tight_layout()
for e in ("png","pdf"): fig.savefig(f"{out}.{e}")
