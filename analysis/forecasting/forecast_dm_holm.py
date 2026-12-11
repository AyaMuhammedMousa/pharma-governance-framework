"""Holm-Bonferroni adjustment of the Diebold-Mariano p-values (Prophet vs each comparator, 8 categories = 32 tests),
for the h=1 variant (Newey-West lag 4) and the multi-step variant (lag 29, HLN h=30).
Usage: python3 -I forecast_dm_holm.py <dir with per-category json> <out.json>"""
import sys, json, os
D, OUT = sys.argv[1:3]
cats = ["M01AB", "M01AE", "N02BA", "N02BE", "N05B", "N05C", "R03", "R06"]
def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); m = len(ps); adj = [0] * m; run = 0
    for k, i in enumerate(order):
        run = max(run, min(1, (m - k) * ps[i])); adj[i] = run
    return adj
out = {}
for key in ("diebold_mariano_abs_loss", "diebold_mariano_abs_loss_h30"):
    rows = []
    for c in cats:
        r = json.load(open(os.path.join(D, f"{c}.json")))
        for comp, v in r[key].items():
            rows.append({"category": c, "comparison": comp, "mean_loss_diff": v.get("mean_loss_diff"), "stat": v.get("DM_HLN"), "p": v["p_value"]})
    adj = holm([x["p"] for x in rows])
    for x, a in zip(rows, adj): x["p_holm"] = a
    sig_raw = [x for x in rows if x["p"] < 0.05]; sig_holm = [x for x in rows if x["p_holm"] < 0.05]
    out[key] = {"tests": len(rows), "significant_uncorrected": len(sig_raw), "significant_holm": len(sig_holm),
                "significant_holm_list": [(x["category"], x["comparison"], round(x["p_holm"], 4), x["mean_loss_diff"]) for x in sig_holm], "rows": rows}
json.dump(out, open(OUT, "w"), indent=2)
for k, v in out.items():
    print(k, v["tests"], "raw sig", v["significant_uncorrected"], "holm sig", v["significant_holm"])
    for x in v["rows"]:
        if x["p"] < 0.05: print("   ", x["category"], x["comparison"], round(x["p"], 4), "holm", round(x["p_holm"], 4), "d", x["mean_loss_diff"])
