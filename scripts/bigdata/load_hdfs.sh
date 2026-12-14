#!/usr/bin/env bash
# 把本地 CSV 放进 HDFS 的 /raw/synthea/<表名>/（每张表一个目录）
set -euo pipefail
source "$(dirname "$0")/_common.sh"
[ -d bigdata/data/synthea/csv ] || { echo "先运行 gen_synthea.sh"; exit 1; }

echo "等待 NameNode 退出安全模式 ..."
for i in $(seq 1 30); do
  $C exec -T namenode hdfs dfsadmin -safemode wait >/dev/null 2>&1 && break || sleep 3
done

# 不使用 bind mount：把 CSV 复制进容器的临时目录
docker exec bd-namenode rm -rf /tmp/csv-src
docker cp bigdata/data/synthea/csv bd-namenode:/tmp/csv-src

$C exec -T namenode hdfs dfs -mkdir -p /user/hive/warehouse /tmp/hive /raw/synthea /warehouse/ods
$C exec -T namenode hdfs dfs -chmod -R 777 /user /tmp /warehouse
for t in $TABLES; do
  $C exec -T namenode hdfs dfs -mkdir -p /raw/synthea/$t
  $C exec -T namenode hdfs dfs -put -f /tmp/csv-src/$t.csv /raw/synthea/$t/
  echo "已上传 $t"
done
$C exec -T namenode hdfs dfs -du -h /raw/synthea
