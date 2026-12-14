#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
SRC=bigdata/work/export/diabetes_train.csv
[ -s "$SRC" ] || { echo "run run_dw.sh first"; exit 1; }
mkdir -p services/risk-service/training/data
cp "$SRC" services/risk-service/training/data/synthea_train.csv
echo "rows (without header): $(($(wc -l < "$SRC") - 1))"
head -3 "$SRC"
echo "class balance (label column is last):"
awk -F, 'NR>1{gsub(/\r/,"",$NF); c[$NF]++} END{for(k in c) print "  label="k": "c[k]}' "$SRC"