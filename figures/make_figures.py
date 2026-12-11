"""Paper 2 result figures. Usage: python3 -I make_figures.py <project_root> <figs_out_dir>
Reads the project's result JSONs + reproduced RF probabilities; writes PNG (300 dpi) + PDF per figure."""
import sys, json, os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, precision_recall_curve, roc_auc_score, average_precision_score

ROOT, OUT = sys.argv[1], sys.argv[2]
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
    "savefig.dpi": 300, "savefig.bbox": "tight",
})

def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"))
    plt.close(fig)

J = lambda p: json.load(open(os.path.join(ROOT, p), encoding="utf-8"))
anom = J("datasets/anomaly_evaluation_supervised.json")
fc = J("datasets/forecast_evaluation_real_data.json")
inv = J("datasets/inventory_kpis_window4.json")
bench = J("blockchain/benchmark_results.json")

# ---------- Fig A: confusion matrix ----------
cm = anom["default_threshold_0.5"]["confusion_matrix"]
M = np.array([[cm["true_negative"], cm["false_positive"]], [cm["false_negative"], cm["true_positive"]]])
rowpct = M / M.sum(axis=1, keepdims=True) * 100
fig, ax = plt.subplots(figsize=(3.6, 3.1))
ax.grid(False)
ax.imshow(rowpct, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", ["#f3f7fd", BLUE]), vmin=0, vmax=100)
for i in range(2):
    for j in range(2):
        c = "white" if rowpct[i, j] > 55 else INK
        ax.text(j, i, f"{M[i,j]:,}\n({rowpct[i,j]:.2f}%)", ha="center", va="center", color=c, fontsize=10)
ax.set_xticks([0, 1], ["Normal", "Anomaly"]); ax.set_yticks([0, 1], ["Normal", "Anomaly"])
ax.set_xlabel("Predicted label"); ax.set_ylabel("Dataset label")
for s in ax.spines.values(): s.set_visible(False)
ax.tick_params(length=0)
save(fig, "fig_anomaly_confusion_matrix")

# ---------- Fig B: ROC + PR with operating points ----------
def find(name):  # looks in ../results (paper2 package layout), then ../out, then the current folder
    for d in (os.path.join(OUT, "..", "results"), os.path.join(OUT, "..", "out"), "."):
        if os.path.exists(os.path.join(d, name)): return os.path.join(d, name)
    raise FileNotFoundError(name + " (run repro_anomaly.py first)")
pr = pd.read_csv(find("anomaly_proba.csv"))
y, p = pr["y"].values, pr["p"].values
fpr, tpr, _ = roc_curve(y, p); prec, rec, _ = precision_recall_curve(y, p)
ops = [(0.5, "Default (0.50)", BLUE, "o"), (0.2296, "High recall (0.23)", ORANGE, "s")]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 3.1))
a1.plot(fpr, tpr, color=INK, lw=1.6, label=f"Random Forest (AUC = {roc_auc_score(y,p):.4f})")
a1.plot([0, 1], [0, 1], color=INK2, lw=1, ls="--", label="Chance")
a2.plot(rec, prec, color=INK, lw=1.6, label=f"Random Forest (AP = {average_precision_score(y,p):.4f})")
a2.axhline(y.mean(), color=INK2, lw=1, ls="--", label=f"Prevalence ({y.mean()*100:.1f}%)")
for t, lab, col, mk in ops:
    pred = p >= t; tp = (pred & (y == 1)).sum(); fp = (pred & (y == 0)).sum()
    fn = (~pred & (y == 1)).sum(); tn = (~pred & (y == 0)).sum()
    a1.plot(fp / (fp + tn), tp / (tp + fn), mk, color=col, ms=8, mec="white", mew=1.5, label=lab, zorder=5)
    a2.plot(tp / (tp + fn), tp / (tp + fp), mk, color=col, ms=8, mec="white", mew=1.5, label=lab, zorder=5)
a1.set(xlabel="False positive rate", ylabel="True positive rate (recall)", title="(a) ROC curve", xlim=(-0.01, 1.01), ylim=(0, 1.02))
a2.set(xlabel="Recall", ylabel="Precision", title="(b) Precision–recall curve", xlim=(0, 1.01), ylim=(0, 1.03))
a1.legend(loc="lower right", fontsize=7.5); a2.legend(loc="center left", bbox_to_anchor=(0.0, 0.45), fontsize=7.5)
fig.tight_layout(); save(fig, "fig_anomaly_roc_pr")

# ---------- Fig C: feature importance ----------
fi = pd.read_csv(find("feat_imp.csv"), index_col=0).iloc[:, 0].head(8)[::-1]
nice = {"humidity_percent": "Humidity (%)", "humidity_rolling_mean_3": "Humidity rolling mean (3)",
        "temperature_celsius": "Temperature (°C)", "temp_rolling_mean_3": "Temperature rolling mean (3)",
        "temp_change_rate": "Temperature change rate"}
labels = [nice.get(k, k.replace("hop_", "Hop: ").replace("_", " ")) for k in fi.index]
fig, ax = plt.subplots(figsize=(4.8, 2.9))
ax.barh(labels, fi.values, color=BLUE, height=0.6)
for i, v in enumerate(fi.values): ax.text(v + 0.005, i, f"{v:.3f}", va="center", fontsize=8, color=INK)
ax.set_xlabel("Mean decrease in impurity"); ax.grid(axis="y", visible=False)
ax.set_xlim(0, fi.max() * 1.18)
save(fig, "fig_anomaly_feature_importance")

# ---------- Fig D: forecast vs actual (window 4 / principal hold-out) ----------
d = pd.DataFrame(inv["daily"]); d["ds"] = pd.to_datetime(d["ds"])
fig, ax = plt.subplots(figsize=(7.0, 3.0))
ax.fill_between(d["ds"], d["yhat_lower"], d["yhat_upper"], color=BLUE, alpha=0.15, lw=0, label="Prophet 80% interval")
ax.plot(d["ds"], d["yhat"], color=BLUE, lw=2, label="Prophet forecast")
ax.plot(d["ds"], d["actual"], color=INK, lw=1.2, marker="o", ms=4, mfc="white", label="Actual demand")
br = d[d["upper_breach"] | d["lower_breach"]]
ax.plot(br["ds"], br["actual"], "o", color=ORANGE, ms=8, mec="white", mew=1.2, label="Outside 80% interval", zorder=5)
ax.set_ylabel("Daily sales, N02BE (units)")
ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(interval=5))
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.13), fontsize=7.5)
save(fig, "fig_forecast_vs_actual")

# ---------- Fig E: MASE across rolling windows + baseline comparison ----------
w = fc["rolling_origin_validation"]["windows"]; b = fc["base_split"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.9), gridspec_kw={"width_ratios": [1.3, 1]})
lab = [f"W{i+1}\n{pd.to_datetime(x['test_start_date']):%b %Y}" for i, x in enumerate(w)]
v = [x["MASE"] for x in w]
a1.bar(lab, v, color=BLUE, width=0.55)
for i, x in enumerate(v): a1.text(i, x + 0.02, f"{x:.3f}", ha="center", fontsize=8, color=INK)
a1.axhline(1, color=INK2, ls="--", lw=1); a1.text(3.35, 1.02, "MASE = 1", ha="right", fontsize=7.5, color=INK2)
a1.set(ylabel="MASE (Prophet)", ylim=(0, 1.15), title="(a) Rolling-origin windows"); a1.grid(axis="x", visible=False)
names = ["Seasonal naive", "Naive", "Prophet"]
vals = [b["seasonal_naive_baseline"]["MASE"], b["naive_baseline"]["MASE"], b["prophet"]["MASE"]]
a2.barh(names, vals, color=[INK2, INK2, BLUE], height=0.55)
for i, x in enumerate(vals): a2.text(x - 0.03, i, f"{x:.3f}", va="center", ha="right", fontsize=8, color="white")
a2.axvline(1, color=INK2, ls="--", lw=1)
a2.set(xlabel="MASE", xlim=(0, 1.65), title="(b) Principal hold-out (W4)"); a2.grid(axis="y", visible=False)
fig.tight_layout(); save(fig, "fig_forecast_mase")

# ---------- Fig F: Sepolia confirmation times ----------
det = pd.DataFrame(bench["details"]); det["t"] = det["confirmationTimeMs"] / 1000
order = ["createBatch", "approveBatch", "advanceStage"]
fig, ax = plt.subplots(figsize=(5.2, 3.0))
data = [det.loc[det.operation == o, "t"].values for o in order]
bp = ax.boxplot(data, widths=0.45, patch_artist=True, showfliers=False, medianprops=dict(color=INK, lw=1.5))
for patch in bp["boxes"]: patch.set(facecolor="#dceafa", edgecolor=BLUE)
for el in ("whiskers", "caps"): [l.set(color=BLUE) for l in bp[el]]
rng = np.random.default_rng(0)
for i, arr in enumerate(data):
    ax.plot(i + 1 + rng.uniform(-0.12, 0.12, len(arr)), arr, "o", ms=4, color=BLUE, alpha=0.75, mec="white", mew=0.5)
    ax.plot(i + 1, arr.mean(), "D", color=ORANGE, ms=6, mec="white", mew=1, zorder=5, label="Mean" if i == 0 else None)
gas = [bench["operations"][o]["gasUsed"]["mean"] for o in order]
ax.set_xticks([1, 2, 3], [f"{o}\n(gas ≈ {g:,})" for o, g in zip(order, gas)])
ax.set_ylabel("Confirmation time (s)"); ax.grid(axis="x", visible=False); ax.legend(loc="upper left", fontsize=8)
ax.set_ylim(3, 39)
ax.text(0.99, 0.03, "n = 20 per operation · Sepolia testnet · contract v1", transform=ax.transAxes, ha="right", va="bottom", fontsize=7.5, color=INK2)
save(fig, "fig_blockchain_confirmation_time")

# ---------- Fig G: governance coverage ----------
gov = [("Enforced", 4), ("Partial", 2), ("Design only", 5), ("Not implemented", 2), ("Public by design", 1)][::-1]
fig, ax = plt.subplots(figsize=(4.6, 2.4))
ax.barh([g[0] for g in gov], [g[1] for g in gov], color=BLUE, height=0.6)
for i, (_, n) in enumerate(gov): ax.text(n + 0.08, i, str(n), va="center", fontsize=8.5, color=INK)
ax.set_xlabel("Number of governance operations (total = 14)"); ax.set_xlim(0, 6); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(1))
save(fig, "fig_governance_coverage")
print("done:", sorted(os.listdir(OUT)))

# ---------- Fig H: governance matrix (G1–G14 × status), source: Governance Matrix, Backend & Dashboard Technical Reference ----------
G = [("G1", "Approve manufacturer", 0), ("G2", "Create batch", 0), ("G3", "Approve batch (non-gating)", 0),
     ("G4", "Advance: Manufactured → Shipped", 2), ("G5", "Advance: Shipped → Received", 2),
     ("G6", "Advance: Received → Delivered", 2), ("G7", "Store document hash", 2),
     ("G8", "Verify document against hash", 3), ("G9", "Declare batch expired", 0),
     ("G10", "Record disposal", 1), ("G11", "Read on-chain batch data", 4),
     ("G12", "Role-scoped dashboard views", 2), ("G13", "State-changing REST calls", 1),
     ("G14", "Revoke / recall / quarantine / evidence", 3)]
S = ["Enforced", "Partial", "Design\nonly", "Not\nimplemented", "Public by\ndesign"]
cnt = [sum(1 for g in G if g[2] == k) for k in range(5)]
fig, ax = plt.subplots(figsize=(6.4, 4.6))
ax.grid(False)
for r, (gid, name, k) in enumerate(G):
    for c in range(5):
        ax.plot(c, r, "o", ms=5, color=GRID)
    ax.plot(k, r, "o", ms=11, color=BLUE, mec="white", mew=1.5)
ax.set_xticks(range(5), [f"{s}\n(n = {n})" for s, n in zip(S, cnt)], fontsize=8)
ax.xaxis.tick_top()
ax.set_yticks(range(len(G)), [f"{gid}  {name}" for gid, name, _ in G], fontsize=8)
ax.set_ylim(len(G) - 0.5, -0.5); ax.set_xlim(-0.5, 4.5)
for s in ax.spines.values(): s.set_visible(False)
ax.tick_params(length=0)
for r in range(len(G)): ax.axhline(r, color=GRID, lw=0.5, zorder=0)
save(fig, "fig_governance_matrix")
