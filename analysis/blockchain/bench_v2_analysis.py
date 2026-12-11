"""Analyse benchmark_results_v2.json (Sepolia, post-Glamsterdam) vs v1 (Sepolia, pre-Glamsterdam) and
local Hardhat (pre-Glamsterdam schedule = current mainnet rules). Usage: python3 -I bench_v2_analysis.py v2.json v1.json out.json"""
import sys, json, numpy as np
v2, v1 = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
OPS = ["createBatch", "approveBatch", "advanceStage", "markExpired", "markDisposed"]
det = v2["details"]
# local Hardhat run of the same v2 source (2026-11-20, pre-Glamsterdam gas schedule = current mainnet rules)
local = {"createBatch": 175690, "approveBatch": 49526, "advanceStage": 98516, "markExpired": 50645, "markDisposed": 33628}
v1g = {op: v1["operations"][op]["gasUsed"]["mean"] for op in ["createBatch", "approveBatch", "advanceStage"]}
res = {"per_operation": {}}
for op in OPS:
    t = np.array([d["confirmationTimeMs"] for d in det if d["operation"] == op]) / 1000
    g = v2["operations"][op]["gasUsed"]["mean"]
    res["per_operation"][op] = {
        "gas_sepolia_post_glamsterdam_v2": g, "gas_sepolia_pre_glamsterdam_v1": v1g.get(op),
        "gas_local_pre_glamsterdam": local[op], "gas_ratio_post_vs_pre": round(g / local[op], 2),
        "confirm_s_median": round(float(np.median(t)), 1), "confirm_s_iqr": [round(float(np.percentile(t, 25)), 1), round(float(np.percentile(t, 75)), 1)],
        "confirm_s_mean": round(float(t.mean()), 1), "n_over_60s": int((t > 60).sum())}
allt = np.array([d["confirmationTimeMs"] for d in det]) / 1000
res["all_100_tx"] = {"confirm_s_median": round(float(np.median(allt)), 1), "n_over_60s": int((allt > 60).sum()),
                     "n_within_30s": int((allt <= 30).sum()), "max_s": round(float(allt.max()), 1)}
life_post = sum(v2["operations"][op]["gasUsed"]["mean"] for op in OPS); life_pre = sum(local.values())
res["lifecycle_gas_5ops"] = {"post_glamsterdam": life_post, "pre_glamsterdam": life_pre, "ratio": round(life_post / life_pre, 2)}
res["sepolia_test_ETH_spent"] = round(float(v2["walletBalanceEth"]["before"]) - float(v2["walletBalanceEth"]["after"]), 6)
# mainnet cost scenarios (USD) — illustrative, reference values documented in the paper
ETH_USD = [1802, 2500]          # 19 Nov 2026, 06:00 ET (Fortune, US$1,801.95) and a higher reference
GWEI = [0.3, 1, 10]             # 2026 average base fee ≈0.27 gwei Jan–mid-Oct 2026 (Coin Alert News, 7 Nov 2026); 1 gwei; 10 gwei stress
res["mainnet_cost_usd_per_batch_lifecycle"] = {
    f"{sch}|{gw}gwei|${eth}": round(gas * gw * 1e-9 * eth, 4)
    for sch, gas in [("pre_glamsterdam", life_pre), ("post_glamsterdam", life_post)] for gw in GWEI for eth in ETH_USD}
json.dump(res, open(sys.argv[3], "w"), indent=2); print(json.dumps(res, indent=1))
