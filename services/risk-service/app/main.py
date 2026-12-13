"""
风险预测服务接口（FastAPI，端口 8003）。身份来自网关写入的 X-User-Id / X-User-Role。
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app import db
from app.config import settings
from app.consumer import FhirUpdatedConsumer
from app.drift import compute_drift, overall_status
from app.explain import predict_with_explanation
from app.features import count_available
from app.model_store import load_bundle
from prometheus_client import make_asgi_app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("risk")

DISCLAIMER = "仅为学习演示：模型基于合成数据训练，不具备临床价值，不能用于真实诊疗。"


class State:
    bundle = None
    consumer = None


state = State()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()                                   # 数据库连不上就直接启动失败，问题一目了然
    try:
        state.bundle = load_bundle()
        state.consumer = FhirUpdatedConsumer(lambda: state.bundle)
        state.consumer.start()
    except Exception as e:     # noqa: BLE001
        logger.error("模型加载失败，服务以降级模式运行（预测接口返回 503）。请先运行训练：%s", e)
    yield
    if state.consumer:
        state.consumer.stop()


app = FastAPI(title="MediFlow Risk Service", version="0.1.0", lifespan=lifespan)
app.mount("/metrics", make_asgi_app())


def _need_model():
    if state.bundle is None:
        raise HTTPException(503, "模型未加载，请先训练并注册模型")
    return state.bundle


def _is_staff(role: str) -> bool:
    return role in ("DOCTOR", "ADMIN")


def _check_patient_access(patient_id: int, user_id: str, role: str) -> None:
    """患者只能看自己的；医生/管理员可看任何患者"""
    if _is_staff(role):
        return
    if role != "PATIENT" or str(patient_id) != user_id:
        raise HTTPException(403, "无权访问该患者的数据")


class PredictRequest(BaseModel):
    """手动输入指标做预测（医生用，不入库）。字段范围与 features.py 的合理范围一致"""
    bmi: float | None = Field(None, ge=8, le=80)
    fpg: float | None = Field(None, ge=20, le=800, description="空腹血糖 mg/dL")
    hba1c: float | None = Field(None, ge=3, le=20, description="糖化血红蛋白 %")
    sbp: float | None = Field(None, ge=50, le=300)
    dbp: float | None = Field(None, ge=30, le=200)
    total_chol: float | None = Field(None, ge=50, le=600, description="总胆固醇 mg/dL")


@app.get("/health")
def health():
    return {"status": "ok" if state.bundle else "degraded",
            "model_version": state.bundle.version if state.bundle else None,
            "consumer_alive": bool(state.consumer and state.consumer.is_alive())}


@app.get("/api/risk/patients/{patient_id}/latest")
def latest(patient_id: int, x_user_id: str = Header(...), x_user_role: str = Header(...)):
    """患者最近一次风险评估"""
    _check_patient_access(patient_id, x_user_id, x_user_role)
    row = db.latest(patient_id)
    if row is None:
        raise HTTPException(404, "暂无风险评估（可能尚无足够的检查指标）")
    return {**row, "disclaimer": DISCLAIMER}


@app.get("/api/risk/patients/{patient_id}/history")
def history(patient_id: int, limit: int = Query(20, ge=1, le=100),
            x_user_id: str = Header(...), x_user_role: str = Header(...)):
    """风险评估历史（按时间倒序）"""
    _check_patient_access(patient_id, x_user_id, x_user_role)
    return db.history(patient_id, limit)


@app.post("/api/risk/predict")
def predict(req: PredictRequest, x_user_role: str = Header(...)):
    """医生手动输入指标做预测（不入库），用于演示可解释性"""
    if not _is_staff(x_user_role):
        raise HTTPException(403, "仅医生或管理员可使用")
    feats = req.model_dump()
    if count_available(feats) < settings.min_features:
        raise HTTPException(400, f"至少需要 {settings.min_features} 项有效指标")
    return {**predict_with_explanation(_need_model(), feats), "disclaimer": DISCLAIMER}


@app.get("/api/risk/monitoring/drift")
def drift(limit: int = Query(200, ge=30, le=2000), x_user_role: str = Header(...)):
    """数据漂移监控：最近 N 条线上评估的特征分布 vs 训练分布（PSI）"""
    if not _is_staff(x_user_role):
        raise HTTPException(403, "仅医生或管理员可使用")
    bundle = _need_model()
    df = db.recent_features(limit)
    result = compute_drift(bundle.reference, df)
    return {"model_version": bundle.version, "samples": len(df),
            "overall": overall_status(result), "features": result,
            "note": "PSI<0.1 稳定；0.1~0.25 轻微漂移；≥0.25 显著漂移，建议排查或重训"}


@app.post("/api/risk/admin/reload")
def reload_model(x_user_role: str = Header(...)):
    """热更新：新模型被提升为 champion 后调用，无需重启服务"""
    if x_user_role != "ADMIN":
        raise HTTPException(403, "仅管理员可使用")
    state.bundle = load_bundle()
    return {"model_version": state.bundle.version}