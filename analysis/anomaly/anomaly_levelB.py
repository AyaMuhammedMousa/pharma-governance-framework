"""Paper 2 – Level B anomaly-detection experiment.
Same features and Random Forest settings as datasets/train_evaluate_anomaly_supervised.py.
Adds: (1) baselines (temperature rule, logistic regression, gradient boosting, Isolation Forest),
(2) batch-grouped 5-fold cross-validation (no batch appears in both train and test),
(3) label diagnostics (what the dataset's label actually encodes).
Usage: python3 -I anomaly_levelB.py <vaccine_sensor_cleaned.csv> <vaccine_temp_logging.csv> <out.json>
"""
import sys, json, warnings
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier, IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import train_test_split, GroupKFold
from sklearn.metrics import (roc_auc_score, average_precision_score, precision_score, recall_score,
                             f1_score, balanced_accuracy_score, confusion_matrix)
warnings.filterwarnings("ignore")
CLEAN, RAW, OUT = sys.argv[1:4]

df = pd.read_csv(CLEAN); df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values(["batch_id", "timestamp"]).reset_index(drop=True)
g = df.groupby("batch_id")
df["temp_rolling_mean_3"] = g["temperature_celsius"].transform(lambda x: x.rolling(3, min_periods=1).mean())
df["temp_change_rate"] = g["temperature_celsius"].transform(lambda x: x.diff().fillna(0))
df["humidity_rolling_mean_3"] = g["humidity_percent"].transform(lambda x: x.rolling(3, min_periods=1).mean())
X = pd.concat([df[["temperature_celsius", "humidity_percent", "temp_rolling_mean_3", "temp_change_rate",
                   "humidity_rolling_mean_3"]], pd.get_dummies(df["current_hop"], prefix="hop")], axis=1).astype(float)
y = df["is_anomaly"].astype(int).values
groups = df["batch_id"].values

def models():
    return {
        "RandomForest": RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1),
        "LogisticRegression": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)),
        "GradientBoosting": HistGradientBoostingClassifier(class_weight="balanced", random_state=42),
    }

def scores(yt, prob, pred):
    tn, fp, fn, tp = confusion_matrix(yt, pred, labels=[0, 1]).ravel()
    out = {"balanced_accuracy": balanced_accuracy_score(yt, pred), "precision": precision_score(yt, pred, zero_division=0),
           "recall": recall_score(yt, pred), "f1": f1_score(yt, pred), "fpr": fp / (fp + tn) if fp + tn else 0.0,
           "prevalence": float(np.mean(yt))}
    if prob is not None and len(np.unique(yt)) == 2:
        out["roc_auc"] = roc_auc_score(yt, prob); out["pr_auc"] = average_precision_score(yt, prob)
    return {k: round(float(v), 4) for k, v in out.items()}

def rule(Xp):  # pharmacopoeial 2–8 °C refrigeration band applied to the room temperature reading
    return (~Xp["temperature_celsius"].between(2, 8)).astype(int).values

def iforest(Xtr, ytr, Xte):
    m = IsolationForest(n_estimators=200, contamination=float(np.mean(ytr)), random_state=42).fit(Xtr)
    s = -m.score_samples(Xte)
    return s, (m.predict(Xte) == -1).astype(int)

def run(Xtr, ytr, Xte, yte):
    res = {}
    for name, m in models().items():
        m.fit(Xtr, ytr); p = m.predict_proba(Xte)[:, 1]
        res[name] = scores(yte, p, (p >= 0.5).astype(int))
    s, pred = iforest(Xtr, ytr, Xte); res["IsolationForest"] = scores(yte, s, pred)
    res["Rule_temp_outside_2_8C"] = scores(yte, None, rule(Xte))
    return res

# (A) original protocol: stratified random 70/30 split of readings
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=42, stratify=y)
random_split = run(Xtr, ytr, Xte, yte)

# (B) batch-grouped 5-fold CV: every batch is entirely in train or entirely in test
folds = []
for k, (tr, te) in enumerate(GroupKFold(n_splits=5).split(X, y, groups)):
    r = run(X.iloc[tr], y[tr], X.iloc[te], y[te]); r["fold"] = k + 1
    r["test_batches"] = int(len(np.unique(groups[te]))); folds.append(r)
names = [n for n in random_split]
grouped = {}
for n in names:
    keys = [k for k in folds[0][n] if k != "prevalence"]
    grouped[n] = {k: {"mean": round(float(np.mean([f[n][k] for f in folds if k in f[n]])), 4),
                      "sd": round(float(np.std([f[n][k] for f in folds if k in f[n]], ddof=1)), 4)} for k in keys}

# (C) label diagnostics from the raw file
raw = pd.read_csv(RAW); raw["date"] = pd.to_datetime(raw["date"], format="mixed")
raw = raw.sort_values(["batch_id", "date"]); lab = raw["out_of_bound_temperature_hours"] > 0
diag = {
    "label_definition": "is_anomaly = out_of_bound_temperature_hours > 0 (prepare_vaccine_sensor_data.py)",
    "label_is_cumulative_state": {
        "batches_where_counter_never_decreases": round(float(raw.groupby("batch_id")["out_of_bound_temperature_hours"].apply(lambda s: (s.diff().fillna(0) >= 0).all()).mean()), 3),
        "batches_where_label_never_returns_to_normal": round(float(raw.groupby("batch_id")["out_of_bound_temperature_hours"].apply(lambda s: ((s > 0).astype(int).diff().fillna(0) >= 0).all()).mean()), 3)},
    "thermal_shipper_temp_mean": {"label_0": round(float(raw.loc[~lab, "thermal_shipper_temp_reading"].mean()), 1), "label_1": round(float(raw.loc[lab, "thermal_shipper_temp_reading"].mean()), 1)},
    "room_temp_mean (model feature)": {"label_0": round(float(raw.loc[~lab, "room_temp_reading"].mean()), 1), "label_1": round(float(raw.loc[lab, "room_temp_reading"].mean()), 1)},
    "room_humidity_mean (model feature)": {"label_0": round(float(raw.loc[~lab, "room_humidity_reading"].mean()), 1), "label_1": round(float(raw.loc[lab, "room_humidity_reading"].mean()), 1)},
    "share_of_label_1_readings_with_room_temp_in_2_8C": round(float(raw.loc[lab, "room_temp_reading"].between(2, 8).mean()), 3),
    "n_batches": int(raw["batch_id"].nunique()),
}
json.dump({"random_split_70_30": random_split, "batch_grouped_5fold": {"mean_sd": grouped, "folds": folds},
           "label_diagnostics": diag}, open(OUT, "w"), indent=2)
show = lambda d: {k: d.get(k) for k in ["balanced_accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc"]}
print("RANDOM SPLIT"); [print(f"  {n:24s}", show(v)) for n, v in random_split.items()]
print("GROUPED 5-FOLD (mean±sd)")
for n, v in grouped.items(): print(f"  {n:24s}", {k: f"{v[k]['mean']:.3f}±{v[k]['sd']:.3f}" for k in ["balanced_accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc"] if k in v})
print(json.dumps(diag, indent=1))
