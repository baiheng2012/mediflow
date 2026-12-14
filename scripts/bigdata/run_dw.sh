#!/usr/bin/env bash
# Build DWD -> DWS/ADS -> features with Spark, then register Hive tables
set -euo pipefail
source "$(dirname "$0")/_common.sh"
rm -f bigdata/work/dwd.sql bigdata/work/dws_ads.sql bigdata/work/features.sql

for job in dwd_build dws_ads_build feature_build; do
  echo "=== $job"
  $C exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 \
    --executor-memory 2g --total-executor-cores 4 /jobs/$job.py 2>&1 \
    | grep -E "BUILT|RESULT|EXPORT|^\+|^\|ERROR|Exception|Traceback|Error" || true
done
for f in dwd dws_ads features; do
  test -s bigdata/work/$f.sql || { echo "FAILED: $f.sql missing. Re-run the job without the grep filter to see the error."; exit 1; }
done

echo "=== registering Hive tables"
for f in dwd dws_ads features; do
  $C exec -T hive-server $BEELINE -f /work/$f.sql >/dev/null 2>&1 || { echo "Hive DDL failed for $f"; exit 1; }
done
for db in dwd dws ads features; do echo "-- $db"; $C exec -T hive-server $BEELINE -e "show tables in $db;" 2>/dev/null; done
