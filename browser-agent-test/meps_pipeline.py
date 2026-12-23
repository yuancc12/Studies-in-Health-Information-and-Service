"""MEPS Panel 27 (HC-252): predict year-2 hospitalisation from year-1 data.

Usage:
    python meps_pipeline.py h252.dat
    python meps_pipeline.py h252.dat --no-prior   # drop prior-year admissions
"""
import sys
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.metrics import roc_auc_score, roc_curve

# (name, start, end) 1-based inclusive, from the H252 codebook
FIELDS = [
    ("DUPERSID",   11,   20), ("PANEL",      21,   22),
    ("AGEY1X",    358,  359), ("AGEY2X",    360,  361), ("SEX",       372,  372),
    ("HIBPDXY1",  522,  523), ("CHDDXY1",   534,  535), ("STRKDXY1",  570,  571),
    ("EMPHDXY1",  578,  579), ("DIABDXY1",  652,  653), ("ASTHDXY1",  678,  679),
    ("RTHLTH1",   767,  768), ("POVCATY1", 2551, 2552), ("INSCOVY1", 4138, 4139),
    ("TOTEXPY1", 4831, 4836), ("OBTOTVY1", 4976, 4978), ("ERTOTY1",  5936, 5937),
    ("IPDISY1",  6311, 6312), ("IPDISY2",  6313, 6314), ("RXTOTY1",  7333, 7335),
    ("LONGWT",   7474, 7486),
]
CHRONIC = ["DIABDXY1", "HIBPDXY1", "ASTHDXY1", "CHDDXY1", "STRKDXY1", "EMPHDXY1"]


def load(path):
    rows = []
    with open(path, "r", encoding="latin-1") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            rows.append({n: line[s - 1:e].strip() for n, s, e in FIELDS})
    df = pd.DataFrame(rows)
    for c in df.columns:
        if c != "DUPERSID":
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def prep(df):
    d = df.copy()
    for c in d.columns:
        if c != "DUPERSID":
            d.loc[d[c] < 0, c] = np.nan
    for c in CHRONIC:
        d[c] = d[c].map({1: 1, 2: 0})
    d["N_CHRONIC"] = d[CHRONIC].sum(axis=1, min_count=1)
    d = d[d.IPDISY2.notna() & d.AGEY1X.notna()].copy()
    d["Y"] = (d.IPDISY2 >= 1).astype(int)
    return d


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def at_sens(y, prob, target):
    fpr, tpr, thr = roc_curve(y, prob)
    i = np.where(tpr >= target)[0][0]
    pred = (prob >= thr[i]).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    tn = int(((pred == 0) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    return dict(ppv=tp / (tp + fp) if tp + fp else 0.0,
                flagged=(tp + fp) / len(y), tp=tp, fp=fp, fn=fn)


def run(d, label, feats):
    y = d["Y"].to_numpy()
    print(f"\n=== {label} ===")
    print(f"n = {len(d)}, 隔年住院 = {y.sum()} ({y.mean() * 100:.1f}%), "
          f"特徵數 = {len(feats)}")
    if y.sum() < 60:
        print("事件數太少，跳過")
        return
    Xtr, Xte, ytr, yte = train_test_split(d[feats], y, test_size=.3,
                                          random_state=42, stratify=y)
    cv = StratifiedKFold(10, shuffle=True, random_state=42)
    models = {
        "gradient boosting": HistGradientBoostingClassifier(max_depth=4, random_state=42),
        "logistic regression": LogisticRegression(max_iter=5000, class_weight="balanced"),
    }
    for nm, m in models.items():
        fit_tr = Xtr if nm.startswith("grad") else Xtr.fillna(Xtr.median())
        fit_te = Xte if nm.startswith("grad") else Xte.fillna(Xtr.median())
        cvs = cross_val_score(m, fit_tr, ytr, cv=cv, scoring="roc_auc")
        m.fit(fit_tr, ytr)
        prob = m.predict_proba(fit_te)[:, 1]
        print(f"\n  {nm}")
        print(f"    10-fold CV AUC {cvs.mean():.3f} (sd {cvs.std():.3f})"
              f"   held-out AUC {roc_auc_score(yte, prob):.3f}"
              f"   (測試集 {len(yte)} 人 / {yte.sum()} 事件)")
        print(f"    {'目標靈敏度':>10}{'標記比例':>10}{'PPV':>8}{'漏掉':>7}  PPV 95% CI")
        for t in (0.90, 0.80, 0.70, 0.50):
            r = at_sens(yte, prob, t)
            lo, hi = wilson(r["tp"], r["tp"] + r["fp"])
            print(f"    {t:>10.2f}{r['flagged'] * 100:>9.1f}%{r['ppv']:>8.3f}"
                  f"{r['fn']:>7}  {lo:.3f} – {hi:.3f}")
        if nm.startswith("grad"):
            from sklearn.inspection import permutation_importance
            pi = permutation_importance(m, fit_te, yte, n_repeats=5,
                                        random_state=42, scoring="roc_auc")
            imp = pd.Series(pi.importances_mean, index=feats).sort_values(ascending=False)
            print("    特徵重要性 (permutation, top 8):")
            print(imp.head(8).round(4).to_string().replace("\n", "\n      "))


if __name__ == "__main__":
    args = sys.argv[1:]
    path = next((a for a in args if not a.startswith("--")), "h252.dat")
    no_prior = "--no-prior" in args

    base = ["AGEY1X", "SEX", "OBTOTVY1", "ERTOTY1", "RXTOTY1", "INSCOVY1",
            "POVCATY1", "RTHLTH1", "TOTEXPY1", "N_CHRONIC"] + CHRONIC
    feats = base if no_prior else base + ["IPDISY1"]
    if no_prior:
        print(">>> 已移除『去年住院次數』(IPDISY1) <<<")

    d = prep(load(path))
    run(d, "全體成人", feats)
    run(d[d.N_CHRONIC >= 1], "至少一項慢性病", feats)
    run(d[d.HIBPDXY1 == 1], "高血壓患者", feats)
