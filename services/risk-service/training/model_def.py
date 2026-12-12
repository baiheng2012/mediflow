"""模型定义：训练脚本和测试共用同一份超参数"""
import xgboost as xgb


def new_classifier(seed: int = 42, n_estimators: int = 300) -> xgb.XGBClassifier:
    return xgb.XGBClassifier(
        n_estimators=n_estimators, max_depth=4, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8,
        eval_metric="auc", early_stopping_rounds=30,   # 验证集 AUC 连续 30 轮不提升就停，防止过拟合
        tree_method="hist", random_state=seed,
        missing=float("nan"))                          # 原生处理缺失值，不填 0