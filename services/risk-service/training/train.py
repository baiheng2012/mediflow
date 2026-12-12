"""
训练脚本：训练 → 评估 → 发布门禁 → 记录到 MLflow → 注册 → 条件提升为 champion。

发布门禁（两道）：
  ① 测试集 AUC 低于阈值 → 不注册，脚本以非零退出码结束（CI 里会让流水线失败）
  ② 通过后注册为新版本；只有不低于当前 champion 的 AUC 才提升为 champion（否则保留旧模型）

用法（在 risk-service 目录下）：
  python -m training.train --data training/data/train.csv --auc-gate 0.75
"""
import argparse
import json
import sys
from pathlib import Path

import mlflow
import pandas as pd
from mlflow.tracking import MlflowClient
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import train_test_split

from app.config import settings
from app.drift import build_reference
from app.features import FEATURES
from training.model_def import new_classifier


def setup_mlflow() -> None:
    mlflow.set_tracking_uri(settings.mlflow_uri)
    mlflow.set_registry_uri(settings.mlflow_uri)
    if mlflow.get_experiment_by_name(settings.experiment_name) is None:
        # 元数据在 Postgres，模型文件放本地目录（file:// URI）
        mlflow.create_experiment(settings.experiment_name,
                                 artifact_location=Path(settings.mlflow_artifact_dir).resolve().as_uri())
    mlflow.set_experiment(settings.experiment_name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="training/data/train.csv")
    ap.add_argument("--auc-gate", type=float, default=0.75, help="测试集 AUC 低于此值则不发布")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--force", action="store_true", help="跳过 champion 对比，强制提升")
    args = ap.parse_args()

    df = pd.read_csv(args.data)
    X, y = df[FEATURES], df["label"]
    # 60% 训练 / 20% 验证（早停用）/ 20% 测试（只用于最终评估，不参与任何调参）
    X_tmp, X_te, y_tmp, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=args.seed)
    X_tr, X_va, y_tr, y_va = train_test_split(X_tmp, y_tmp, test_size=0.25, stratify=y_tmp, random_state=args.seed)

    model = new_classifier(args.seed)
    model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
    p = model.predict_proba(X_te)[:, 1]
    metrics = {"test_auc": float(roc_auc_score(y_te, p)),
               "test_pr_auc": float(average_precision_score(y_te, p)),
               "test_brier": float(brier_score_loss(y_te, p)),
               "test_positive_rate": float(y_te.mean()),
               "best_iteration": int(model.best_iteration)}
    passed = metrics["test_auc"] >= args.auc_gate
    reference = build_reference(X_tr)           # 训练集特征分布，用于线上漂移监控

    setup_mlflow()
    with mlflow.start_run(run_name="xgb-diabetes-risk") as run:
        mlflow.log_params({"n_train": len(X_tr), "n_test": len(X_te), "seed": args.seed,
                           "auc_gate": args.auc_gate, "features": ",".join(FEATURES),
                           "max_depth": 4, "learning_rate": 0.05})
        mlflow.log_metrics(metrics)
        mlflow.log_dict(reference, "reference.json")
        mlflow.set_tag("gate", "passed" if passed else "failed")
        print(f"测试集 AUC={metrics['test_auc']:.4f}  PR-AUC={metrics['test_pr_auc']:.4f}  "
              f"Brier={metrics['test_brier']:.4f}  (门禁 ≥ {args.auc_gate})")

        if not passed:
            print("❌ 发布门禁未通过：不注册模型。")
        else:
            mlflow.xgboost.log_model(model, name="model", registered_model_name=settings.model_name)
            client = MlflowClient()
            versions = client.search_model_versions(f"name='{settings.model_name}'")
            new_ver = max(versions, key=lambda v: int(v.version)).version
            client.set_model_version_tag(settings.model_name, new_ver, "test_auc", f"{metrics['test_auc']:.4f}")
            client.set_model_version_tag(settings.model_name, new_ver, "run_id", run.info.run_id)

            # 第二道门：不低于现任 champion 才提升
            champ_auc = None
            try:
                champ = client.get_model_version_by_alias(settings.model_name, settings.champion_alias)
                champ_auc = float(champ.tags.get("test_auc", -1))
            except Exception:      # noqa: BLE001   还没有 champion
                pass
            if args.force or champ_auc is None or metrics["test_auc"] >= champ_auc:
                client.set_registered_model_alias(settings.model_name, settings.champion_alias, new_ver)
                # 同时存一份本地副本，MLflow 不可用时服务仍能启动
                d = Path(settings.models_dir)
                d.mkdir(parents=True, exist_ok=True)
                model.save_model(str(d / "champion.json"))
                (d / "reference.json").write_text(json.dumps(reference))
                (d / "meta.json").write_text(json.dumps({"version": new_ver, "auc": metrics["test_auc"]}))
                print(f"✅ 已注册为版本 v{new_ver}，并提升为 {settings.champion_alias}"
                      + (f"（旧 champion AUC={champ_auc:.4f}）" if champ_auc is not None else "（首个版本）"))
            else:
                print(f"⚠️ 已注册为版本 v{new_ver}，但 AUC 低于现任 champion（{champ_auc:.4f}），不提升。")

    if not passed:
        sys.exit(1)       # 非零退出码：CI 流水线据此判定失败


if __name__ == "__main__":
    main()