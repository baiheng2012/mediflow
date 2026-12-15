#!/usr/bin/env bash
# Run the streaming job for N seconds (default 180). First run downloads the Kafka connector (needs internet).
set -euo pipefail
source "$(dirname "$0")/_common.sh"
$C exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.1 --conf spark.jars.ivy=/tmp/ivy \
  --executor-memory 1g --total-executor-cores 2 /jobs/stream_fhir.py "${1:-180}" 2>/dev/null
