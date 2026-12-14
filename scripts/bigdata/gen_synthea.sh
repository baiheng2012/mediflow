#!/usr/bin/env bash
# 用 Synthea 生成合成患者（纯 CSV，不导出 FHIR，节省时间和磁盘）
# 用法：./scripts/bigdata/gen_synthea.sh [人口数=2000] [随机种子=42]
set -euo pipefail
source "$(dirname "$0")/_common.sh"
N=${1:-2000}; SEED=${2:-42}
SYN="$ROOT/bigdata/synthea"; OUT="$ROOT/bigdata/data/synthea"
mkdir -p "$SYN" "$OUT"
JAR="$SYN/synthea-with-dependencies.jar"
if [ ! -f "$JAR" ]; then
  echo "下载 Synthea ..."
  curl -fL -o "$JAR" https://github.com/synthetichealth/synthea/releases/download/master-branch-latest/synthea-with-dependencies.jar \
    || { echo "下载失败：请到 https://github.com/synthetichealth/synthea/releases 手动下载 synthea-with-dependencies.jar 放到 $SYN"; rm -f "$JAR"; exit 1; }
fi
cd "$SYN"
rm -rf output
java -Xmx3g -jar "$JAR" -p "$N" -s "$SEED" \
  --exporter.csv.export=true --exporter.fhir.export=false \
  --exporter.hospital.fhir.export=false --exporter.practitioner.fhir.export=false
rm -rf "$OUT/csv" && cp -r output/csv "$OUT/csv"
echo "== 生成结果（行数含表头）"
for t in $TABLES; do printf "%-14s %10s 行  %s\n" "$t" "$(wc -l < "$OUT/csv/$t.csv")" "$(du -h "$OUT/csv/$t.csv" | cut -f1)"; done
