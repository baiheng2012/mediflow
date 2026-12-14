"""配置：全部来自环境变量，没设置就用默认值"""
import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


BASE_DIR = Path(__file__).resolve().parent.parent    # services/risk-service/


@dataclass(frozen=True)
class Settings:
    # ---- Kafka ----
    kafka_bootstrap: str = _env("KAFKA_BOOTSTRAP", "localhost:9092")
    group_id: str = _env("KAFKA_GROUP_ID", "risk-service")
    topic_in: str = "fhir.updated"

    # ---- 取数：record-service 内部接口 ----
    record_service_url: str = _env("RECORD_SERVICE_URL", "http://localhost:8083")
    internal_token: str = _env("INTERNAL_TOKEN", "mediflow-internal-dev-token")

    # ---- 风险评估结果库 ----
    db_dsn: str = _env("RISK_DB_DSN", "dbname=risk_db user=mediflow password=mediflow123 host=localhost port=5432")

    # ---- MLflow（元数据存 Postgres，模型文件存本地目录）----
    mlflow_uri: str = _env("MLFLOW_URI", "postgresql+psycopg2://mediflow:mediflow123@localhost:5432/mlflow_db")
    mlflow_artifact_dir: str = _env("MLFLOW_ARTIFACT_DIR", str(BASE_DIR / "mlartifacts"))
    experiment_name: str = _env("EXPERIMENT_NAME", "diabetes-risk")
    model_name: str = _env("MODEL_NAME", "diabetes-risk")
    champion_alias: str = "champion"          # 线上使用的模型别名

    # ---- 本地兜底（MLflow 不可用时从这里加载）----
    models_dir: str = _env("MODELS_DIR", str(BASE_DIR / "models"))

    # ---- 推理策略 ----
    min_features: int = int(_env("MIN_FEATURES", "2"))   # 至少有几项有效指标才做预测，太少的预测没有意义


settings = Settings()