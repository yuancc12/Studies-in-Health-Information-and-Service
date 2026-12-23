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
