"""风险评估结果存储（PostgreSQL risk_db）。每份病历对应一条评估，重复处理同一事件时覆盖（幂等）。"""
from contextlib import contextmanager

import pandas as pd
import psycopg2
from psycopg2.extras import Json, RealDictCursor

from app.config import settings
from app.features import FEATURES

DDL = """
create table if not exists risk_assessment (
    id bigserial primary key,
    patient_id bigint not null,
    record_id bigint not null unique,          -- 唯一：同一病历只保留一条，保证消费幂等
    probability double precision not null,
    risk_level varchar(10) not null,
    model_version varchar(30) not null,
    features jsonb not null,                   -- 模型输入，漂移监控用
    top_factors jsonb not null,
    missing jsonb not null,
    created_at timestamptz not null default now()
);
create index if not exists idx_risk_patient on risk_assessment(patient_id, created_at desc);
"""


@contextmanager
def cursor(dict_rows: bool = False):
    """每次操作新建连接：评估频率低，简单可靠；高并发时改用连接池"""
    conn = psycopg2.connect(settings.db_dsn)
    try:
        with conn:                      # 正常退出自动 commit，异常自动 rollback
            with conn.cursor(cursor_factory=RealDictCursor if dict_rows else None) as cur:
                yield cur
    finally:
        conn.close()


def init() -> None:
    with cursor() as cur:
        cur.execute(DDL)


def upsert_assessment(patient_id: int, record_id: int, r: dict, features: dict) -> None:
    with cursor() as cur:
        cur.execute(
            """insert into risk_assessment
                 (patient_id, record_id, probability, risk_level, model_version, features, top_factors, missing)
               values (%s,%s,%s,%s,%s,%s,%s,%s)
               on conflict (record_id) do update set
                 probability = excluded.probability, risk_level = excluded.risk_level,
                 model_version = excluded.model_version, features = excluded.features,
                 top_factors = excluded.top_factors, missing = excluded.missing, created_at = now()""",
            (patient_id, record_id, r["probability"], r["risk_level"], r["model_version"],
             Json(features), Json(r["top_factors"]), Json(r["missing"])))


_COLS = "id, patient_id, record_id, probability, risk_level, model_version, top_factors, missing, features, created_at"


def latest(patient_id: int) -> dict | None:
    with cursor(True) as cur:
        cur.execute(f"select {_COLS} from risk_assessment where patient_id=%s order by created_at desc limit 1",
                    (patient_id,))
        return cur.fetchone()


def history(patient_id: int, limit: int = 20) -> list[dict]:
    with cursor(True) as cur:
        cur.execute(f"select {_COLS} from risk_assessment where patient_id=%s order by created_at desc limit %s",
                    (patient_id, limit))
        return cur.fetchall()


def recent_features(limit: int = 200) -> pd.DataFrame:
    """最近 N 条评估使用的特征（漂移监控用）"""
    with cursor() as cur:
        cur.execute("select features from risk_assessment order by created_at desc limit %s", (limit,))
        rows = [r[0] for r in cur.fetchall()]
    return pd.DataFrame(rows, columns=FEATURES).astype(float)   # None → NaN