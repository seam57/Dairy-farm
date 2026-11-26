"""
Livestock Pro — উৎপাদন পূর্বাভাস Model Training
  ১. গরুর দুধ  (Kaggle: Cattle Health and Feeding Data → global_cattle_milk_yield_prediction_dataset.csv)
  ২. ব্রয়লার মুরগির ওজন (INRAE: Daily feed intake, growth, and feed efficiency in chicken
     https://doi.org/10.15454/QBNHAD  → ml/data/broiler/Data_Paper_Berger-1.tab)

চালানোর নিয়ম (project root থেকে):
    python ml/train_production_models.py

যা তৈরি হবে:
    accounts/ml_models/milk_model.joblib
    accounts/ml_models/broiler_model.joblib
    ml/outputs/milk_*.png, ml/outputs/broiler_*.png   (report / slide এর জন্য)
    ml/outputs/report.txt
"""
import os
import glob
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split, cross_val_score, KFold, GroupShuffleSplit, GroupKFold
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LinearRegression
from sklearn.neighbors import KNeighborsRegressor
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "ml", "data")
OUT_DIR = os.path.join(ROOT, "ml", "outputs")
MODEL_DIR = os.path.join(ROOT, "accounts", "ml_models")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)

MAX_ROWS = 40000      # বড় dataset হলে এতগুলো row নিয়ে train (PC তে দ্রুত চলবে)
RANDOM_STATE = 42


def tokens(col):
    return col.lower().replace("-", "_").replace(" ", "_").split("_")


def find_csv(folder_name, prefer=None, ext="csv"):
    """ml/data/<folder> থেকে file খুঁজে বের করে (folder নামের বড়/ছোট হাত যাই হোক)"""
    if not os.path.isdir(DATA_DIR):
        return None
    for d in os.listdir(DATA_DIR):
        if d.lower() == folder_name and os.path.isdir(os.path.join(DATA_DIR, d)):
            files = glob.glob(os.path.join(DATA_DIR, d, f"*.{ext}"))
            if prefer:
                pref = [f for f in files if prefer in os.path.basename(f).lower()]
                if pref:
                    return pref[0]
            if files:
                return files[0]
    return None


def drop_useless(df, target):
    """ID, তারিখ, farm id — এগুলো model এ কাজে লাগে না"""
    drop = []
    for c in df.columns:
        if c == target:
            continue
        low = c.lower()
        if low == "id" or low.endswith("_id") or low.startswith("id_") or "date" in tokens(c):
            drop.append(c)
        elif not pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > 0.5 * len(df):
            drop.append(c)
    return df.drop(columns=drop), drop


def safe_mape(y_true, y_pred):
    """শতকরা ভুল — ০ বা খুব ছোট আসল মান বাদ দিয়ে (০ দিয়ে ভাগ করলে হিসাব ভেঙে যায়)"""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = np.abs(y_true) >= 0.05 * np.abs(y_true).mean()
    if not mask.any():
        return None
    return round(float((np.abs(y_pred[mask] - y_true[mask]) / np.abs(y_true[mask])).mean() * 100), 2)


def train_one(name, source, target_hint, form_rules, whatif_rules, title, title_en,
              group_col=None, extra=None):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)
    if isinstance(source, pd.DataFrame):
        df = source
        print(f"Prepared table -> {df.shape[0]} rows, {df.shape[1]} columns")
    else:
        df = pd.read_csv(source)
        print(f"Loaded {os.path.basename(source)} -> {df.shape[0]} rows, {df.shape[1]} columns")
    groups_all = df.pop(group_col) if group_col else None

    target = next((c for c in df.columns if target_hint in c.lower()), df.columns[-1])
    df = df.dropna(subset=[target])
    df, dropped = drop_useless(df, target)
    if group_col is None:
        before = len(df)
        df = df.drop_duplicates()
        if len(df) < before:
            print(f"একই রকম (duplicate) {before - len(df)} টি row বাদ দেওয়া হলো")
    if dropped:
        print("বাদ দেওয়া column:", dropped)

    if len(df) > MAX_ROWS and group_col is None:
        df = df.sample(MAX_ROWS, random_state=RANDOM_STATE)
        print(f"বড় dataset — random {MAX_ROWS} row নিয়ে train করা হচ্ছে")

    X = df.drop(columns=[target])
    y = df[target].astype(float)
    cat_cols = [c for c in X.columns if not pd.api.types.is_numeric_dtype(X[c])]
    num_cols = [c for c in X.columns if c not in cat_cols]
    for c in cat_cols:
        X[c] = X[c].astype(str)
    print(f"Target: {target} | numeric: {len(num_cols)} | categorical: {len(cat_cols)}")

    pre = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
    ], sparse_threshold=0)

    models = {
        "Linear Regression": LinearRegression(),
        "KNN": KNeighborsRegressor(n_neighbors=9),
        "Random Forest": RandomForestRegressor(n_estimators=120, max_depth=16, min_samples_leaf=3,
                                               n_jobs=-1, random_state=RANDOM_STATE),
        "Gradient Boosting": HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08,
                                                           random_state=RANDOM_STATE),
    }

    if group_col:
        # একই মুরগির সব দিনের data হয় train এ, নয়তো test এ — test এ থাকবে model এর না-দেখা মুরগি
        groups = groups_all.loc[X.index]
        tr, te = next(GroupShuffleSplit(1, test_size=0.2, random_state=RANDOM_STATE).split(X, y, groups))
        X_train, X_test, y_train, y_test = X.iloc[tr], X.iloc[te], y.iloc[tr], y.iloc[te]
        print(f"Split: প্রাণী অনুযায়ী ({groups.iloc[tr].nunique()} টি train, {groups.iloc[te].nunique()} টি test, একটিও মিলবে না)")
    else:
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE)

    results, fitted = [], {}
    for mname, model in models.items():
        pipe = Pipeline([("pre", pre), ("model", model)])
        pipe.fit(X_train, y_train)
        pred = pipe.predict(X_test)
        res = {
            "model": mname,
            "r2": round(float(r2_score(y_test, pred)), 4),
            "mae": round(float(mean_absolute_error(y_test, pred)), 3),
            "rmse": round(float(np.sqrt(mean_squared_error(y_test, pred))), 3),
            "mape": safe_mape(y_test, pred),
        }
        results.append(res)
        fitted[mname] = pipe
        print(f"  {mname:20s} R2={res['r2']:.4f}  MAE={res['mae']:.3f}  RMSE={res['rmse']:.3f}  MAPE={res['mape'] if res['mape'] is not None else '-'}%")

    res_df = pd.DataFrame(results).sort_values("r2", ascending=False)
    best_name = res_df.iloc[0]["model"]
    best = fitted[best_name]
    print(f"Best model: {best_name}")

    cv_X = X if len(X) <= 10000 else X.sample(10000, random_state=RANDOM_STATE)
    cv_y = y.loc[cv_X.index]
    if group_col:
        cv = cross_val_score(Pipeline([("pre", pre), ("model", models[best_name])]), cv_X, cv_y,
                             groups=groups_all.loc[cv_X.index], cv=GroupKFold(5), scoring="r2", n_jobs=-1)
    else:
        cv = cross_val_score(Pipeline([("pre", pre), ("model", models[best_name])]), cv_X, cv_y,
                             cv=KFold(5, shuffle=True, random_state=RANDOM_STATE), scoring="r2", n_jobs=-1)
    print(f"5-fold CV R2: {cv.mean():.4f} ± {cv.std():.4f}")

    # কোন column উৎপাদনে সবচেয়ে বেশি প্রভাব ফেলে (permutation importance — যেকোনো model এ কাজ করে)
    sample = X_test.iloc[:2000]
    pi = permutation_importance(best, sample, y_test.loc[sample.index], n_repeats=4,
                                random_state=RANDOM_STATE, n_jobs=-1)
    imp = pd.Series(pi.importances_mean, index=X.columns).clip(lower=0)
    imp = (imp / imp.sum() * 100) if imp.sum() > 0 else imp
    imp = imp.sort_values(ascending=False)

    # Actual vs predicted (graph এর জন্য ৩০০ point)
    best_pred = best.predict(X_test)
    idx = np.random.RandomState(RANDOM_STATE).choice(len(y_test), size=min(300, len(y_test)), replace=False)
    scatter = [{"x": round(float(y_test.iloc[i]), 2), "y": round(float(best_pred[i]), 2)} for i in idx]

    # ── PNG graph (report এর জন্য) ──
    plt.figure(figsize=(8, 4.5))
    plt.bar(res_df["model"], res_df["r2"], color=["#10b981" if m == best_name else "#94a3b8" for m in res_df["model"]])
    plt.ylabel("R² score"); plt.title(f"{title_en} - Model Comparison"); plt.ylim(min(0, res_df["r2"].min()), 1)
    plt.tight_layout(); plt.savefig(os.path.join(OUT_DIR, f"{name}_model_comparison.png"), dpi=150); plt.close()

    plt.figure(figsize=(6, 6))
    plt.scatter(y_test.iloc[idx], best_pred[idx], alpha=0.5, color="#06b6d4")
    lo, hi = float(y_test.min()), float(y_test.max())
    plt.plot([lo, hi], [lo, hi], "--", color="#ef4444")
    plt.xlabel("Actual"); plt.ylabel("Predicted"); plt.title(f"{title_en} - Actual vs Predicted ({best_name})")
    plt.tight_layout(); plt.savefig(os.path.join(OUT_DIR, f"{name}_actual_vs_predicted.png"), dpi=150); plt.close()

    imp.head(12)[::-1].plot(kind="barh", figsize=(8, 6), color="#8b5cf6")
    plt.title(f"{title_en} - Feature Importance (%)"); plt.tight_layout()
    plt.savefig(os.path.join(OUT_DIR, f"{name}_feature_importance.png"), dpi=150); plt.close()

    # ── Form এর field ও default মান ──
    defaults, stats = {}, {}
    for c in num_cols:
        s = X[c].astype(float)
        defaults[c] = float(s.median())
        stats[c] = {"min": float(s.quantile(0.01)), "max": float(s.quantile(0.99)),
                    "median": float(s.median()), "is_int": bool((s.dropna() % 1 == 0).all())}
    options = {}
    for c in cat_cols:
        defaults[c] = X[c].mode().iloc[0]
        options[c] = sorted(X[c].unique().tolist())

    def match(rule):
        must = rule["match"]
        for c in X.columns:
            t = tokens(c)
            if all(any(tok.startswith(m) for tok in t) for m in must):
                return c
        return None

    form_fields, used = [], set()
    for rule in form_rules:
        col = match(rule)
        if col and col not in used:
            used.add(col)
            form_fields.append({"col": col, "label": rule["label"], "help": rule.get("help", ""),
                                "type": "select" if col in cat_cols else "number"})
    whatif = []
    for rule in whatif_rules:
        col = match(rule)
        if col and col in num_cols:
            whatif.append({"col": col, "label": rule["label"]})

    print("Form এ যে field দেখাবে:", [f["col"] for f in form_fields])

    bundle = {
        "name": name,
        "title": title,
        "model": best,
        "model_name": best_name,
        "target": target,
        "columns": list(X.columns),
        "num_cols": num_cols,
        "cat_cols": cat_cols,
        "defaults": defaults,
        "stats": stats,
        "options": options,
        "form_fields": form_fields,
        "whatif": whatif,
        "metrics": {
            "r2": round(float(res_df.iloc[0]["r2"]), 4),
            "mae": float(res_df.iloc[0]["mae"]),
            "rmse": float(res_df.iloc[0]["rmse"]),
            "mape": None if pd.isna(res_df.iloc[0]["mape"]) else float(res_df.iloc[0]["mape"]),
            "cv_r2": round(float(cv.mean()), 4),
            "rows": int(len(df)),
            "train_size": int(len(X_train)),
            "test_size": int(len(X_test)),
            "target_mean": round(float(y.mean()), 2),
            "split": "group" if group_col else "random",
        },
        "comparison": res_df.to_dict(orient="records"),
        "importance": [{"col": k, "value": round(float(v), 2)} for k, v in imp.head(10).items()],
        "scatter": scatter,
        "extra": extra or {},
    }
    path = os.path.join(MODEL_DIR, f"{name}_model.joblib")
    joblib.dump(bundle, path, compress=3)
    print(f"Saved -> {path}")
    return title, res_df, best_name, cv


# ─────────────────────────────────────────────
# Form এ কোন field দেখাবে (column নামের অংশ মিলিয়ে নিজে খুঁজে নেয়)
# ─────────────────────────────────────────────
MILK_FORM = [
    {"match": ["breed"], "label": "জাত"},
    {"match": ["age"], "label": "বয়স (মাস)"},
    {"match": ["weight"], "label": "ওজন (কেজি)"},
    {"match": ["parity"], "label": "কতবার বাচ্চা দিয়েছে"},
    {"match": ["lactation", "stage"], "label": "দুধ দেওয়ার পর্যায়"},
    {"match": ["days", "milk"], "label": "বাচ্চা দেওয়ার পর কত দিন"},
    {"match": ["feed", "type"], "label": "প্রধান খাবারের ধরন"},
    {"match": ["feed", "quantity"], "label": "দৈনিক খাবার (কেজি)"},
    {"match": ["feeding", "frequency"], "label": "দিনে কতবার খাওয়ানো হয়"},
    {"match": ["water"], "label": "দৈনিক পানি (লিটার)"},
    {"match": ["previous", "yield"], "label": "গত সপ্তাহের গড় দুধ (লিটার)"},
    {"match": ["body", "condition"], "label": "শারীরিক অবস্থা স্কোর (১-৫)"},
    {"match": ["temperature"], "label": "তাপমাত্রা (°C)"},
    {"match": ["humidity"], "label": "আর্দ্রতা (%)"},
    {"match": ["management"], "label": "পালন পদ্ধতি"},
    {"match": ["milking", "interval"], "label": "দোহনের বিরতি (ঘণ্টা)"},
]
MILK_WHATIF = [
    {"match": ["feed", "quantity"], "label": "দৈনিক খাবার (কেজি)"},
    {"match": ["water"], "label": "দৈনিক পানি (লিটার)"},
    {"match": ["feeding", "frequency"], "label": "দিনে কতবার খাওয়ানো"},
    {"match": ["body", "condition"], "label": "শারীরিক অবস্থা স্কোর"},
    {"match": ["temperature"], "label": "তাপমাত্রা (°C)"},
]

BROILER_FORM = [
    {"match": ["age"], "label": "বয়স (দিন)"},
    {"match": ["sex"], "label": "লিঙ্গ"},
    {"match": ["avg", "daily", "feed"], "label": "এ পর্যন্ত গড় দৈনিক খাবার (গ্রাম / মুরগি)",
     "help": "জন্ম থেকে আজ পর্যন্ত মোট খাবার ÷ দিন"},
]
BROILER_WHATIF = [
    {"match": ["avg", "daily", "feed"], "label": "গড় দৈনিক খাবার (গ্রাম)"},
]


def build_broiler_table(path):
    """INRAE এর wide data (BW3..BW42, DFI3..DFI42) কে 'প্রতি মুরগি প্রতি দিন' এক row এ সাজায়"""
    raw = pd.read_csv(path, sep="\t")
    days = list(range(3, 43))
    bw = [f"BW{d}" for d in days]
    dfi = [f"DFI{d}" for d in days]
    raw = raw[(raw[bw].notna().sum(axis=1) > 30) & (raw["SEX"].isin([1, 2]))].copy()
    print(f"পুরো দৈনিক data আছে এমন মুরগি: {len(raw)} টি")
    feed = raw[dfi].T.interpolate(limit_direction="both").T.fillna(0).to_numpy()
    cum = np.cumsum(feed, axis=1)
    rows = []
    for i, (_, r) in enumerate(raw.iterrows()):
        for k, d in enumerate(days):
            w = r[f"BW{d}"]
            if pd.isna(w) or d < 7:
                continue
            rows.append({"Animal": r["Animal"], "Age_Days": d,
                         "Sex": "Male" if r["SEX"] == 1 else "Female",
                         "Avg_Daily_Feed_g": round(cum[i, k] / (d - 2), 2),
                         "Body_Weight_g": float(w)})
    table = pd.DataFrame(rows)
    # প্রতিটি বয়সে গড় খাবার ও গড় ওজন — growth curve আর তুলনার জন্য
    ref = table.groupby("Age_Days").agg(feed=("Avg_Daily_Feed_g", "mean"), weight=("Body_Weight_g", "mean"))
    extra = {
        "ref_age": [int(a) for a in ref.index],
        "ref_feed": [round(float(v), 2) for v in ref["feed"]],
        "ref_weight": [round(float(v), 1) for v in ref["weight"]],
        "birds": int(raw.shape[0]),
    }
    return table, extra


if __name__ == "__main__":
    summary = []
    milk_csv = find_csv("cattle", prefer="milk")
    if milk_csv:
        summary.append(train_one("milk", milk_csv, "milk_yield", MILK_FORM, MILK_WHATIF, "গরুর দুধ (লিটার/দিন)",
                                 "Milk Yield (L/day)"))
    else:
        print("ml/data/cattle এ কোনো CSV পাওয়া যায়নি — দুধের model বাদ")

    broiler_file = find_csv("broiler", ext="tab") or find_csv("broiler", ext="tsv")
    if broiler_file:
        table, extra = build_broiler_table(broiler_file)
        summary.append(train_one("broiler", table, "body_weight", BROILER_FORM, BROILER_WHATIF,
                                 "ব্রয়লারের ওজন (গ্রাম)", "Broiler Body Weight (g)",
                                 group_col="Animal", extra=extra))
    else:
        print("ml/data/broiler এ কোনো .tab file পাওয়া যায়নি — ব্রয়লারের model বাদ")

    with open(os.path.join(OUT_DIR, "report.txt"), "w", encoding="utf-8") as f:
        for title, res_df, best_name, cv in summary:
            f.write(f"{title}\n{res_df.to_string(index=False)}\nBest: {best_name}\n")
            f.write(f"5-fold CV R2: {cv.mean():.4f} ± {cv.std():.4f}\n\n")
    print("\nসব শেষ। Graph গুলো ml/outputs ফোল্ডারে আছে।")