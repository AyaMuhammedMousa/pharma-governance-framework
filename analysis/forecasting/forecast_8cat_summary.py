"""Summarise the per-category forecasting runs (forecast_category.py) across the 8 ATC categories.
Usage: python3 -I forecast_8cat_summary.py <dir with <CAT>.json> <out.json>"""
import sys, json, glob, os
import numpy as np

D, OUT = sys.argv[1:3]
M = ["Naive", "SeasonalNaive", "Prophet", "ETS", "SARIMA"]
cats = {}
for f in sorted(glob.glob(os.path.join(D, "*.json"))):
    r = json.load(open(f)); c = r["category"]
    s = r["mean_across_windows"]
    mase = {m: s[m]["MASE"] for m in M}
    rank = {m: i + 1 for i, m in enumerate(sorted(M, key=lambda m: mase[m]))}
    cats[c] = {"MASE_mean": mase, "MASE_sd": {m: s[m]["MASE_sd"] for m in M}, "WAPE": {m: s[m]["WAPE"] for m in M},
               "windows_MASE_below_1": {m: s[m]["windows_MASE_below_1"] for m in M}, "rank": rank,
               "best": min(M, key=lambda m: mase[m]),
               "DM_p_Prophet_vs": {k.replace("Prophet_vs_", ""): round(v["p_value"], 4) for k, v in r["diebold_mariano_abs_loss"].items()},
               "DM_sign_Prophet_vs": {k.replace("Prophet_vs_", ""): ("Prophet better" if v["mean_loss_diff"] < 0 else "Prophet worse")
                                      for k, v in r["diebold_mariano_abs_loss"].items()}}
agg = {}
for m in M:
    agg[m] = {"mean_MASE_over_categories": round(float(np.mean([cats[c]["MASE_mean"][m] for c in cats])), 4),
              "mean_rank": round(float(np.mean([cats[c]["rank"][m] for c in cats])), 2),
              "categories_best": sum(cats[c]["best"] == m for c in cats),
              "mean_window_sd": round(float(np.mean([cats[c]["MASE_sd"][m] for c in cats])), 4),
              "windows_below_1_total": int(sum(cats[c]["windows_MASE_below_1"][m] for c in cats))}
sig = {}
for b in [m for m in M if m != "Prophet"]:
    better = [c for c in cats if cats[c]["DM_p_Prophet_vs"][b] < 0.05 and cats[c]["DM_sign_Prophet_vs"][b] == "Prophet better"]
    worse = [c for c in cats if cats[c]["DM_p_Prophet_vs"][b] < 0.05 and cats[c]["DM_sign_Prophet_vs"][b] == "Prophet worse"]
    sig[b] = {"Prophet significantly better (p<0.05)": better, "Prophet significantly worse (p<0.05)": worse}
json.dump({"categories": cats, "aggregate": agg, "dm_significance_counts": sig,
           "protocol": "4 expanding rolling-origin windows of 30 days per category; same settings as forecast_levelB.py"},
          open(OUT, "w"), indent=2)
for m in M:
    print(f"{m:14s}", agg[m])
print(json.dumps(sig, indent=1))
print({c: cats[c]["best"] for c in cats})
