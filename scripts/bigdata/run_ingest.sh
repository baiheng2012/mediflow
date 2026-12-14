#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
$C exec -T spark-master /opt/spark/bin/spark-submit \
  --master spark://spark-master:7077 --executor-memory 2g --total-executor-cores 4 \
  /jobs/ingest_ods.py 2>&1 | grep -E "RECON|DDL|ERROR|Exception|Traceback" || true
test -s bigdata/work/ods.sql && echo "OK: bigdata/work/ods.sql 已生成" || { echo "作业失败，查看完整日志：去掉脚本里的 grep"; exit 1; }
