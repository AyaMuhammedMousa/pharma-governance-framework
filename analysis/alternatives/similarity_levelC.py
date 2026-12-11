"""Paper 2 – Level C evaluation of the Product Similarity & Alternative-selection module.
The deployed scorer is S = 3·[same therapeutic class] + 1·[same manufacturer] + 0.5·derived_rating
(generate_real_catalog_and_recommendations.py). Its earlier evaluation (category match = 100 %) is
circular because category carries the largest weight. Here we evaluate against attributes the scorer
never sees: active ingredient, strength and dosage form (from catalog_cleaned_full.csv), plus price.
Usage: python3 -I similarity_levelC.py <catalog_cleaned_full.csv> <catalog_dashboard_sample.csv> <out.json>
"""
import sys, json
import numpy as np, pandas as pd

FULL, SAMPLE, OUT = sys.argv[1:4]
K, N_QUERY, SEED, N_RAND = 3, 2000, 42, 20
full = pd.read_csv(FULL)
full["primary_strength"] = full["primary_strength"].fillna("NA").astype(str)
full["dosage_form"] = full["dosage_form"].fillna("NA").astype(str)
full["primary_ingredient"] = full["primary_ingredient"].fillna("NA").astype(str)
sample_ids = pd.read_csv(SAMPLE)["product_id"].tolist()

def arrays(df):
    codes = {c: pd.factorize(df[c])[0] for c in ["therapeutic_class", "manufacturer", "primary_ingredient", "primary_strength", "dosage_form"]}
    return codes, df["derived_rating"].to_numpy(float), df["price_inr"].to_numpy(float), df["is_discontinued"].to_numpy(bool)

def scorer(name, codes, rating, q):
    c = codes
    if name == "deployed":            # 3·class + 1·manufacturer + 0.5·rating  (current module)
        return 3.0 * (c["therapeutic_class"] == c["therapeutic_class"][q]) + 1.0 * (c["manufacturer"] == c["manufacturer"][q]) + 0.5 * rating
    if name == "no_rating":           # ablation: drop the price-linked derived rating
        return 3.0 * (c["therapeutic_class"] == c["therapeutic_class"][q]) + 1.0 * (c["manufacturer"] == c["manufacturer"][q])
    if name == "ingredient_aware":    # proposed extension: active ingredient > strength > dosage form > class
        return (4.0 * (c["primary_ingredient"] == c["primary_ingredient"][q]) + 1.0 * (c["primary_strength"] == c["primary_strength"][q])
                + 0.5 * (c["dosage_form"] == c["dosage_form"][q]) + 1.0 * (c["therapeutic_class"] == c["therapeutic_class"][q]))
    raise ValueError(name)

def topk(score, q, rng):
    s = score.astype(float).copy(); s[q] = -np.inf
    # random tie-break (deterministic seed): ties are frequent with binary features
    jitter = rng.random(len(s)) * 1e-6
    return np.argsort(-(s + jitter))[:K]

def evaluate(df, query_idx, label):
    codes, rating, price, disc = arrays(df)
    rng = np.random.default_rng(SEED)
    methods = ["deployed", "no_rating", "ingredient_aware", "random_same_class", "random_global"]
    acc = {m: {"class": [], "ingr": [], "generic": [], "ingr_hit1": [], "price_ratio": [], "pricier": [], "disc": []} for m in methods}
    n = len(df)
    for q in query_idx:
        for m in methods:
            if m in ("random_same_class", "random_global"):
                pool = np.where(codes["therapeutic_class"] == codes["therapeutic_class"][q])[0] if m == "random_same_class" else np.arange(n)
                pool = pool[pool != q]
                picks = [rng.choice(pool, size=min(K, len(pool)), replace=False) for _ in range(N_RAND)]
            else:
                picks = [topk(scorer(m, codes, rating, q), q, rng)]
            for p in picks:
                same_i = codes["primary_ingredient"][p] == codes["primary_ingredient"][q]
                gen = same_i & (codes["primary_strength"][p] == codes["primary_strength"][q]) & (codes["dosage_form"][p] == codes["dosage_form"][q])
                a = acc[m]
                a["class"].append(np.mean(codes["therapeutic_class"][p] == codes["therapeutic_class"][q]))
                a["ingr"].append(np.mean(same_i)); a["generic"].append(np.mean(gen)); a["ingr_hit1"].append(float(same_i[0]))
                a["price_ratio"].extend(list(price[p] / price[q])); a["pricier"].append(np.mean(price[p] > price[q]))
                a["disc"].append(np.mean(disc[p]))
    out = {}
    for m, a in acc.items():
        out[m] = {"same_class_at3_pct": round(100 * np.mean(a["class"]), 1),
                  "same_active_ingredient_at3_pct": round(100 * np.mean(a["ingr"]), 1),
                  "same_ingredient_hit_at1_pct": round(100 * np.mean(a["ingr_hit1"]), 1),
                  "generic_equivalent_at3_pct": round(100 * np.mean(a["generic"]), 1),
                  "median_price_ratio_suggested_over_query": round(float(np.median(a["price_ratio"])), 2),
                  "pct_suggestions_pricier_than_query": round(100 * np.mean(a["pricier"]), 1),
                  "pct_suggestions_discontinued": round(100 * np.mean(a["disc"]), 2)}
    print(f"\n== {label} (pool={n:,}, queries={len(query_idx):,}) ==")
    for m, v in out.items(): print(f"  {m:18s}", v)
    return {"pool_size": int(n), "n_queries": int(len(query_idx)), "results": out}

# (A) the deployed 100-product dashboard catalogue (pool = 100, every product is a query)
dash = full[full["product_id"].isin(sample_ids)].reset_index(drop=True)
res_A = evaluate(dash, np.arange(len(dash)), "A: deployed 100-product catalogue")
# (B) scale test: 2,000 random queries against the full 104,704-product catalogue
qB = np.random.default_rng(SEED).choice(len(full), size=N_QUERY, replace=False)
res_B = evaluate(full, qB, "B: full catalogue")

# rating–price link (why the deployed scorer favours pricier items)
pp = full.groupby("therapeutic_class")["price_inr"].rank(pct=True)
diag = {"spearman_derived_rating_vs_within_class_price_percentile": round(float(pd.Series(full["derived_rating"]).corr(pp, method="spearman")), 3),
        "derived_rating_formula": "3.0 + 0.8·[not discontinued] + (0.3 if single ingredient else 0.1) + 0.7·within-class price percentile + U(−0.2, 0.2) (clean_catalog.py)",
        "n_therapeutic_classes": int(full["therapeutic_class"].nunique()), "n_primary_ingredients": int(full["primary_ingredient"].nunique())}
print(json.dumps(diag, indent=1))
json.dump({"A_deployed_100_catalogue": res_A, "B_full_catalogue_2000_queries": res_B, "diagnostics": diag,
           "notes": {"k": K, "seed": SEED, "random_baselines_draws_per_query": N_RAND,
                     "generic_equivalent": "same primary ingredient AND same primary strength AND same dosage form",
                     "ingredient_aware": "proposed extension; uses ingredient fields that are also the evaluation criterion, so it is an upper-bound illustration, not a fair competitor"}},
          open(OUT, "w"), indent=2)
