"""
合成训练数据生成器。
⚠️ 完全虚构：特征之间的关系和患病概率由我们自己设定的公式产生，
   用途仅限演示 MLOps 流程（训练、门禁、版本管理、漂移监控），模型不具备任何临床价值。

用法：
  python -m training.generate_data --n 8000 --out training/data/train.csv
  python -m training.generate_data --n 1000 --seed 7 --drift --out training/data/drifted.csv   # 造"漂移"数据
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from app.features import FEATURES


def generate(n: int, seed: int = 42, drift: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.normal(50, 14, n).clip(18, 90)       # 年龄只用来制造特征间的相关性，不作为特征输出
    bmi = rng.normal(26 + 0.03 * (age - 50), 4, n).clip(15, 50)
    # 空腹血糖：正常人群 + 12% 的"血糖偏高人群"
    fpg = (rng.normal(95 + 0.35 * (bmi - 26) + 0.15 * (age - 50), 14, n)
           + rng.binomial(1, 0.12, n) * rng.normal(45, 20, n)).clip(50, 500)
    hba1c = (5.0 + (fpg - 90) * 0.018 + rng.normal(0, 0.35, n)).clip(3.5, 15)
    sbp = (rng.normal(118 + 0.4 * (age - 50) + 0.8 * (bmi - 26), 13, n)).clip(80, 230)
    dbp = (0.55 * sbp + 10 + rng.normal(0, 6, n)).clip(45, 140)
    chol = (rng.normal(185 + 0.25 * (age - 50) + 1.5 * (bmi - 26), 30, n)).clip(100, 400)

    if drift:      # 模拟人群变化（例如换了一家年龄更大、更胖的医院）
        fpg, bmi, sbp = fpg + 18, bmi + 3, sbp + 8

    # 患病概率：对数几率线性组合（系数是我们编的）
    z = (-2.2 + 0.05 * (fpg - 100) + 0.9 * (hba1c - 5.5) + 0.07 * (bmi - 26)
         + 0.012 * (sbp - 120) + 0.004 * (chol - 190))
    y = rng.binomial(1, 1 / (1 + np.exp(-z)))

    df = pd.DataFrame({"bmi": bmi, "fpg": fpg, "hba1c": hba1c, "sbp": sbp, "dbp": dbp, "total_chol": chol})
    # 模拟真实世界的缺失（完全随机缺失）：并不是每次就诊都测全所有指标
    for col, rate in {"bmi": 0.30, "fpg": 0.05, "hba1c": 0.20, "sbp": 0.08, "dbp": 0.08, "total_chol": 0.25}.items():
        df.loc[rng.random(n) < rate, col] = np.nan
    df["label"] = y
    return df[FEATURES + ["label"]].round(2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--drift", action="store_true")
    ap.add_argument("--out", default="training/data/train.csv")
    a = ap.parse_args()
    data = generate(a.n, a.seed, a.drift)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(a.out, index=False)
    print(f"已生成 {len(data)} 行 → {a.out}，阳性率 {data['label'].mean():.1%}")