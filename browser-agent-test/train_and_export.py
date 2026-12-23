"""Train the chronic-disease hospitalisation risk model and export it for serving.

Outputs (into ./model/):
    model.joblib      fitted sklearn pipeline
    model_card.json   features, thresholds, performance, provenance
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import dump
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).parent))
from meps_pipeline import CHRONIC, load, prep  # noqa: E402

FEATURES = ["AGEY1X", "SEX", "OBTOTVY1", "ERTOTY1", "RXTOTY1", "INSCOVY1",
            "POVCATY1", "RTHLTH1", "TOTEXPY1", "N_CHRONIC"] + CHRONIC

LABELS = {
    "AGEY1X": "年齡", "SEX": "性別", "OBTOTVY1": "去年門診次數",
    "ERTOTY1": "去年急診次數", "RXTOTY1": "去年處方數量",
    "INSCOVY1": "保險類型", "POVCATY1": "收入分類",
    "RTHLTH1": "自評健康", "TOTEXPY1": "去年醫療總支出",
    "N_CHRONIC": "慢性病數量", "DIABDXY1": "糖尿病", "HIBPDXY1": "高血壓",
    "ASTHDXY1": "氣喘", "CHDDXY1": "冠心病", "STRKDXY1": "中風",
    "EMPHDXY1": "肺氣腫",
}


def thresholds_at(y, prob, targets=(0.90, 0.80, 0.70, 0.50)):
    fpr, tpr, thr = roc_curve(y, prob)
    out = []
    for t in targets:
        i = np.where(tpr >= t)[0][0]
        cut = float(thr[i])
        pred = (prob >= cut).astype(int)
        tp = int(((pred == 1) & (y == 1)).sum())
        fp = int(((pred == 1) & (y == 0)).sum())
        fn = int(((pred == 0) & (y == 1)).sum())
        out.append({"target_sensitivity": t, "cutoff": round(cut, 4),
                    "ppv": round(tp / (tp + fp), 4) if tp + fp else 0.0,
                    "flagged_share": round((tp + fp) / len(y), 4),
                    "missed": fn})
    return out


def main(dat_path, outdir="model"):
    d = prep(load(dat_path))
    d = d[d.N_CHRONIC >= 1]                     # chronic-disease cohort
    y = d["Y"].to_numpy()
    X = d[FEATURES]
    med = X.median()

    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.3,
                                          random_state=42, stratify=y)
    pipe = make_pipeline(StandardScaler(),
                         LogisticRegression(max_iter=2000, class_weight="balanced"))
    cv = cross_val_score(pipe, Xtr.fillna(med), ytr,
                         cv=StratifiedKFold(10, shuffle=True, random_state=42),
                         scoring="roc_auc")
    pipe.fit(Xtr.fillna(med), ytr)
    prob = pipe.predict_proba(Xte.fillna(med))[:, 1]
    auc = roc_auc_score(yte, prob)

    coefs = pipe.named_steps["logisticregression"].coef_[0]
    scales = pipe.named_steps["standardscaler"].scale_

    out = Path(outdir)
    out.mkdir(exist_ok=True)
    dump({"pipeline": pipe, "features": FEATURES, "medians": med.to_dict()},
         out / "model.joblib")

    card = {
        "name": "chronic-disease 12-month hospitalisation risk",
        "population": "adults with >=1 of: diabetes, hypertension, asthma, "
                      "coronary heart disease, stroke, emphysema",
        "outcome": "any hospital admission in the following calendar year",
        "data_source": "MEPS Panel 27 Longitudinal PUF (HC-252), 2022-2023, AHRQ",
        "n_total": int(len(d)),
        "n_events": int(y.sum()),
        "event_rate": round(float(y.mean()), 4),
        "model": "standardised logistic regression, class-weight balanced",
        "cv_auc_mean": round(float(cv.mean()), 4),
        "cv_auc_sd": round(float(cv.std()), 4),
        "holdout_auc": round(float(auc), 4),
        "holdout_n": int(len(yte)),
        "holdout_events": int(yte.sum()),
        "features": [{"name": f, "label": LABELS[f],
                      "median": float(med[f]) if pd.notna(med[f]) else None,
                      "coef_per_sd": round(float(c), 4)}
                     for f, c, s in zip(FEATURES, coefs, scales)],
        "thresholds": thresholds_at(yte, prob),
        "limitations": [
            "self-reported survey data, not clinical records",
            "outcome is all-cause admission, not disease-specific",
            "single panel, 2022-2023; subgroup estimates are noisy",
            "not validated outside the United States",
            "decision support only; not a substitute for clinical judgement",
        ],
    }
    (out / "model_card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"cohort n={len(d)}, events={y.sum()} ({y.mean()*100:.1f}%)")
    print(f"CV AUC {cv.mean():.3f} (sd {cv.std():.3f}), hold-out AUC {auc:.3f}")
    print(f"wrote {out/'model.joblib'} and {out/'model_card.json'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "h252.dat")
