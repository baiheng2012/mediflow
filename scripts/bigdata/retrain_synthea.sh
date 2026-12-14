#!/usr/bin/env bash
# Train the risk model on Synthea-derived features, registered separately as "diabetes-risk-synthea".
# The production champion ("diabetes-risk") and its local copy are NOT touched.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
set -a; source .env; set +a
[ -s services/risk-service/training/data/synthea_train.csv ] || { echo "run export_features.sh first"; exit 1; }
docker compose -f docker-compose.full.yml up -d postgres       # MLflow metadata lives here
sleep 8
mkdir -p services/risk-service/{models_synthea,mlartifacts}
docker run --rm --user root --network mediflow_mediflow \
  -e MLFLOW_URI="postgresql+psycopg2://mediflow:${POSTGRES_PASSWORD}@postgres:5432/mlflow_db" \
  -e EXPERIMENT_NAME=diabetes-risk-synthea -e MODEL_NAME=diabetes-risk-synthea \
  -e MODELS_DIR=/app/models_synthea -e GIT_PYTHON_REFRESH=quiet \
  -v "$ROOT/services/risk-service/app:/app/app:ro" \
  -v "$ROOT/services/risk-service/training:/app/training" \
  -v "$ROOT/services/risk-service/models_synthea:/app/models_synthea" \
  -v "$ROOT/services/risk-service/mlartifacts:/app/mlartifacts" \
  mediflow-risk-service python -m training.train --data training/data/synthea_train.csv --auc-gate 0.6
sudo chown -R "$USER:$USER" services/risk-service/models_synthea services/risk-service/mlartifacts
