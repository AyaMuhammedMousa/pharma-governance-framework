"""Paper 2 – anomaly-detection ablation (revision, Dec 2026).
Same data, features, Random Forest settings and batch-grouped 5-fold CV as anomaly_levelB.py.
Question: which feature groups carry the signal? Groups:
  temperature = room temperature, its 3-reading rolling mean, its change rate
  humidity    = room humidity, its 3-reading rolling mean
  hop         = one-hot logistics hop
Runs each group alone, all features, and all features minus each group.
Also: a stricter leave-one-route-out check. Batches in the dataset follow a small number of route templates
(same length, same hops, same label onset, different readings); batches with the same number of readings are
treated as one route and held out together, so no route seen in training appears in testing.
Usage: python3 -I anomaly_ablation.py <vaccine_sensor_cleaned.csv> <out.json>
"""
import sys, json, warnings
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold
from sklearn.metrics import (roc_auc_score, average_precision_score, precision_score, recall_score,
                             f1_score, balanced_accuracy_score)
warnings.filterwarnings("ignore")
CLEAN, OUT = sys.argv[1:3]

df = pd.read_csv(CLEAN); df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values(["batch_id", "timestamp"]).reset_index(drop=True)
g = df.groupby("batch_id")
df["temp_rolling_mean_3"] = g["temperature_celsius"].transform(lambda x: x.rolling(3, min_periods=1).mean())
df["temp_change_rate"] = g["temperature_celsius"].transform(lambda x: x.diff().fillna(0))
df["humidity_rolling_mean_3"] = g["humidity_percent"].transform(lambda x: x.rolling(3, min_periods=1).mean())
hop = pd.get_dummies(df["current_hop"], prefix="hop").astype(float)
G = {"temperature": df[["temperature_celsius", "temp_rolling_mean_3", "temp_change_rate"]].astype(float),
     "humidity": df[["humidity_percent", "humidity_rolling_mean_3"]].astype(float),
     "hop": hop}
y = df["is_anomaly"].astype(int).values
groups = df["batch_id"].values
splits = list(GroupKFold(n_splits=5).split(df, y, groups))

def cv(X):
    per = []
    for tr, te in splits:
        m = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1)
        m.fit(X.iloc[tr], y[tr]); p = m.predict_proba(X.iloc[te])[:, 1]; pred = (p >= 0.5).astype(int)
        per.append({"balanced_accuracy": balanced_accuracy_score(y[te], pred),
                    "precision": precision_score(y[te], pred, zero_division=0), "recall": recall_score(y[te], pred),
                    "f1": f1_score(y[te], pred), "roc_auc": roc_auc_score(y[te], p), "pr_auc": average_precision_score(y[te], p)})
    return {k: {"mean": round(float(np.mean([f[k] for f in per])), 4), "sd": round(float(np.std([f[k] for f in per], ddof=1)), 4)}
            for k in per[0]}

configs = {"all features": list(G)}
for k in G:
    configs[f"{k} only"] = [k]
for k in G:
    configs[f"all minus {k}"] = [x for x in G if x != k]
res = {}
for name, gs in configs.items():
    X = pd.concat([G[x] for x in gs], axis=1)
    res[name] = {"groups": gs, "n_features": int(X.shape[1]), **cv(X)}
    r = res[name]
    print(f"{name:22s} BalAcc {r['balanced_accuracy']['mean']:.3f}±{r['balanced_accuracy']['sd']:.3f}  "
          f"Rec {r['recall']['mean']:.3f}  Prec {r['precision']['mean']:.3f}  ROC {r['roc_auc']['mean']:.3f}  PR {r['pr_auc']['mean']:.3f}")
# ---- leave-one-route-out (all features)
from sklearn.model_selection import LeaveOneGroupOut
n_by_batch = df.groupby("batch_id")["batch_id"].transform("size")
route = n_by_batch.rank(method="dense").astype(int).values
Xall = pd.concat([G[x] for x in G], axis=1)
lor = []
for tr, te in LeaveOneGroupOut().split(Xall, y, route):
    m = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1)
    m.fit(Xall.iloc[tr], y[tr]); p = m.predict_proba(Xall.iloc[te])[:, 1]; pred = (p >= 0.5).astype(int)
    lor.append({"route": int(route[te[0]]), "batches": int(len(np.unique(groups[te]))), "readings": int(len(te)),
                "balanced_accuracy": round(balanced_accuracy_score(y[te], pred), 4), "recall": round(recall_score(y[te], pred), 4),
                "precision": round(precision_score(y[te], pred, zero_division=0), 4), "roc_auc": round(roc_auc_score(y[te], p), 4),
                "pr_auc": round(average_precision_score(y[te], p), 4)})
lor_sum = {k: {"mean": round(float(np.mean([r[k] for r in lor])), 4), "sd": round(float(np.std([r[k] for r in lor], ddof=1)), 4),
               "min": round(float(np.min([r[k] for r in lor])), 4), "max": round(float(np.max([r[k] for r in lor])), 4)}
           for k in ["balanced_accuracy", "recall", "precision", "roc_auc", "pr_auc"]}
print("leave-one-route-out:", {k: v["mean"] for k, v in lor_sum.items()}, "routes:", len(lor))
json.dump({"protocol": "Random Forest (200 trees, max depth 10, balanced), batch-grouped 5-fold CV, threshold 0.5",
           "feature_groups": {k: list(v.columns) for k, v in G.items()}, "results": res,
           "leave_one_route_out": {"routes": len(lor), "per_route": lor, "summary": lor_sum}}, open(OUT, "w"), indent=2)
