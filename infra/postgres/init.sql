-- 为每个微服务创建独立数据库（微服务原则：各服务数据隔离，不跨库查询）
-- 注意：此脚本只在数据卷首次初始化时执行；若要重跑：docker compose down -v 后再 up
CREATE DATABASE appointment_db;   -- 预约服务
CREATE DATABASE user_db;          -- 用户服务（第 2 步）
CREATE DATABASE record_db;        -- 病历服务（第 4 步）
CREATE DATABASE mlflow_db;        -- MLflow 元数据（第 5 步）
CREATE DATABASE risk_db;   -- 风险预测服务
