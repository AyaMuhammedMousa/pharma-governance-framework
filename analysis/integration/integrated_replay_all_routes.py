"""Paper 2 revision (Dec 2026) — the integrated scenario's detection step repeated on every route.
For each of the 10 route templates, a Random Forest (Section 5.1 settings) is trained on the other nine routes,
and every batch of the held-out route is replayed reading by reading with the alert rule of the on-chain run
(k consecutive readings with p >= 0.5). No transactions are sent: the on-chain step was shown once on Sepolia.
Per batch: label onset, first alert, detection delay (readings and hours in the data), whether the first alert
came before the onset (false alert), and whether no alert followed the onset (missed event).
Usage: python3 -I integrated_replay_all_routes.py <vaccine_sensor_cleaned.csv> <out.json> [k=3]
"""
import sys, json
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier

CSV, OUT = sys.argv[1], sys.argv[2]
K = int(sys.argv[3]) if len(sys.argv) > 3 else 3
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
route = size.rank(method="dense").astype(int)

batches = []
for r in sorted(route.unique()):
    tr = route != r
    m = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1).fit(X[tr], y[tr])
    for b in sorted(df.loc[route == r, "batch_id"].unique()):
        idx = df.index[df["batch_id"] == b]
        p = m.predict_proba(X.loc[idx])[:, 1]; pred = (p >= 0.5).astype(int)
        yt = y[idx]; ts = df.loc[idx, "timestamp"].values
        onset = int(np.argmax(yt)) if yt.any() else None
        run, alert = 0, None
        for i, v in enumerate(pred):
            run = run + 1 if v else 0
            if run >= K:
                alert = i; break
        # first alert at or after the onset (an alert before the onset is a false alert)
        run, alert_after = 0, None
        if onset is not None:
            for i in range(onset, len(pred)):
                run = run + 1 if pred[i] else 0
                if run >= K:
                    alert_after = i; break
        false_alert = alert is not None and onset is not None and alert < onset
        batches.append({"route": int(r), "batch": b, "readings": int(len(idx)), "onset": onset,
                        "first_alert": alert, "false_alert_before_onset": bool(false_alert),
                        "alert_after_onset": alert_after, "missed": alert_after is None,
                        "delay_readings": (alert_after - onset) if alert_after is not None else None,
                        "delay_hours": round((pd.Timestamp(ts[alert_after]) - pd.Timestamp(ts[onset])).total_seconds() / 3600, 1)
                                       if alert_after is not None else None,
                        "positive_share_after_onset": round(float(pred[onset:].mean()), 3) if onset is not None else None,
                        "positive_readings_before_onset": int(pred[:onset].sum()) if onset is not None else None})
dfb = pd.DataFrame(batches)
per_route = dfb.groupby("route").agg(batches=("batch", "size"), missed=("missed", "sum"),
                                     false_alerts=("false_alert_before_onset", "sum"),
                                     median_delay_h=("delay_hours", "median")).reset_index()
det = dfb[~dfb["missed"]]
summary = {"alert_rule": f"{K} consecutive readings with p >= 0.5", "batches": int(len(dfb)),
           "detected": int((~dfb["missed"]).sum()), "missed": int(dfb["missed"].sum()),
           "batches_with_false_alert_before_onset": int(dfb["false_alert_before_onset"].sum()),
           "delay_hours_median": float(det["delay_hours"].median()) if len(det) else None,
           "delay_hours_iqr": [float(det["delay_hours"].quantile(.25)), float(det["delay_hours"].quantile(.75))] if len(det) else None,
           "delay_hours_max": float(det["delay_hours"].max()) if len(det) else None,
           "routes_all_detected": int((per_route["missed"] == 0).sum()), "routes_none_detected": int((per_route["missed"] == per_route["batches"]).sum())}
json.dump({"summary": summary, "per_route": per_route.to_dict("records"), "batches": batches}, open(OUT, "w"), indent=2, default=str)
print(per_route.to_string(index=False)); print(json.dumps(summary, indent=1))
