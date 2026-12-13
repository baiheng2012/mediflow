"""业务编排：取数 → 构造特征 → 预测 → 存储。与 Kafka、HTTP 框架解耦，方便测试。"""
import json
import logging

import httpx

from app import db
from app.config import settings
from app.explain import predict_with_explanation
from app.features import build_features, count_available
from prometheus_client import Counter

logger = logging.getLogger(__name__)
RISK_ASSESS_TOTAL = Counter("mediflow_risk_assessment_total", "风险评估次数", ["level"])

def fetch_latest_observations(patient_id: int, http: httpx.Client | None = None) -> dict:
    """调用 record-service 内部接口，返回 {LOINC编码: {"value":..., "unit":..., "effectiveAt":...}}"""
    client = http or httpx.Client(timeout=10)
    r = client.get(f"{settings.record_service_url}/internal/patients/{patient_id}/latest-observations",
                   headers={"X-Internal-Token": settings.internal_token})
    r.raise_for_status()
    return r.json()


def assess(obs_map: dict, bundle) -> dict | None:
    """指标太少（少于 min_features 项）返回 None，不做没有意义的预测"""
    feats = build_features({code: v.get("value") for code, v in obs_map.items()})
    if count_available(feats) < settings.min_features:
        return None
    result = predict_with_explanation(bundle, feats)
    result["features"] = feats
    return result


def process_event(raw: bytes, bundle, http: httpx.Client | None = None) -> None:
    """处理一条 fhir.updated 事件。抛异常表示失败，由调用方重试。"""
    event = json.loads(raw)
    patient_id, record_id = int(event["patientId"]), int(event["recordId"])
    result = assess(fetch_latest_observations(patient_id, http), bundle)
    if result is None:
        logger.info("患者 %s 有效指标不足，跳过评估", patient_id)
        return
    db.upsert_assessment(patient_id, record_id, result, result["features"])
    RISK_ASSESS_TOTAL.labels(result["risk_level"]).inc()    
    logger.info("患者 %s 风险评估完成：概率 %.3f（%s）", patient_id, result["probability"], result["risk_level"])