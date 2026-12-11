"""Fig (Paper 2 revision): the integrated scenario.
(a) Replay of dataset batch 003 with a model trained without its route: excursion probability per reading,
    label onset, alert (3 consecutive readings with p >= 0.5) and the on-chain quarantine (Sepolia block 12311788).
(b) The same detection step repeated on all 30 batches, each scored by a model trained without its route:
    detection delay in hours, or 'missed'.
Usage: python3 -I fig_integrated.py <vaccine_sensor_cleaned.csv> <integrated_all_routes.json> <out_prefix>
"""
import sys, json
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestClassifier

CSV, ALL, OUT = sys.argv[1:4]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5, "savefig.dpi": 600, "savefig.bbox": "tight",
                     "axes.spines.top": False, "axes.spines.right": False})
INK, MUTED, BLUE, GREEN, ORANGE, RED = "#0b0b0b", "#898781", "#2a78d6", "#1a8a4a", "#eb6834", "#c8331f"

df = pd.read_csv(CSV); df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values(["batch_id", "timestamp"]).reset_index(drop=True)
g = df.groupby("batch_id")
df["temp_rolling_mean_3"] = g["temperature_celsius"].transform(lambda x: x.rolling(3, min_periods=1).mean())
df["temp_change_rate"] = g["temperature_celsius"].transform(lambda x: x.diff().fillna(0))
df["humidity_rolling_mean_3"] = g["humidity_percent"].transform(lambda x: x.rolling(3, min_periods=1).mean())
X = pd.concat([df[["temperature_celsius", "humidity_percent", "temp_rolling_mean_3", "temp_change_rate",
                   "humidity_rolling_mean_3"]].astype(float), pd.get_dummies(df["current_hop"], prefix="hop").astype(float)], axis=1)
y = df["is_anomaly"].astype(int).values
size = df.groupby("batch_id")["batch_id"].transform("size")
held = size == int(size[df["batch_id"] == "batch003"].iloc[0])
m = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1).fit(X[~held], y[~held])
idx = df.index[df["batch_id"] == "batch003"]
p = m.predict_proba(X.loc[idx])[:, 1]; lab = y[idx]
onset = int(np.argmax(lab)); run = 0; alert = None
for i, v in enumerate(p >= 0.5):
    run = run + 1 if v else 0
    if run >= 3:
        alert = i; break

fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 2.7), gridspec_kw={"width_ratios": [1.35, 1]})
r = np.arange(len(p))
a.fill_between(r, 0, lab, color=ORANGE, alpha=0.12, lw=0, label="label: excursion")
a.plot(r, p, color=BLUE, lw=0.9, label="model probability")
a.axhline(0.5, color=MUTED, lw=0.6, ls=(0, (2, 2)))
a.axvline(onset, color=ORANGE, lw=0.9)
a.axvline(alert, color=GREEN, lw=1.1)
a.text(onset - 4, 1.04, f"label onset\n(reading {onset})", ha="right", va="bottom", color=ORANGE, fontsize=6.5)
a.text(alert + 4, 1.04, f"alert (reading {alert}) → EDA quarantine,\nSepolia block 12311788; delivery refused", ha="left", va="bottom", color=GREEN, fontsize=6.5)
a.set_xlim(0, len(p)); a.set_ylim(0, 1.25); a.set_yticks([0, 0.5, 1])
a.set_xlabel("Replayed reading (dataset batch 003, route unseen in training)"); a.set_ylabel("Excursion probability")
a.legend(loc="upper left", frameon=False, fontsize=6.3, bbox_to_anchor=(0.22, 0.82))
a.set_title("(a) One replay, linked to the contract", fontsize=7.5, loc="left")

res = json.load(open(ALL))
bt = pd.DataFrame(res["batches"]).sort_values(["route", "batch"]).reset_index(drop=True)
yy = np.arange(len(bt))
for i, row in bt.iterrows():
    if row["missed"]:
        b.plot([0, 0.6], [i, i], color=RED, lw=0); b.text(0.3, i, "missed", color=RED, va="center", fontsize=5.6)
    else:
        b.barh(i, row["delay_hours"], color=GREEN if row["batch"] == "batch003" else BLUE, height=0.7)
b.set_yticks(yy); b.set_yticklabels([f"R{r_} {b_[-3:]}" for r_, b_ in zip(bt["route"], bt["batch"])], fontsize=5.2)
b.invert_yaxis(); b.set_xlabel("Detection delay after label onset (h, in data time)")
b.set_title(f"(b) All routes: {res['summary']['detected']} of {res['summary']['batches']} detected, "
            f"{res['summary']['batches_with_false_alert_before_onset']} early false alerts", fontsize=7.5, loc="left")
b.tick_params(axis="y", length=0)
fig.tight_layout(w_pad=1.5)
for e in ("png", "pdf"):
    fig.savefig(f"{OUT}.{e}")
print("onset", onset, "alert", alert)
