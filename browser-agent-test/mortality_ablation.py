"""Ablation study for mortality prediction on MEPS HC-252.

Usage:
    python mortality_ablation.py
    python mortality_ablation.py h252.dat
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).parent))
from meps_pipeline import CHRONIC, load  # noqa: E402

FEATURES_ALL = [
    "AGEY1X", "SEX", "OBTOTVY1", "ERTOTY1", "RXTOTY1",
    "INSCOVY1", "POVCATY1", "RTHLTH1", "TOTEXPY1", "N_CHRONIC",
    "DIABDXY1", "HIBPDXY1", "ASTHDXY1", "CHDDXY1", "STRKDXY1", "EMPHDXY1",
]

LABELS = {
    "AGEY1X": "年齡", "SEX": "性別", "OBTOTVY1": "門診次數",
    "ERTOTY1": "急診次數", "RXTOTY1": "處方數量", "INSCOVY1": "保險類型",
    "POVCATY1": "收入分類", "RTHLTH1": "自評健康", "TOTEXPY1": "醫療支出",
    "N_CHRONIC": "慢性病數量", "DIABDXY1": "糖尿病", "HIBPDXY1": "高血壓",
    "ASTHDXY1": "氣喘", "CHDDXY1": "冠心病", "STRKDXY1": "中風",
    "EMPHDXY1": "肺氣腫",
}

GROUPS = {
    "人口學":      ["AGEY1X", "SEX", "INSCOVY1", "POVCATY1"],
    "醫療使用":    ["OBTOTVY1", "ERTOTY1", "RXTOTY1", "TOTEXPY1", "RTHLTH1"],
    "慢性病":      ["N_CHRONIC"] + CHRONIC,
    "人口+醫療":   ["AGEY1X", "SEX", "OBTOTVY1", "ERTOTY1", "RXTOTY1", "TOTEXPY1", "RTHLTH1"],
    "人口+慢性病": ["AGEY1X", "SEX", "N_CHRONIC"] + CHRONIC,
    "醫療+慢性病": ["OBTOTVY1", "ERTOTY1", "RXTOTY1", "TOTEXPY1", "RTHLTH1", "N_CHRONIC"] + CHRONIC,
    "全部特徵":    FEATURES_ALL,
}


def load_mortality_data(dat_path: str) -> pd.DataFrame:
    d = load(dat_path)
    died_vals = []
    with open(dat_path, "r", encoding="latin-1") as f:
        for line in f:
            died_vals.append(line[25])
    d["DIED"] = pd.to_numeric(pd.Series(died_vals), errors="coerce").fillna(0).astype(int)
    for c in d.columns:
        if c not in ("DUPERSID", "DIED"):
            d.loc[d[c] < 0, c] = np.nan
    for c in CHRONIC:
        d[c] = d[c].map({1: 1, 2: 0})
    d["N_CHRONIC"] = d[CHRONIC].sum(axis=1, min_count=1)
    d = d[d.AGEY1X.notna() & (d.N_CHRONIC >= 1)].copy()
    return d


def cv_auc(X: pd.DataFrame, y: np.ndarray) -> tuple[float, float]:
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    pipe = make_pipeline(
        StandardScaler(),
        LogisticRegression(C=0.1, max_iter=2000, class_weight="balanced"),
    )
    scores = cross_val_score(pipe, X.fillna(X.median()), y, cv=cv, scoring="roc_auc")
    return float(scores.mean()), float(scores.std())


def exp_subgroups(X: pd.DataFrame, y: np.ndarray):
    print("\n" + "=" * 55)
    print("實驗 1：臨床分組")
    print("=" * 55)
    print(f"{'分組':<14} {'特徵數':>5} {'AUC':>8} {'±SD':>7}")
    print("-" * 38)
    for name, feats in GROUPS.items():
        auc, sd = cv_auc(X[feats], y)
        print(f"{name:<14} {len(feats):>5} {auc:>8.4f} {sd:>7.4f}")


def exp_leave_one_out(X: pd.DataFrame, y: np.ndarray):
    print("\n" + "=" * 55)
    print("實驗 2：逐一移除特徵（leave-one-out）")
    print("=" * 55)
    base_auc, base_sd = cv_auc(X[FEATURES_ALL], y)
    print(f"全部特徵 baseline: AUC={base_auc:.4f} (±{base_sd:.4f})\n")
    print(f"{'移除特徵':<12} {'移除後 AUC':>11} {'AUC 變化':>9}")
    print("-" * 36)
    results = []
    for feat in FEATURES_ALL:
        remaining = [f for f in FEATURES_ALL if f != feat]
        auc, _ = cv_auc(X[remaining], y)
        results.append((feat, auc, auc - base_auc))
    for feat, auc, delta in sorted(results, key=lambda x: x[2]):
        arrow = "▼" if delta < -0.005 else ("▲" if delta > 0.005 else " ")
        print(f"{LABELS[feat]:<12} {auc:>11.4f} {delta:>+9.4f}  {arrow}")


def exp_forward(X: pd.DataFrame, y: np.ndarray):
    print("\n" + "=" * 55)
    print("實驗 3：逐步增加特徵（forward selection）")
    print("=" * 55)
    print(f"{'#':>3}  {'加入特徵':<12} {'AUC':>8} {'±SD':>7}")
    print("-" * 36)
    remaining = list(FEATURES_ALL)
    selected: list[str] = []
    for step in range(1, 9):
        best_feat, best_auc, best_sd = None, -1.0, 0.0
        for feat in remaining:
            auc, sd = cv_auc(X[selected + [feat]], y)
            if auc > best_auc:
                best_feat, best_auc, best_sd = feat, auc, sd
        selected.append(best_feat)
        remaining.remove(best_feat)
        print(f"{step:>3}  {LABELS[best_feat]:<12} {best_auc:>8.4f} {best_sd:>7.4f}")
    print(f"\n最佳特徵組合（{len(selected)} 個）: {', '.join(LABELS[f] for f in selected)}")


def main():
    dat_path = sys.argv[1] if len(sys.argv) > 1 else "h252.dat"
    print(f"載入資料：{dat_path}")
    d = load_mortality_data(dat_path)
    y = d["DIED"].to_numpy()
    X = d[FEATURES_ALL]
    print(f"慢性病族群：n={len(d)}, 死亡={y.sum()} ({y.mean()*100:.1f}%)")
    print(f"5-fold CV（每折約 {y.sum()//5} 個死亡事件）")

    exp_subgroups(X, y)
    exp_leave_one_out(X, y)
    exp_forward(X, y)


if __name__ == "__main__":
    main()
