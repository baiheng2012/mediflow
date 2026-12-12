"""
模型加载：优先从 MLflow 注册表按别名（champion）加载；失败则退回本地文件。
加载结果包含：模型、训练时的参考分布（用于漂移监控）、版本号。
"""
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import xgboost as xgb

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ModelBundle:
    model: object        # XGBClassifier
    reference: dict      # 训练集特征分布
    version: str


def _local_dir() -> Path:
    return Path(settings.models_dir)


def load_from_mlflow() -> ModelBundle:
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(settings.mlflow_uri)
    mlflow.set_registry_uri(settings.mlflow_uri)
    client = MlflowClient()
    mv = client.get_model_version_by_alias(settings.model_name, settings.champion_alias)
    model = mlflow.xgboost.load_model(f"models:/{settings.model_name}@{settings.champion_alias}")
    try:
        reference = mlflow.artifacts.load_dict(f"runs:/{mv.run_id}/reference.json")
    except Exception:    # noqa: BLE001  取不到就用本地副本
        reference = json.loads((_local_dir() / "reference.json").read_text())
    return ModelBundle(model, reference, f"v{mv.version}")


def load_from_local() -> ModelBundle:
    d = _local_dir()
    model = xgb.XGBClassifier()
    model.load_model(str(d / "champion.json"))
    reference = json.loads((d / "reference.json").read_text())
    meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
    return ModelBundle(model, reference, f"local-{meta.get('version', '?')}")


def load_bundle() -> ModelBundle:
    """先 MLflow，后本地。都失败则抛异常"""
    try:
        bundle = load_from_mlflow()
        logger.info("已从 MLflow 加载模型 %s", bundle.version)
        return bundle
    except Exception as e:    # noqa: BLE001
        logger.warning("MLflow 加载失败（%s），尝试本地文件", str(e)[:150])
    bundle = load_from_local()
    logger.info("已从本地加载模型 %s", bundle.version)
    return bundle