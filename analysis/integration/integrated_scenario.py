"""Paper 2 revision (Dec 2026) — integrated scenario: sensor replay -> live prediction -> alert -> regulator action on chain.

What it does, in order:
  1. Trains the Random Forest of Section 5.1 (same features and settings) on every shipment EXCEPT the replayed
     route: the replayed batch and the other batches that follow the same route template are all held out, so the
     model has never seen this route.
  2. Replays the held-out batch's readings one at a time, in time order. Each reading is scored as it arrives
     (live inference, timed). An alert is raised when K consecutive readings are classified as an excursion.
  3. On the alert, sends the regulator's quarantine request to the v3 backend with the EDA role token.
     The backend signs with the EDA key and the contract records the quarantine on chain.
  4. Tries to deliver the quarantined batch with the distributor's token (must be rejected by the contract),
     and reads the batch status back from the chain.
Everything is written to integrated_v3_results.json. Tokens and keys are read from backend/.env and never printed.

Run (from the project root, venv active, backend running on localhost:3000, after integrated_setup_v3.cjs):
    python3 paper2/scripts/integrated_scenario.py
Options: --batch batch003  --k 3  --delay 0  (seconds to wait between readings; 0 = as fast as possible)
"""
import argparse, json, os, time, urllib.request, urllib.error
from datetime import datetime, timezone
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
ap.add_argument("--batch", default="batch003")
ap.add_argument("--k", type=int, default=3)
ap.add_argument("--delay", type=float, default=0.0)
ap.add_argument("--api", default="http://localhost:3000")
args = ap.parse_args()
R = args.root
now = lambda: datetime.now(timezone.utc).isoformat()

# ---------- tokens from backend/.env (values are never printed)
def read_env(path):
    env = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); env[k.strip()] = v.strip().strip('"').strip("'")
    return env
env = read_env(os.path.join(R, "backend", ".env"))
TOK = {"EDA": env.get("EDA_API_TOKEN", ""), "Distributor": env.get("DISTRIBUTOR_API_TOKEN", "")}
assert all(TOK.values()), "EDA_API_TOKEN and DISTRIBUTOR_API_TOKEN must be set in backend/.env"

def api(method, route, role=None, body=None):
    req = urllib.request.Request(args.api + route, method=method, data=json.dumps(body or {}).encode() if method == "POST" else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + TOK[role]} if role else {})})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, json.loads(r.read().decode()), time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}"), time.perf_counter() - t0

setup = json.load(open(os.path.join(R, "blockchain", "integrated_setup_v3.json")))
BATCH_ON_CHAIN = setup["batchId"]
code, st, _ = api("GET", f"/api/batch/{BATCH_ON_CHAIN}/status")
assert code == 200 and st["stageIndex"] == 2 and not st["quarantined"], f"batch {BATCH_ON_CHAIN} is not in the expected state: {st}"

# ---------- data and features (as in Section 5.1)
df = pd.read_csv(os.path.join(R, "datasets", "vaccine_sensor_cleaned.csv")); df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values(["batch_id", "timestamp"]).reset_index(drop=True)
g = df.groupby("batch_id")
df["temp_rolling_mean_3"] = g["temperature_celsius"].transform(lambda x: x.rolling(3, min_periods=1).mean())
df["temp_change_rate"] = g["temperature_celsius"].transform(lambda x: x.diff().fillna(0))
df["humidity_rolling_mean_3"] = g["humidity_percent"].transform(lambda x: x.rolling(3, min_periods=1).mean())
hop = pd.get_dummies(df["current_hop"], prefix="hop").astype(float)
FEAT = ["temperature_celsius", "humidity_percent", "temp_rolling_mean_3", "temp_change_rate", "humidity_rolling_mean_3"]
X = pd.concat([df[FEAT].astype(float), hop], axis=1)
y = df["is_anomaly"].astype(int).values

size = df.groupby("batch_id")["batch_id"].transform("size")
route_size = int(size[df["batch_id"] == args.batch].iloc[0])
held = sorted(df.loc[size == route_size, "batch_id"].unique())          # the replayed route, all its batches
train = ~df["batch_id"].isin(held)
model = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1)
t0 = time.perf_counter(); model.fit(X[train], y[train]); train_s = time.perf_counter() - t0
print(f"Model trained on {df.loc[train, 'batch_id'].nunique()} batches ({int(train.sum())} readings); held-out route: {held}")

# ---------- replay
rep = df.index[df["batch_id"] == args.batch]
Xr, yr, ts, hops = X.loc[rep], y[rep], df.loc[rep, "timestamp"].values, df.loc[rep, "current_hop"].values
onset = int(np.argmax(yr)) if yr.any() else None
preds, probs, lat = [], [], []
run, alert_at = 0, None
for i in range(len(rep)):
    t1 = time.perf_counter(); p = float(model.predict_proba(Xr.iloc[[i]])[0, 1]); lat.append((time.perf_counter() - t1) * 1000)
    probs.append(p); preds.append(int(p >= 0.5))
    run = run + 1 if preds[-1] else 0
    if alert_at is None and run >= args.k:
        alert_at = i
        alert_wall = now()
        print(f"ALERT at reading {i} ({str(ts[i])[:16]}, hop {hops[i]}), p={p:.3f} -> requesting quarantine of batch #{BATCH_ON_CHAIN}")
        qcode, qres, qsec = api("POST", f"/api/batch/{BATCH_ON_CHAIN}/quarantine", "EDA")
        print(f"  quarantine: HTTP {qcode} in {qsec:.1f} s  tx {qres.get('txHash')}")
        dcode, dres, _ = api("POST", f"/api/batch/{BATCH_ON_CHAIN}/advance", "Distributor")
        print(f"  delivery attempt while quarantined: HTTP {dcode} ({dres.get('error', dres.get('message'))})")
        scode, sres, _ = api("GET", f"/api/batch/{BATCH_ON_CHAIN}/status")
    if args.delay:
        time.sleep(args.delay)

preds, yr_ = np.array(preds), yr
pre = slice(0, onset) if onset is not None else slice(0, len(yr))
out = {
    "generatedAt": now(), "contractAddress": setup["contractAddress"], "chainId": setup["chainId"], "batchOnChain": BATCH_ON_CHAIN,
    "setupSteps": setup["steps"],
    "model": {"type": "RandomForest(200 trees, max depth 10, balanced)", "features": list(X.columns),
              "train_batches": int(df.loc[train, "batch_id"].nunique()), "train_readings": int(train.sum()),
              "held_out_route_batches": held, "train_seconds": round(train_s, 2)},
    "replay": {"dataset_batch": args.batch, "readings": int(len(rep)), "hops": list(pd.unique(hops)),
               "label_onset_index": onset, "label_onset_time": str(ts[onset])[:19] if onset is not None else None,
               "alert_rule": f"{args.k} consecutive readings with p >= 0.5",
               "alert_index": alert_at, "alert_time_in_data": str(ts[alert_at])[:19] if alert_at is not None else None,
               "alert_hop": hops[alert_at] if alert_at is not None else None,
               "detection_delay_readings": (alert_at - onset) if (alert_at is not None and onset is not None) else None,
               "detection_delay_hours_in_data": round((pd.Timestamp(ts[alert_at]) - pd.Timestamp(ts[onset])).total_seconds() / 3600, 1)
                   if (alert_at is not None and onset is not None) else None,
               "false_positive_readings_before_onset": int(preds[pre].sum()), "readings_before_onset": int(len(preds[pre])),
               "recall_after_onset": round(float(preds[onset:].mean()), 4) if onset is not None else None,
               "inference_ms": {"median": round(float(np.median(lat)), 2), "p95": round(float(np.percentile(lat, 95)), 2)}},
}
if alert_at is not None:
    out["regulatorAction"] = {"alertWallClockUTC": alert_wall, "quarantine": {"http": qcode, "seconds_to_confirmed_receipt": round(qsec, 2), **qres},
                              "deliveryAttemptWhileQuarantined": {"http": dcode, **dres},
                              "statusAfter": sres}
path = os.path.join(R, "paper2", "results"); os.makedirs(path, exist_ok=True)
json.dump(out, open(os.path.join(path, "integrated_v3_results.json"), "w"), indent=2, default=str)
print(json.dumps({k: out["replay"][k] for k in ["label_onset_index", "alert_index", "detection_delay_readings", "detection_delay_hours_in_data",
                                                 "false_positive_readings_before_onset", "recall_after_onset", "inference_ms"]}, indent=1))
print("Saved paper2/results/integrated_v3_results.json")
