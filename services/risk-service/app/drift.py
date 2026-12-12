"""
数据漂移监控：PSI（Population Stability Index，群体稳定性指标）。
思路：训练时记录每个特征的分布（10 个分位数分箱各占多少），
      线上把最近的数据按同样的箱子统计一遍，两个分布差得越多，PSI 越大。
经验阈值：PSI < 0.1 稳定；0.1~0.25 轻微漂移，关注；≥ 0.25 显著漂移，需要排查/重训。
"""
import numpy as np
import pandas as pd

from app.features import FEATURES

WARN, ALERT = 0.1, 0.25


def _bin_counts(values: np.ndarray, inner_edges: list[float]) -> np.ndarray:
    """按内部分箱边界统计每个箱的个数（共 len(edges)+1 个箱）"""
    idx = np.digitize(values, inner_edges)
    return np.bincount(idx, minlength=len(inner_edges) + 1).astype(float)


def build_reference(df: pd.DataFrame, bins: int = 10) -> dict:
    """从训练集生成参考分布（会随模型一起保存）"""
    ref = {}
    for f in FEATURES:
        s = df[f].dropna().to_numpy(dtype=float)
        edges = np.unique(np.quantile(s, np.linspace(0, 1, bins + 1)))
        inner = edges[1:-1].tolist()                 # 去掉最小/最大值，只留内部边界
        counts = _bin_counts(s, inner)
        ref[f] = {"edges": inner, "expected": (counts / counts.sum()).tolist(),
                  "missing_rate": float(df[f].isna().mean()), "n": int(len(s))}
    return ref


def psi(expected: np.ndarray, actual: np.ndarray, eps: float = 1e-4) -> float:
    """PSI = Σ (实际占比 - 期望占比) × ln(实际占比 / 期望占比)。eps 防止占比为 0 时 log 出错"""
    e = np.clip(np.asarray(expected, dtype=float), eps, None)
    a = np.clip(np.asarray(actual, dtype=float), eps, None)
    return float(np.sum((a - e) * np.log(a / e)))


def compute_drift(ref: dict, df: pd.DataFrame, min_samples: int = 30) -> dict:
    """对每个特征计算 PSI 和状态；样本不足 min_samples 的特征不下结论"""
    result = {}
    for f in FEATURES:
        s = df[f].dropna().to_numpy(dtype=float)
        r = ref[f]
        if len(s) < min_samples:
            result[f] = {"status": "insufficient", "n": int(len(s))}
            continue
        counts = _bin_counts(s, r["edges"])
        value = psi(np.array(r["expected"]), counts / counts.sum())
        result[f] = {
            "psi": round(value, 4),
            "status": "alert" if value >= ALERT else "warn" if value >= WARN else "ok",
            "n": int(len(s)),
            "missing_rate": round(float(df[f].isna().mean()), 3),
            "ref_missing_rate": round(r["missing_rate"], 3),
        }
    return result


def overall_status(result: dict) -> str:
    statuses = {v["status"] for v in result.values()}
    if "alert" in statuses:
        return "alert"
    if "warn" in statuses:
        return "warn"
    return "ok" if "ok" in statuses else "insufficient"