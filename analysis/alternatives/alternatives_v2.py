"""
Pharmaceutical Product Similarity and Alternative-selection Decision-support Module — v2 (Nov 2026)

Why v2: the v1 scorer (3·same class + 1·same manufacturer + 0.5·derived rating) was no better than a
random same-class pick at finding a product with the same active ingredient, and favoured pricier
products because the derived rating rises with within-class price (Level C evaluation, Paper 2).

v2 follows the "scientific name" principle used by the Egyptian Drug Authority's alternatives service:
  Level 3  same active-ingredient set + same strength + same dosage form/route  ("generic equivalent")
  Level 2  same active-ingredient set + same dosage form/route, different strength
  Level 1  same active-ingredient set, different form/route
  Level 0  same therapeutic class only — shown ONLY as a fallback, explicitly flagged "for pharmacist review"
Within a level: discontinued products are excluded; candidates are ranked by unit price (cheapest first)
when a pack count is known, otherwise by pack price. The module is decision support: the pharmacist decides.

Usage (run from datasets/):
  python3 alternatives_v2.py catalog_cleaned_full.csv catalog_dashboard_sample.csv ../iot-simulation
  -> writes drug_catalog.json, recommendations.json (read by the dashboard) and alternatives_v2_summary.json
(load_egypt() is kept for a possible future run on Egyptian data; the 2026-11-21 decision is the Indian catalogue.)
"""
import sys, os, re, ast, json
import numpy as np, pandas as pd

LEVEL_LABEL = {3: "Same ingredient(s), strength and form", 2: "Same ingredient(s) and form, different strength",
               1: "Same ingredient(s), different form", 0: "Same therapeutic class only (pharmacist review)"}
K = 3

# ----------------------------------------------------------------------------- loaders
RELEASE_RE = re.compile(r"(?:\b|-|(?<=[A-Z])D)(SR|XR|ER|XL|CR|MR|PR|OD|LA|DR|EC|MUPS|RETARD|DSR|DXR)\b")  # case-sensitive: "Dr Reddys" is not delayed release
RELEASE_SUFFIX_RE = re.compile(r"-(?:D?SR|D?XR|ER|CR|MR|PR|OD|DR|XL|LA)\b", re.I)   # "Sarisom-Dsr", "Pan-dsr"
def release_type(name):
    """Modified-release products are not interchangeable with immediate-release ones.
    Inferred from the brand name (the source has no release-type field): a known limitation."""
    n = str(name)
    return "|MODIFIED-RELEASE" if (RELEASE_RE.search(n) or RELEASE_SUFFIX_RE.search(n)) else ""

NAME_STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?\s*(?:mg|mcg|g|iu|%|ml)?(?:\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|iu|%|ml)?)+)", re.I)
def n_strengths_in_name(name):
    """'Glicost MP 2mg/500mg/15mg' -> 3. Used to detect compositions truncated in the source data
    (the source records at most two ingredients for almost every product)."""
    best = 0
    for m in NAME_STRENGTH_RE.findall(str(name)):
        parts = [p for p in m.split("/") if re.search(r"\d", p)]
        if any(re.search(r"mg|mcg|g\b|iu|%", p, re.I) for p in parts): best = max(best, len(parts))
    return best

def load_indian(path):
    d = pd.read_csv(path)
    def parse(s):
        try: items = ast.literal_eval(s)
        except Exception: return "", ""
        items = sorted(items, key=lambda x: str(x.get("name") or "").strip().upper())
        names = [str(x.get("name") or "").strip().upper() for x in items]
        strengths = [str(x.get("strength") or "NA").strip().upper().replace(" ", "") for x in items]
        return "+".join(names), "+".join(strengths)
    comp = d["active_ingredients"].map(parse)
    out = pd.DataFrame({
        "id": d["product_id"], "name": d["brand_name"], "manufacturer": d["manufacturer"],
        "category": d["therapeutic_class"], "composition": [c[0] for c in comp], "strength": [c[1] for c in comp],
        "form": d["dosage_form"].fillna("NA").str.upper() + d["brand_name"].map(release_type), "price": d["price_inr"].astype(float),
        "pack_count": np.where(d["pack_unit"].isin(["strip", "units"]), d["pack_size"], np.nan),
        "discontinued": d["is_discontinued"].astype(bool), "currency": "INR", "rating": d["derived_rating"].astype(float)})
    n_ingr = out["composition"].str.count(r"\+") + 1
    out["composition_incomplete"] = d["brand_name"].map(n_strengths_in_name).values > n_ingr.values
    return out[out["composition"] != ""].reset_index(drop=True)

STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*)\s*(MG|MCG|µG|GM|G|IU|I\.U\.|%|MG/ML|MG/\d+\s*ML)(?![A-Z])", re.I)
COUNT_RE = re.compile(r"(\d+)\s*(?:F\.C\.|S\.R\.|E\.R\.|SCORED\s+|CHEWABLE\s+|EFF\.?\s+)?(TABS?\.?|TABLETS?|CAPS?\.?|CAPSULES?|SACHETS?|AMPS?\.?|AMPOULES?|VIALS?|SUPP\.?|SUPPOSITOR(?:Y|IES)|LOZENGES?)\b", re.I)
NON_MEDICINE = re.compile(r"SKIN CARE|HAIR CARE|MASSAGE|SOAP|COSMETIC|SHAMPOO|BABY CARE|ORAL CARE|BODY|SUN ?BLOCK|SUNSCREEN|MAKE ?UP|PERFUME|DEODORANT", re.I)

def norm_ingredient(x):
    x = re.sub(r"\(.*?\)", "", x.upper())                       # PARACETAMOL(ACETAMINOPHEN) -> PARACETAMOL
    x = re.sub(r"\d+(\.\d+)?\s*(MG|MCG|GM|G|IU|%|ML)\b", "", x)  # strip strengths written inside the scientific name
    return re.sub(r"\s+", " ", x).strip(" .,-")

def load_egypt(path):
    d = pd.read_csv(path).drop_duplicates()
    d = d[d["scientific_name"].notna() & ~d["drug_class"].fillna("").str.contains(NON_MEDICINE) & (d["route"] != "SOAP")
          & (d["drug_class"].fillna(".") != ".")]
    comp = d["scientific_name"].map(lambda s: "+".join(sorted({norm_ingredient(p) for p in str(s).split("+") if norm_ingredient(p)})))
    def strength(row):
        m = STRENGTH_RE.findall(row["commercial_name_en"]) or STRENGTH_RE.findall(str(row["scientific_name"]))
        return "+".join(re.sub(r"\s+", "", a + b).upper() for a, b in m) if m else "UNSTATED"
    def count(n):
        m = COUNT_RE.search(n); return float(m.group(1)) if m else np.nan
    out = pd.DataFrame({
        "id": np.arange(len(d)), "name": d["commercial_name_en"].values, "name_ar": d["commercial_name_ar"].values,
        "manufacturer": d["manufacturer"].fillna("UNKNOWN").values, "category": d["drug_class"].values,
        "composition": comp.values, "strength": d.apply(strength, axis=1).values, "form": d["route"].values,
        "price": d["price_egp"].astype(float).values, "pack_count": d["commercial_name_en"].map(count).values,
        "discontinued": False, "currency": "EGP"})
    return out[out["composition"] != ""].reset_index(drop=True)

# ----------------------------------------------------------------------------- module
def build_index(df):
    return {"by_comp": df.groupby("composition").indices, "by_cat": df.groupby("category").indices}

def unit_price(df, idx):
    pc = df["pack_count"].to_numpy()[idx]; p = df["price"].to_numpy()[idx]
    return np.where(np.isfinite(pc) & (pc > 0), p / np.where(pc > 0, pc, 1), np.nan)

def alternatives(df, ix, q, k=K):
    """Return up to k alternatives for row q as a list of dicts, best match level first, cheapest first."""
    comp, strength, form, cat = df.at[q, "composition"], df.at[q, "strength"], df.at[q, "form"], df.at[q, "category"]
    inc = df["composition_incomplete"].to_numpy() if "composition_incomplete" in df else np.zeros(len(df), bool)
    cand = np.array([] if inc[q] else [i for i in ix["by_comp"].get(comp, []) if i != q and not inc[i]], dtype=int)
    cand = cand[~df["discontinued"].to_numpy()[cand]] if len(cand) else cand
    rows = []
    if len(cand):
        same_form = df["form"].to_numpy()[cand] == form
        known = (strength != "UNSTATED") and ("NA" not in strength.split("+"))
        same_str = (df["strength"].to_numpy()[cand] == strength) & known
        level = np.where(same_form & same_str, 3, np.where(same_form, 2, 1))
        up = unit_price(df, cand); price = df["price"].to_numpy()[cand]
        # sort: level desc, then unit price (known first), then pack price
        order = np.lexsort((price, np.where(np.isnan(up), np.inf, up), -level))
        rows = [(cand[o], int(level[o])) for o in order[:k]]
    if not rows:  # explicit fallback: same class, cheapest first, flagged for pharmacist review
        pool = np.array([i for i in ix["by_cat"].get(cat, []) if i != q], dtype=int)
        pool = pool[~df["discontinued"].to_numpy()[pool]] if len(pool) else pool
        rows = [(i, 0) for i in pool[np.argsort(df["price"].to_numpy()[pool])][:k]]
    out = []
    for i, lv in rows:
        r = df.loc[i]
        out.append({"id": int(r["id"]), "name": r["name"], "manufacturer": r["manufacturer"], "category": r["category"],
                    "composition": r["composition"], "strength": r["strength"], "form": r["form"],
                    "price": float(r["price"]), "match_level": lv, "match_label": LEVEL_LABEL[lv]})
    return out

# ----------------------------------------------------------------------------- evaluation helpers
def coverage_and_savings(df, ix, queries):
    lv_best, saving, cheaper = [], [], []
    for q in queries:
        alts = alternatives(df, ix, q)
        best = max((a["match_level"] for a in alts), default=-1); lv_best.append(best)
        eq = [a for a in alts if a["match_level"] == 3]
        if eq:
            qp, ap = df.at[q, "price"], min(a["price"] for a in eq)
            qc = df.at[q, "pack_count"]
            # compare like with like: unit price when both counts are known
            ac = [df.loc[df["id"] == a["id"], "pack_count"].iloc[0] for a in eq if a["price"] == ap][0]
            if np.isfinite(qc) and np.isfinite(ac) and qc > 0 and ac > 0: qp, ap = qp / qc, ap / ac
            saving.append(100 * (qp - ap) / qp); cheaper.append(ap < qp)
    lv = np.array(lv_best)
    return {"n_queries": int(len(queries)),
            "pct_with_level3_generic_equivalent": round(100 * np.mean(lv == 3), 1),
            "pct_best_level2": round(100 * np.mean(lv == 2), 1), "pct_best_level1": round(100 * np.mean(lv == 1), 1),
            "pct_fallback_class_only": round(100 * np.mean(lv == 0), 1), "pct_no_suggestion": round(100 * np.mean(lv == -1), 1),
            "among_level3: pct_cheapest_equivalent_cheaper_than_query": round(100 * np.mean(cheaper), 1) if cheaper else None,
            "among_level3: median_saving_pct": round(float(np.median(saving)), 1) if saving else None,
            "among_level3: iqr_saving_pct": [round(float(np.percentile(saving, 25)), 1), round(float(np.percentile(saving, 75)), 1)] if saving else None}

# ----------------------------------------------------------------------------- v1 (for comparison)
def v1_top3(df, q, rng):
    cat = df["category"].to_numpy(); man = df["manufacturer"].to_numpy(); r = df["rating"].to_numpy()
    s = 3.0 * (cat == cat[q]) + 1.0 * (man == man[q]) + 0.5 * r
    s = s + rng.random(len(s)) * 1e-6; s[q] = -np.inf
    return np.argsort(-s)[:K]

def compare_v1_v2(df, ix, queries, seed=42):
    rng = np.random.default_rng(seed); comp = df["composition"].to_numpy(); st = df["strength"].to_numpy(); fm = df["form"].to_numpy()
    uprice = np.where(np.isfinite(df["pack_count"]) & (df["pack_count"] > 0), df["price"] / df["pack_count"].where(df["pack_count"] > 0, 1), np.nan)
    res = {}
    for name in ["v1_deployed", "v2_ingredient_first"]:
        same_c, gen, pricier, disc = [], [], [], []
        for q in queries:
            idx = v1_top3(df, q, rng) if name == "v1_deployed" else np.array([np.where(df["id"].to_numpy() == a["id"])[0][0] for a in alternatives(df, ix, q)], dtype=int)
            if len(idx) == 0: continue
            known = "NA" not in str(st[q]).split("+")
            sc = comp[idx] == comp[q]; g = sc & (st[idx] == st[q]) & (fm[idx] == fm[q]) & known
            same_c.append(sc.mean()); gen.append(g.mean())
            qp = uprice[q] if np.isfinite(uprice[q]) else np.nan
            for j in idx:  # like-with-like price: unit price when both known, else pack price
                a, b = (uprice[j], uprice[q]) if np.isfinite(uprice[j]) and np.isfinite(qp) else (df.at[j, "price"], df.at[q, "price"])
                pricier.append(a > b)
            disc.append(df["discontinued"].to_numpy()[idx].mean())
        res[name] = {"same_full_composition_at3_pct": round(100 * np.mean(same_c), 1), "generic_equivalent_at3_pct": round(100 * np.mean(gen), 1),
                     "pct_suggestions_pricier_than_query": round(100 * np.mean(pricier), 1), "pct_suggestions_discontinued": round(100 * np.mean(disc), 2)}
    return res

# ----------------------------------------------------------------------------- main (Indian catalogue — chosen 2026-11-21)
if __name__ == "__main__":
    full_csv, sample_csv, out_dir = sys.argv[1:4]
    os.makedirs(out_dir, exist_ok=True)
    df = load_indian(full_csv); ix = build_index(df)
    queries = np.random.default_rng(42).choice(len(df), size=2000, replace=False)
    summary = {"catalogue": "Indian Pharmaceutical Products (Kaggle), cleaned", "n_products": int(len(df)),
               "pct_composition_incomplete_flagged": round(100 * float(df["composition_incomplete"].mean()), 2),
               "n_distinct_compositions": int(df["composition"].nunique()),
               "pct_pack_count_known": round(100 * float(np.mean(np.isfinite(df["pack_count"]))), 1),
               "v2_coverage_and_savings_2000_queries": coverage_and_savings(df, ix, queries),
               "v1_vs_v2_same_criteria_2000_queries": compare_v1_v2(df, ix, queries),
               "criteria": {"composition": "full active-ingredient set (all ingredients, not only the primary one)",
                            "generic_equivalent": "same full composition AND same (known) strengths AND same dosage form AND same release type (immediate vs modified)",
                            "price_comparison": "unit price when pack count known for both products, else pack price"}}
    # dashboard: same 100 products as before (continuity with chapter screenshots); alternatives searched in the full catalogue
    ids = pd.read_csv(sample_csv)["product_id"].tolist(); pos = {v: i for i, v in enumerate(df["id"].tolist())}
    sample = [pos[i] for i in ids if i in pos]
    cat = [{"drug_id": int(df.at[i, "id"]), "name": df.at[i, "name"], "category": df.at[i, "category"], "manufacturer": df.at[i, "manufacturer"],
            "price": float(df.at[i, "price"]), "rating": float(df.at[i, "rating"]), "composition": df.at[i, "composition"],
            "strength": df.at[i, "strength"], "form": df.at[i, "form"]} for i in sample]
    recs = [{"drug_id": int(df.at[i, "id"]), "drug_name": df.at[i, "name"], "composition": df.at[i, "composition"], "strength": df.at[i, "strength"],
             "form": df.at[i, "form"], "price": float(df.at[i, "price"]),
             "composition_incomplete": bool(df.at[i, "composition_incomplete"]),
             "recommended": [dict(a, drug_id=a["id"], rating=float(df.loc[df["id"] == a["id"], "rating"].iloc[0])) for a in alternatives(df, ix, i)]} for i in sample]
    lv = pd.Series([max((a["match_level"] for a in r["recommended"]), default=-1) for r in recs]).value_counts().sort_index(ascending=False)
    summary["dashboard_sample_100_best_level_counts"] = {int(k): int(v) for k, v in lv.items()}
    json.dump(cat, open(os.path.join(out_dir, "drug_catalog.json"), "w"), indent=2, ensure_ascii=False)
    json.dump(recs, open(os.path.join(out_dir, "recommendations.json"), "w"), indent=2, ensure_ascii=False)
    json.dump(summary, open(os.path.join(out_dir, "alternatives_v2_summary.json"), "w"), indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
