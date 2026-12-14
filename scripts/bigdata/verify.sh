#!/usr/bin/env bash
# 一致性检查：Spark 直接读 Parquet 的行数 == Hive 外部表的行数
set -euo pipefail
source "$(dirname "$0")/_common.sh"
declare -A S
while IFS=, read -r tag t n; do [ "$tag" = SPARKCOUNT ] && S[$t]=$n; done < <(
  $C exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 \
    --executor-memory 2g --total-executor-cores 4 /jobs/verify_ods.py 2>/dev/null)
bad=0
printf "%-14s %12s %12s\n" table spark hive
for t in $TABLES; do
  h=$($C exec -T hive-server $BEELINE -e "select count(*) from ods.$t;" | tail -1 | tr -d '\r')
  printf "%-14s %12s %12s %s\n" "$t" "${S[$t]:-?}" "$h" "$([ "${S[$t]:-x}" = "$h" ] && echo OK || { bad=1; echo MISMATCH; })"
done
echo "== 观测值按年份分布（分区表）"
$C exec -T hive-server $BEELINE -e "select year, count(*) c from ods.observations group by year order by year;"
echo "== 最常见的 10 个诊断"
$C exec -T hive-server $BEELINE -e "select description, count(*) c from ods.conditions group by description order by c desc limit 10;"
exit $bad
