"""
离线漂移检查：拿一个 CSV 与训练时的参考分布比较。
用法：python -m training.drift_check training/data/drifted.csv
存在 alert 时退出码为 2（可接入定时任务/CI 告警）。
"""
import json
import sys
from pathlib import Path

import pandas as pd

from app.config import settings
from app.drift import compute_drift, overall_status


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("用法：python -m training.drift_check <csv文件>")
    ref = json.loads((Path(settings.models_dir) / "reference.json").read_text())
    res = compute_drift(ref, pd.read_csv(sys.argv[1]))
    print(f"{'特征':<12}{'PSI':>8}  状态     样本数  缺失率(线上/训练)")
    for f, v in res.items():
        if v["status"] == "insufficient":
            print(f"{f:<12}{'-':>8}  样本不足  {v['n']}")
        else:
            print(f"{f:<12}{v['psi']:>8.4f}  {v['status']:<8} {v['n']:>6}  {v['missing_rate']:.2f}/{v['ref_missing_rate']:.2f}")
    overall = overall_status(res)
    print("整体状态：", overall)
    sys.exit(2 if overall == "alert" else 0)


if __name__ == "__main__":
    main()