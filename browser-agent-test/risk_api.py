"""Scoring interface for the chronic-disease hospitalisation risk model.

    from risk_api import score, MODEL_CARD
    score({"AGEY1X": 68, "SEX": 2, "N_CHRONIC": 3, "ERTOTY1": 2, ...})
"""
import json
from pathlib import Path

import pandas as pd
from joblib import load as jload

_DIR = Path(__file__).parent / "model"
_BUNDLE = jload(_DIR / "model.joblib")
MODEL_CARD = json.loads((_DIR / "model_card.json").read_text(encoding="utf-8"))

FEATURES = _BUNDLE["features"]
_MEDIANS = _BUNDLE["medians"]
_PIPE = _BUNDLE["pipeline"]
_COEF = {f["name"]: f["coef_per_sd"] for f in MODEL_CARD["features"]}
_LABEL = {f["name"]: f["label"] for f in MODEL_CARD["features"]}
_THRESH = {t["target_sensitivity"]: t for t in MODEL_CARD["thresholds"]}


def _log_odds(p: float) -> float:
    import math
    p = max(1e-9, min(1 - 1e-9, p))
    return math.log(p / (1 - p))


def score_xai(values, sensitivity=0.80):
    """Like score() but returns all 16 feature contributions for XAI visualization.

    The contribution of feature i is:
        contrib_i = β_i × z_i   where z_i = (x_i − μ_i) / σ_i

    This is the exact linear SHAP decomposition for logistic regression:
      positive contribution → feature pushes probability above cohort average
      negative contribution → protective factor (pushes probability lower)

    Extra returned fields:
      all_contributions  list of all 16 features sorted by |contribution|
      baseline_logodds   log-odds at the cohort base rate (waterfall start)
      intercept          model intercept β₀
    """
    row = {f: values.get(f, _MEDIANS.get(f)) for f in FEATURES}
    X = pd.DataFrame([row])[FEATURES].astype(float)
    X = X.fillna(pd.Series(_MEDIANS))

    sc = _PIPE.named_steps["standardscaler"]
    lr = _PIPE.named_steps["logisticregression"]
    z = (X.to_numpy()[0] - sc.mean_) / sc.scale_
    contrib = {f: float(z[i] * _COEF[f]) for i, f in enumerate(FEATURES)}

    all_contributions = sorted(
        [
            {
                "feature": f,
                "label": _LABEL[f],
                "contribution": round(contrib[f], 4),
                "value": float(X[f].iloc[0]),
                "median": float(_MEDIANS.get(f, 0)),
                "direction": "positive" if contrib[f] >= 0 else "negative",
            }
            for f in FEATURES
        ],
        key=lambda x: -abs(x["contribution"]),
    )

    base = score(values, sensitivity=sensitivity)
    base["all_contributions"] = all_contributions
    base["baseline_logodds"] = round(_log_odds(MODEL_CARD["event_rate"]), 4)
    base["intercept"] = round(float(lr.intercept_[0]), 4)
    return base


def score(values, sensitivity=0.80, n_drivers=4):
    """values: dict of feature name -> number. Missing keys use the cohort median.

    Returns risk (0-1), tier, the threshold used, and the top drivers.
    """
    row = {f: values.get(f, _MEDIANS.get(f)) for f in FEATURES}
    X = pd.DataFrame([row])[FEATURES].astype(float)
    X = X.fillna(pd.Series(_MEDIANS))
    risk = float(_PIPE.predict_proba(X)[0, 1])

    t = _THRESH[sensitivity]
    hi = t["cutoff"]
    mid = _THRESH[0.50]["cutoff"]
    tier = "high" if risk >= hi else ("medium" if risk >= mid else "low")

    sc = _PIPE.named_steps["standardscaler"]
    z = (X.to_numpy()[0] - sc.mean_) / sc.scale_
    contrib = {f: float(z[i] * _COEF[f]) for i, f in enumerate(FEATURES)}
    drivers = sorted(contrib.items(), key=lambda kv: -kv[1])[:n_drivers]

    return {
        "risk": round(risk, 4),
        "tier": tier,
        "threshold_used": hi,
        "target_sensitivity": sensitivity,
        "expected_ppv_at_threshold": t["ppv"],
        "cohort_base_rate": MODEL_CARD["event_rate"],
        "drivers": [{"feature": f, "label": _LABEL[f], "contribution": round(v, 3)}
                    for f, v in drivers if v > 0],
    }
