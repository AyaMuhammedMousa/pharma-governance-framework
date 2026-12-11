import sys, json, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
d = json.load(open(sys.argv[1]))["B_full_catalogue_2000_queries"]["results"]; out = sys.argv[2]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,
  "axes.grid":True,"grid.color":"#e4e3df","grid.linewidth":0.6,"axes.axisbelow":True,
  "axes.edgecolor":"#52514e","xtick.color":"#52514e","ytick.color":"#52514e","savefig.dpi":300,"savefig.bbox":"tight"})
M = [("random_global","Random (any product)"),("random_same_class","Random (same class)"),("deployed","Deployed scorer"),
     ("ingredient_aware","Ingredient-aware variant*")]
C = {"deployed":"#2a78d6","ingredient_aware":"#1baf7a"}
P = [("same_active_ingredient_at3_pct","(a) Same active\ningredient, top-3 (%)",100),
     ("generic_equivalent_at3_pct","(b) Same ingredient +\nstrength + form (%)",100),
     ("pct_suggestions_pricier_than_query","(c) Suggestions pricier\nthan the query (%)",100)]
fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.8), sharey=True)
for ax, (k, t, mx) in zip(axes, P):
    for i, (m, _) in enumerate(M):
        v = d[m][k]; ax.barh(i, v, color=C.get(m, "#b4b2ab"), height=0.6)
        ax.text(v + 2, i, f"{v:.1f}", va="center", fontsize=7.5, color="#0b0b0b")
    if k.startswith("pct_"): ax.axvline(50, color="#52514e", ls=":", lw=1)
    ax.set_xlim(0, mx * 1.18); ax.set_xticks([0, 50, 100]); ax.set_title(t, fontsize=8.5); ax.grid(axis="y", visible=False)
axes[0].set_yticks(range(len(M)), [n for _, n in M])
fig.text(0.99, -0.06, "2,000 random queries against the full catalogue (104,704 products); k = 3. *Uses ingredient fields, i.e. an upper-bound illustration.",
         ha="right", fontsize=7, color="#52514e")
fig.tight_layout()
for e in ("png","pdf"): fig.savefig(f"{out}.{e}")
