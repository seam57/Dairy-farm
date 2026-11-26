"""
Livestock Pro — উৎপাদন পূর্বাভাস (গরুর দুধ ও ব্রয়লারের ওজন)
ml/train_production_models.py দিয়ে train করা model load করে prediction দেয়।
"""
import os
import joblib
import numpy as np
import pandas as pd

MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml_models")
_cache = {}

# ── বাংলা নাম ──
VALUE_BN = {
    "Hay": "খড়", "Dry_Fodder": "শুকনো খড়-ঘাস", "Crop_Residues": "ফসলের অবশিষ্ট",
    "Silage": "সাইলেজ", "Green_Fodder": "কাঁচা ঘাস", "Concentrates": "দানাদার খাদ্য",
    "Pasture_Grass": "চারণভূমির ঘাস", "Mixed_Feed": "মিশ্র খাবার", "Mixed": "মিশ্র খাবার",
    "Early": "প্রাথমিক পর্যায়", "Mid": "মাঝামাঝি পর্যায়", "Late": "শেষ পর্যায়",
    "Intensive": "নিবিড় (ঘরে রেখে)", "Semi_Intensive": "আধা-নিবিড়", "Extensive": "মুক্ত চারণ",
    "Summer": "গ্রীষ্ম", "Winter": "শীত", "Spring": "বসন্ত", "Autumn": "শরৎ", "Monsoon": "বর্ষা",
    "Male": "মোরগ (পুরুষ)", "Female": "মুরগি (স্ত্রী)",
}

EXTRA_LABEL = {
    "walking": "হাঁটার দূরত্ব", "grazing": "চারণের সময়", "rumination": "জাবর কাটার সময়",
    "resting": "বিশ্রামের সময়", "housing": "ঘরের মান", "season": "ঋতু", "region": "অঞ্চল",
    "country": "দেশ", "climate": "জলবায়ু", "vaccine": "টিকা",
}


def value_label(v):
    return VALUE_BN.get(v, str(v).replace("_", " "))


def load(name):
    if name not in _cache:
        path = os.path.join(MODEL_DIR, f"{name}_model.joblib")
        if not os.path.exists(path):
            return None
        _cache[name] = joblib.load(path)
    return _cache[name]


def col_label(b, col):
    for f in b["form_fields"]:
        if f["col"] == col:
            return f["label"]
    low = col.lower()
    for key, bn in EXTRA_LABEL.items():
        if key in low:
            if key == "vaccine":
                return col.split("_")[0] + " টিকা"
            return bn
    return col.replace("_", " ")


def form_spec(name, values=None):
    """Form এর field — dropdown option, min/max, আগের দেওয়া মান সহ"""
    b = load(name)
    if not b:
        return None
    values = values or {}
    fields = []
    for f in b["form_fields"]:
        col = f["col"]
        item = {"name": col, "label": f["label"], "help": f.get("help", ""), "type": f["type"]}
        if f["type"] == "select":
            cur = values.get(col, b["defaults"][col])
            item["options"] = [{"value": o, "label": value_label(o), "selected": o == cur}
                               for o in b["options"][col]]
        else:
            st = b["stats"][col]
            cur = values.get(col, st["median"])
            item.update({
                "min": round(st["min"], 2), "max": round(st["max"], 2),
                "step": "1" if st["is_int"] else "0.1",
                "value": int(round(cur)) if st["is_int"] else round(float(cur), 1),
            })
        fields.append(item)
    return fields


def _row(b, values):
    row = dict(b["defaults"])
    for col, v in values.items():
        if col in b["num_cols"]:
            row[col] = float(v)
        elif col in b["cat_cols"]:
            row[col] = str(v)
    return pd.DataFrame([row], columns=b["columns"])


def parse_post(name, post):
    """Form থেকে আসা মান পড়ে নেয়"""
    b = load(name)
    values = {}
    for f in b["form_fields"]:
        raw = post.get(f["col"])
        if raw in (None, ""):
            continue
        if f["type"] == "number":
            try:
                values[f["col"]] = float(raw)
            except ValueError:
                pass
        elif raw in b["options"][f["col"]]:
            values[f["col"]] = raw
    return values


def predict(name, values):
    b = load(name)
    y = float(b["model"].predict(_row(b, values))[0])
    return max(0.0, y)


def whatif(name, values, points=15):
    """একটা জিনিস কম-বেশি করলে উৎপাদন কীভাবে বদলায় — প্রতিটি controllable factor এর জন্য curve"""
    if name == "broiler":
        return broiler_whatif(values)
    b = load(name)
    current = predict(name, values)
    curves = []
    for w in b["whatif"]:
        col = w["col"]
        st = b["stats"][col]
        xs = np.linspace(st["min"], st["max"], points)
        if st["is_int"]:
            xs = np.unique(np.round(xs))
        frame = pd.concat([_row(b, {**values, col: x}) for x in xs], ignore_index=True)
        ys = np.clip(b["model"].predict(frame), 0, None)
        best_i = int(np.argmax(ys))
        curves.append({
            "col": col,
            "label": w["label"],
            "x": [round(float(x), 1) for x in xs],
            "y": [round(float(y), 2) for y in ys],
            "now_x": round(float(values.get(col, b["defaults"][col])), 1),
            "best_x": round(float(xs[best_i]), 1),
            "best_y": round(float(ys[best_i]), 2),
            "gain": round(float(ys[best_i] - current), 2),
        })
    return curves


def page_info(name):
    """Graph আর model তথ্য (prediction ছাড়াই দেখানো যায়)"""
    b = load(name)
    if not b:
        return None
    return {
        "title": b["title"],
        "model_name": b["model_name"],
        "metrics": b["metrics"],
        "comparison": b["comparison"],
        "extra": b.get("extra", {}),
        "chart": {
            "models": [r["model"] for r in b["comparison"]],
            "r2": [round(r["r2"] * 100, 1) for r in b["comparison"]],
            "imp_labels": [col_label(b, i["col"]) for i in b["importance"]],
            "imp_values": [i["value"] for i in b["importance"]],
            "scatter": b["scatter"],
        },
    }


# ─────────────────────────────────────────────
# ব্রয়লার: growth curve, খাবার বদলালে ওজন, FCR
# ─────────────────────────────────────────────
def _ref(b, age):
    ex = b["extra"]
    ages = ex["ref_age"]
    age = int(min(max(age, ages[0]), ages[-1]))
    i = ages.index(age)
    return ex["ref_feed"][i], ex["ref_weight"][i]


def _bw(b, age, sex, feed):
    return max(0.0, float(b["model"].predict(_row(b, {"Age_Days": age, "Sex": sex, "Avg_Daily_Feed_g": feed}))[0]))


def broiler_projection(values):
    """খামারির মুরগি গড়ের তুলনায় কতটা বেশি/কম খায় — সেই হারে ৪২ দিন পর্যন্ত ওজন কেমন হবে"""
    b = load("broiler")
    ex = b["extra"]
    age = int(values.get("Age_Days", 21))
    sex = values.get("Sex", b["defaults"]["Sex"])
    feed = float(values.get("Avg_Daily_Feed_g", _ref(b, age)[0]))
    ratio = feed / max(_ref(b, age)[0], 1e-6)

    yours, avg = [], []
    for a, f in zip(ex["ref_age"], ex["ref_feed"]):
        yours.append(round(_bw(b, a, sex, f * ratio)))
        avg.append(round(_bw(b, a, sex, f)))
    w42 = yours[-1]
    feed42_total = ex["ref_feed"][-1] * ratio * 40          # দিন ৩ থেকে ৪২
    fcr42 = feed42_total / max(w42 - 45, 1)
    return {
        "ages": ex["ref_age"], "yours": yours, "avg": avg,
        "ratio_pct": round(ratio * 100),
        "w42": w42, "avg42": avg[-1],
        "fcr42": round(fcr42, 2),
        "feed42_kg": round(feed42_total / 1000, 2),
    }


def broiler_whatif(values, points=13):
    b = load("broiler")
    age = int(values.get("Age_Days", 21))
    sex = values.get("Sex", b["defaults"]["Sex"])
    feed = float(values.get("Avg_Daily_Feed_g", _ref(b, age)[0]))
    ref_now = _ref(b, age)[0]
    ref42 = _ref(b, 42)[0]
    ratios = np.linspace(0.75, 1.25, points)
    xs = [round(float(ref_now * r), 1) for r in ratios]
    now_y = [round(_bw(b, age, sex, ref_now * r)) for r in ratios]
    y42 = [round(_bw(b, 42, sex, ref42 * r)) for r in ratios]
    cur_now = _bw(b, age, sex, feed)
    cur42 = _bw(b, 42, sex, ref42 * feed / max(ref_now, 1e-6))
    out = []
    for label, ys, cur in [(f"{age} দিনে ওজন (গ্রাম)", now_y, cur_now), ("৪২ দিনে ওজন (গ্রাম)", y42, cur42)]:
        i = int(np.argmax(ys))
        out.append({"col": "Avg_Daily_Feed_g", "label": label, "x": xs, "y": ys,
                    "now_x": round(feed, 1), "best_x": xs[i], "best_y": ys[i],
                    "gain": round(ys[i] - cur), "xlabel": "গড় দৈনিক খাবার (গ্রাম / মুরগি)"})
    return out