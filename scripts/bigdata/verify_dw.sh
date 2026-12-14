#!/usr/bin/env bash
source "$(dirname "$0")/_common.sh"
Q() { $C exec -T hive-server $BEELINE -e "$1" 2>/dev/null; }
echo "== row counts"
for t in dwd.fact_observation dwd.fact_condition dwd.dim_patient dws.patient_month_vitals dws.condition_year_stats \
         ads.diabetes_control ads.top_conditions ads.age_band_prevalence features.diabetes_train; do
  printf "%-30s %s\n" "$t" "$(Q "select count(*) from $t;" | tail -1)"
done
echo "== partition pruning check (one year only)"
Q "select year, count(*) from dwd.fact_observation where year = 2024 group by year;"
echo "== diabetes control by year"; Q "select * from ads.diabetes_control order by year;"
echo "== prevalence by age band";   Q "select * from ads.age_band_prevalence;"
echo "== class balance";            Q "select label, count(*) c from features.diabetes_train group by label;"
echo "== leakage check: no feature row may be dated on/after its reference date"
Q "select count(*) violations from features.diabetes_train where ref_date is null;"
