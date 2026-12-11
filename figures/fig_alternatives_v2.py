import sys, json, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
d = json.load(open(sys.argv[1])); out = sys.argv[2]; c = d["v1_vs_v2_same_criteria_2000_queries"]; cov = d["v2_coverage_and_savings_2000_queries"]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,
  "axes.grid":True,"grid.color":"#e4e3df","grid.linewidth":0.6,"axes.axisbelow":True,
  "axes.edgecolor":"#52514e","xtick.color":"#52514e","ytick.color":"#52514e","savefig.dpi":300,"savefig.bbox":"tight"})
M = [("v1_deployed","v1 (class-based)","#b4b2ab"),("v2_ingredient_first","v2 (ingredient-first)","#2a78d6")][::-1]
P = [("same_full_composition_at3_pct","(a) Same active-ingredient\nset, top-3 (%)"),("generic_equivalent_at3_pct","(b) Generic equivalent:\n+ strength, form, release (%)"),
     ("pct_suggestions_pricier_than_query","(c) Suggestions pricier\nthan the query (%)")]
fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.4), sharey=True)
for ax, (k, t) in zip(axes, P):
    for i, (m, _, col) in enumerate(M):
        v = c[m][k]; ax.barh(i, v, color=col, height=0.55); ax.text(v + 2, i, f"{v:.1f}", va="center", fontsize=8, color="#0b0b0b")
    ax.set_xlim(0, 118); ax.set_xticks([0, 50, 100]); ax.set_title(t, fontsize=8.5); ax.grid(axis="y", visible=False)
axes[0].set_yticks(range(len(M)), [n for _, n, _ in M])
fig.text(0.99, -0.1, f"2,000 random queries, full catalogue (104,704 products). v2 coverage: generic equivalent found for {cov['pct_with_level3_generic_equivalent']}% of queries; "
         f"median unit-price saving of the cheapest equivalent {cov['among_level3: median_saving_pct']}% (IQR {cov['among_level3: iqr_saving_pct'][0]}–{cov['among_level3: iqr_saving_pct'][1]}%).",
         ha="right", fontsize=6.8, color="#52514e")
fig.tight_layout()
for e in ("png","pdf"): fig.savefig(f"{out}.{e}")
