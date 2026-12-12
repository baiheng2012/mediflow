"""
特征定义：模型用哪些特征、从 FHIR 的哪些 LOINC 编码取、各自的合理范围。
训练脚本和线上服务共用这一个文件，保证"训练用的特征 = 线上用的特征"。
"""
import math

# 模型特征（顺序固定，不要随意改，改了要重新训练）
FEATURES = ["bmi", "fpg", "hba1c", "sbp", "dbp", "total_chol"]

# 特征 → (中文名, 单位, 合理范围)。范围用于再次防御：不信任上游数据
FEATURE_INFO = {
    "bmi":        ("体质指数(BMI)", "kg/m²", (8, 80)),
    "fpg":        ("空腹血糖", "mg/dL", (20, 800)),
    "hba1c":      ("糖化血红蛋白", "%", (3, 20)),
    "sbp":        ("收缩压", "mmHg", (50, 300)),
    "dbp":        ("舒张压", "mmHg", (30, 200)),
    "total_chol": ("总胆固醇", "mg/dL", (50, 600)),
}

# 特征 / 原始指标 → LOINC 编码（与 extractor 的 terminology.py 一致）
LOINC = {
    "fpg": "1558-6", "hba1c": "4548-4", "sbp": "8480-6", "dbp": "8462-4",
    "total_chol": "2093-3", "bmi": "39156-5", "weight": "29463-7", "height": "8302-2",
}


def _num(v):
    """安全转 float，失败或非有限数返回 None"""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def build_features(obs: dict) -> dict:
    """
    把 {LOINC编码: 数值} 转成模型特征 {特征名: 数值或None}。
    - BMI 优先用 39156-5；没有则用体重(kg)和身高(cm)计算
    - 超出合理范围的值当作缺失（宁缺毋滥，XGBoost 能处理缺失）
    """
    g = lambda code: _num(obs.get(code))
    feats = {f: g(LOINC[f]) for f in ("fpg", "hba1c", "sbp", "dbp", "total_chol", "bmi")}
    if feats["bmi"] is None:
        w, h = g(LOINC["weight"]), g(LOINC["height"])
        if w and h and h > 0:
            feats["bmi"] = w / ((h / 100) ** 2)
    out = {}
    for f in FEATURES:
        v = feats.get(f)
        lo, hi = FEATURE_INFO[f][2]
        out[f] = round(v, 2) if v is not None and lo <= v <= hi else None
    return out


def count_available(feats: dict) -> int:
    """有效（非缺失）特征个数"""
    return sum(1 for v in feats.values() if v is not None)