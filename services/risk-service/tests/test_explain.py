import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from app.drift import build_reference
from app.explain import predict_with_explanation
from app.features import FEATURES
from app.model_store import ModelBundle
from training.generate_data import generate
from training.model_def import new_classifier


@pytest.fixture(scope="module")
def bundle():
    df = generate(4000, seed=3)
    tr, va = train_test_split(df, test_size=0.25, random_state=3)
    model = new_classifier(3, n_estimators=150)
    model.fit(tr[FEATURES], tr["label"], eval_set=[(va[FEATURES], va["label"])], verbose=False)
    return ModelBundle(model, build_reference(tr), "test")


def test_model_beats_random(bundle):
    df = generate(2000, seed=9)
    auc = roc_auc_score(df["label"], bundle.model.predict_proba(df[FEATURES])[:, 1])
    assert auc > 0.7


def test_probability_consistent_with_predict_proba(bundle):
    """解释用的贡献值之和，必须与模型自己的概率一致（说明解释和预测来自同一计算）"""
    feats = {"bmi": 31.0, "fpg": 150.0, "hba1c": 7.5, "sbp": 140.0, "dbp": 90.0, "total_chol": 220.0}
    r = predict_with_explanation(bundle, feats)
    p = bundle.model.predict_proba(pd.DataFrame([feats], columns=FEATURES))[0, 1]
    assert abs(r["probability"] - p) < 1e-3


def test_higher_glucose_means_higher_risk(bundle):
    base = {"bmi": 26.0, "hba1c": 5.5, "sbp": 120.0, "dbp": 76.0, "total_chol": 190.0}
    low = predict_with_explanation(bundle, {**base, "fpg": 85.0})["probability"]
    high = predict_with_explanation(bundle, {**base, "fpg": 180.0})["probability"]
    assert high > low


def test_missing_features_not_listed_as_factors(bundle):
    r = predict_with_explanation(bundle, {"fpg": 170.0, "hba1c": 8.0, "bmi": None,
                                          "sbp": None, "dbp": None, "total_chol": None})
    assert {f["feature"] for f in r["top_factors"]} <= {"fpg", "hba1c"}
    assert "体质指数(BMI)" in r["missing"]