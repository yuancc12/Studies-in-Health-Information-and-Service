"""Compare LR (baseline) vs XGBoost vs LightGBM on MEPS HC-252.

Usage:
    python train_xgb.py              # compare, write best model if it beats current
    python train_xgb.py --force      # always overwrite even if LR wins
    python train_xgb.py h252.dat     # explicit data path
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import dump
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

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


def build_models(scale_pos_weight: float) -> dict:
    return {
        "LR (baseline)": make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=2000, class_weight="balanced"),
        ),
        "XGBoost": make_pipeline(
            StandardScaler(),
            XGBClassifier(
                n_estimators=400, max_depth=4, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8,
                scale_pos_weight=scale_pos_weight,
                eval_metric="auc", random_state=42, verbosity=0,
            ),
        ),
        "LightGBM": make_pipeline(
            StandardScaler(),
            LGBMClassifier(
                n_estimators=400, max_depth=4, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8,
                scale_pos_weight=scale_pos_weight,
                random_state=42, verbose=-1,
            ),
        ),
    }


def run_comparison(Xtr, Xte, ytr, yte, med):
    spw = float((ytr == 0).sum() / max((ytr == 1).sum(), 1))
    models = build_models(spw)
    cv = StratifiedKFold(10, shuffle=True, random_state=42)

    results = {}
    print(f"\n{'模型':<18} {'10-fold CV AUC':>14} {'± SD':>7} {'Holdout AUC':>12}")
    print("-" * 55)
    for name, pipe in models.items():
        X_tr_f = Xtr.fillna(med)
        X_te_f = Xte.fillna(med)
        cv_scores = cross_val_score(pipe, X_tr_f, ytr, cv=cv, scoring="roc_auc")
        pipe.fit(X_tr_f, ytr)
        prob = pipe.predict_proba(X_te_f)[:, 1]
        auc = roc_auc_score(yte, prob)
        print(f"{name:<18} {cv_scores.mean():>14.4f} {cv_scores.std():>7.4f} {auc:>12.4f}")
        results[name] = {
            "pipe": pipe, "prob": prob, "auc": auc,
            "cv_mean": float(cv_scores.mean()), "cv_sd": float(cv_scores.std()),
        }
    return results


def export_model(name: str, result: dict, Xte, yte, med: pd.Series, outdir: Path):
    pipe = result["pipe"]
    prob = result["prob"]
    auc = result["auc"]

    if name == "LR (baseline)":
        lr = pipe.named_steps["logisticregression"]
        coefs = lr.coef_[0]
        feature_dicts = [
            {"name": f, "label": LABELS[f],
             "median": float(med[f]) if pd.notna(med[f]) else None,
             "coef_per_sd": round(float(c), 4)}
            for f, c in zip(FEATURES, coefs)
        ]
        model_desc = "standardised logistic regression, class-weight balanced"
    else:
        clf_key = "xgbclassifier" if "XGB" in name else "lgbmclassifier"
        clf = pipe.named_steps[clf_key]
        imp = clf.feature_importances_
        # Normalise importance to same scale as LR coef_per_sd for driver ranking
        imp_norm = imp / (imp.sum() + 1e-9) * len(imp) * 0.1
        feature_dicts = [
            {"name": f, "label": LABELS[f],
             "median": float(med[f]) if pd.notna(med[f]) else None,
             "coef_per_sd": round(float(w), 4)}
            for f, w in zip(FEATURES, imp_norm)
        ]
        model_desc = (
            "XGBoost gradient boosting (n_estimators=400, max_depth=4)"
            if "XGB" in name else
            "LightGBM gradient boosting (n_estimators=400, max_depth=4)"
        )

    outdir.mkdir(exist_ok=True)
    dump({"pipeline": pipe, "features": FEATURES, "medians": med.to_dict()},
         outdir / "model.joblib")

    card = {
        "name": "chronic-disease 12-month hospitalisation risk",
        "population": "adults with >=1 of: diabetes, hypertension, asthma, "
                      "coronary heart disease, stroke, emphysema",
        "outcome": "any hospital admission in the following calendar year",
        "data_source": "MEPS Panel 27 Longitudinal PUF (HC-252), 2022-2023, AHRQ",
        "n_total": int(len(Xte) / 0.3),
        "n_events": int(yte.sum()),
        "event_rate": round(float(yte.mean()), 4),
        "model": model_desc,
        "cv_auc_mean": result["cv_mean"],
        "cv_auc_sd": result["cv_sd"],
        "holdout_auc": round(auc, 4),
        "holdout_n": int(len(yte)),
        "holdout_events": int(yte.sum()),
        "features": feature_dicts,
        "thresholds": thresholds_at(yte, prob),
        "limitations": [
            "self-reported survey data, not clinical records",
            "outcome is all-cause admission, not disease-specific",
            "single panel, 2022-2023; subgroup estimates are noisy",
            "not validated outside the United States",
            "decision support only; not a substitute for clinical judgement",
        ],
    }
    (outdir / "model_card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    return card


def main():
    args = sys.argv[1:]
    force = "--force" in args
    dat_path = next((a for a in args if not a.startswith("--")), "h252.dat")

    print(f"載入資料：{dat_path}")
    d = prep(load(dat_path))
    d = d[d.N_CHRONIC >= 1]
    y = d["Y"].to_numpy()
    X = d[FEATURES]
    med = X.median()

    print(f"慢性病族群：n={len(d)}, 事件={y.sum()} ({y.mean()*100:.1f}%)")

    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3,
                                           random_state=42, stratify=y)
    results = run_comparison(Xtr, Xte, ytr, yte, med)

    # Compare against currently deployed model
    model_dir = Path(__file__).parent / "model"
    try:
        existing = json.loads((model_dir / "model_card.json").read_text(encoding="utf-8"))
        current_auc = existing.get("holdout_auc", 0.0)
        current_model = existing.get("model", "unknown")
        print(f"\n現有模型：{current_model}")
        print(f"現有 Holdout AUC：{current_auc:.4f}")
    except Exception:
        current_auc = 0.0

    best_name = max(results, key=lambda k: results[k]["auc"])
    best_auc = results[best_name]["auc"]
    lr_auc = results["LR (baseline)"]["auc"]

    print(f"\n最佳模型：{best_name}  AUC={best_auc:.4f}")
    if best_auc > lr_auc:
        print(f"相對 LR 提升：+{(best_auc - lr_auc)*100:.2f}% AUC")

    if force or best_auc > current_auc:
        reason = "--force" if force else f"新 AUC {best_auc:.4f} > 現有 {current_auc:.4f}"
        print(f"\n寫入 {best_name} 模型（{reason}）")
        card = export_model(best_name, results[best_name], Xte, yte, med, model_dir)
        print(f"已更新 model/model.joblib 和 model/model_card.json")
        print(f"新 Holdout AUC：{card['holdout_auc']:.4f}")
        print("重啟後端後新模型即生效（uvicorn main:app ...）")
    else:
        print(f"\n現有模型 AUC={current_auc:.4f} 已是最佳，未更新。使用 --force 強制覆蓋。")


if __name__ == "__main__":
    main()
