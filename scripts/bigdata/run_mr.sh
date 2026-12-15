#!/usr/bin/env bash
# Build the MapReduce jar, run it on HDFS (local runner), and compare with Hive's per-year counts.
set -euo pipefail
source "$(dirname "$0")/_common.sh"

echo "== build"
docker run --rm -v "$ROOT/bigdata/mapreduce":/src -v mf-m2-cache:/root/.m2 -w /src \
  maven:3.9-eclipse-temurin-17 sh -c "mvn -B -ntp -q package && chown -R $(id -u):$(id -g) target"

echo "== run (Hadoop local runner)"
docker cp bigdata/mapreduce/target/mr-jobs.jar bd-namenode:/tmp/mr-jobs.jar
docker exec bd-namenode hdfs dfs -rm -r -f /tmp/mr-out >/dev/null
docker exec bd-namenode hadoop jar /tmp/mr-jobs.jar com.mediflow.mr.ConditionsPerYear \
  /raw/synthea/conditions /tmp/mr-out 2>&1 \
  | grep -E "Map input records|Map output records|Combine input records|Combine output records|Reduce input records|Reduce output records|Exception|ERROR" || true

docker exec bd-namenode hdfs dfs -cat '/tmp/mr-out/part-r-*' | sort | tr '\t' ',' > bigdata/work/mr_years.csv
echo "MapReduce output: $(wc -l < bigdata/work/mr_years.csv) years"

echo "== compare with Hive (needs hive-server running)"
$C up -d hive-server >/dev/null 2>&1 || true
for i in $(seq 1 40); do $C exec -T hive-server $BEELINE -e "show databases;" >/dev/null 2>&1 && break || sleep 5; done
$C exec -T hive-server $BEELINE -e "select year, count(*) from ods.conditions group by year order by year;" 2>/dev/null \
  | tr -d '\r' | tail -n +2 | sort > bigdata/work/hive_years.csv
if diff -q bigdata/work/mr_years.csv bigdata/work/hive_years.csv >/dev/null; then
  echo "MATCH: MapReduce and Hive agree for every year"
else
  echo "MISMATCH:"; diff bigdata/work/mr_years.csv bigdata/work/hive_years.csv | head
  exit 1
fi
