"""
预测 + 可解释性。
XGBoost 的 pred_contribs=True 返回每个特征对预测的贡献（TreeSHAP 精确值，单位是 log-odds），
最后一列是偏置项。所有贡献加起来 = 模型原始输出，再过 sigmoid 就是概率。
所以"概率"和"解释"来自同一次计算，互相一致。
"""
import math

import pandas as pd
import xgboost as xgb

from app.features import FEATURE_INFO, FEATURES


def risk_level(p: float) -> str:
    """风险分层（阈值为演示用，真实场景需要临床校准）"""
    return "low" if p < 0.2 else "medium" if p < 0.5 else "high"


def _booster_and_range(model):
    """取底层 Booster，以及早停得到的最佳迭代范围（只用到最佳轮数的树，与 predict_proba 一致）"""
    booster = model.get_booster() if hasattr(model, "get_booster") else model
    try:
        return booster, (0, int(model.best_iteration) + 1)
    except Exception:     # noqa: BLE001   没有早停信息就用全部树
        return booster, (0, 0)


def predict_with_explanation(bundle, features: dict, top_k: int = 3) -> dict:
    """
    features：{特征名: 数值或None}。
    返回概率、风险等级、影响最大的 top_k 个因素、缺失的指标。
    缺失的特征不放进"主要因素"（它们的贡献来自模型对缺失的默认处理，展示出来会误导）。
    """
    X = pd.DataFrame([features], columns=FEATURES, dtype=float)   # None 自动变 NaN
    booster, rng = _booster_and_range(bundle.model)
    contribs = booster.predict(xgb.DMatrix(X), pred_contribs=True, iteration_range=rng)[0]
    margin = float(contribs.sum())
    prob = 1.0 / (1.0 + math.exp(-margin))

    factors = []
    for i, f in enumerate(FEATURES):
        if features.get(f) is None:
            continue
        label, unit, _ = FEATURE_INFO[f]
        c = float(contribs[i])
        factors.append({"feature": f, "label": label, "value": features[f], "unit": unit,
                        "contribution": round(c, 3),
                        "direction": "increase" if c > 0 else "decrease"})
    factors.sort(key=lambda x: abs(x["contribution"]), reverse=True)
    return {
        "probability": round(prob, 4),
        "risk_level": risk_level(prob),
        "top_factors": factors[:top_k],
        "missing": [FEATURE_INFO[f][0] for f in FEATURES if features.get(f) is None],
        "model_version": bundle.version,
    }