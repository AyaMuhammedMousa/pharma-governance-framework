"""Paper 2 – Level B forecasting experiment.
Same data, split and Prophet settings as datasets/evaluate_forecast_real.py (N02BE, 30-day horizon,
4 expanding rolling-origin windows, MASE scale = in-sample naive MAE of each window's training data).
Adds: (1) Naive and Seasonal-naive on ALL 4 windows, (2) ETS and SARIMA baselines,
(3) Diebold–Mariano tests (HLN-corrected, Newey–West variance) on the pooled 120 daily errors.
Revision (Dec 2026): category given as third argument, so the same protocol runs on all 8 ATC categories.
Usage: python3 -I forecast_category.py <salesdaily.csv> <out.json> <ATC column>
"""
import sys, json, warnings, itertools, logging
import numpy as np, pandas as pd
from scipy import stats
from prophet import Prophet
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")
logging.getLogger("cmdstanpy").setLevel(logging.ERROR)
logging.getLogger("prophet").setLevel(logging.ERROR)

CSV, OUT, CAT = sys.argv[1], sys.argv[2], sys.argv[3]
H, P, NW = 30, 7, 4

df = pd.read_csv(CSV)[["datum", CAT]].rename(columns={"datum": "ds", CAT: "y"})
df["ds"] = pd.to_datetime(df["ds"], format="mixed")
df = df.sort_values("ds").reset_index(drop=True)
y_all = df["y"].values.astype(float)
n = len(df)

def metrics(a, f, train):
    a, f = np.asarray(a, float), np.asarray(f, float)
    mae = np.mean(np.abs(a - f))
    den = (np.abs(a) + np.abs(f)) / 2
    return {
        "MAE": mae, "RMSE": float(np.sqrt(np.mean((a - f) ** 2))),
        "SMAPE": float(np.mean(np.where(den == 0, 0, np.abs(a - f) / den)) * 100),
        "WAPE": float(np.sum(np.abs(a - f)) / np.sum(np.abs(a)) * 100),
        "Bias": float(np.mean(f - a)),
        "MASE": float(mae / np.mean(np.abs(np.diff(train)))),
    }

def f_naive(tr): return np.full(H, tr[-1])
def f_snaive(tr): return np.tile(tr[-P:], int(np.ceil(H / P)))[:H]

def f_prophet(train_df):
    m = Prophet(yearly_seasonality=True, weekly_seasonality=True, daily_seasonality=False)
    m.fit(train_df)
    return m.predict(m.make_future_dataframe(periods=H)).tail(H)["yhat"].values

def f_ets(tr):
    # additive damped trend + additive weekly seasonality (standard ETS(A,Ad,A) specification)
    fit = ExponentialSmoothing(tr, trend="add", damped_trend=True, seasonal="add",
                               seasonal_periods=P, initialization_method="estimated").fit(optimized=True)
    return fit.forecast(H), "ETS(A,Ad,A), m=7"

def f_sarima(tr):
    # small AIC grid on the training data only (no test information used)
    best = None
    for p, q, Pp, Q in itertools.product([0, 1, 2], [0, 1, 2], [0, 1], [0, 1]):
        try:
            r = SARIMAX(tr, order=(p, 1, q), seasonal_order=(Pp, 0, Q, P),
                        enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
            if best is None or r.aic < best[0]:
                best = (r.aic, (p, 1, q), (Pp, 0, Q, P), r)
        except Exception:
            pass
    return best[3].forecast(H), f"SARIMA{best[1]}x{best[2]} (AIC-selected)"

def dm_test(e1, e2, lag, h=1):
    """DM test on absolute-error loss; d = |e1| - |e2| (negative mean => model 1 more accurate).
    Newey–West long-run variance + Harvey–Leybourne–Newbold small-sample correction."""
    d = np.abs(e1) - np.abs(e2); T = len(d); dbar = d.mean(); dc = d - dbar
    gamma = [np.sum(dc[k:] * dc[:T - k]) / T for k in range(lag + 1)]
    lrv = gamma[0] + 2 * sum((1 - k / (lag + 1)) * gamma[k] for k in range(1, lag + 1))
    dm = dbar / np.sqrt(lrv / T)
    hln = dm * np.sqrt((T + 1 - 2 * h + h * (h - 1) / T) / T)
    p = 2 * (1 - stats.t.cdf(abs(hln), df=T - 1))
    return {"mean_loss_diff": float(dbar), "DM_HLN": float(hln), "p_value": float(p), "T": T, "nw_lag": lag}

models = ["Naive", "SeasonalNaive", "Prophet", "ETS", "SARIMA"]
windows, errors, specs = [], {m: [] for m in models}, {}
for w, off in enumerate([H * k for k in range(NW, 0, -1)], start=1):
    te = n - off
    tr_df, test = df.iloc[:te], df.iloc[te:te + H]
    tr, a = y_all[:te], test["y"].values
    preds = {"Naive": f_naive(tr), "SeasonalNaive": f_snaive(tr), "Prophet": f_prophet(tr_df)}
    preds["ETS"], specs[f"ETS_W{w}"] = f_ets(tr)
    preds["SARIMA"], specs[f"SARIMA_W{w}"] = f_sarima(tr)
    row = {"window": w, "test_start": str(test["ds"].iloc[0].date()), "test_end": str(test["ds"].iloc[-1].date()),
           "train_days": int(te)}
    for m in models:
        row[m] = {k: round(v, 4) for k, v in metrics(a, preds[m], tr).items()}
        errors[m].extend(list(a - preds[m]))
    windows.append(row)
    print(f"{CAT} W{w}: " + "  ".join(f"{m}={row[m]['MASE']:.3f}" for m in models), flush=True)

summary = {m: {k: round(float(np.mean([r[m][k] for r in windows])), 4) for k in ["MAE", "RMSE", "SMAPE", "WAPE", "MASE", "Bias"]}
           for m in models}
for m in models:
    summary[m]["MASE_sd"] = round(float(np.std([r[m]["MASE"] for r in windows], ddof=1)), 4)
    summary[m]["windows_MASE_below_1"] = int(sum(r[m]["MASE"] < 1 for r in windows))

lag = int(np.floor(4 * (len(errors["Prophet"]) / 100) ** (2 / 9)))
dm = {f"Prophet_vs_{m}": dm_test(np.array(errors["Prophet"]), np.array(errors[m]), lag) for m in models if m != "Prophet"}
# sensitivity: forecasts are 1- to 30-step-ahead from one origin per window, so errors within a window are
# serially correlated up to lag 29; this variant uses a Newey-West lag of 29 and the HLN correction for h = 30
dm_h30 = {f"Prophet_vs_{m}": dm_test(np.array(errors["Prophet"]), np.array(errors[m]), H - 1, h=H) for m in models if m != "Prophet"}

json.dump({"category": CAT, "note": "Same protocol as forecast_levelB.py, applied per ATC category",
           "windows": windows, "mean_across_windows": summary, "diebold_mariano_abs_loss": dm, "diebold_mariano_abs_loss_h30": dm_h30,
           "errors": {m: [float(e) for e in errors[m]] for m in models}, "model_specs": specs},
          open(OUT, "w"), indent=2)
print(CAT, json.dumps({m: summary[m]["MASE"] for m in models}))
