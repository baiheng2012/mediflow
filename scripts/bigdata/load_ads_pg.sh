#!/usr/bin/env bash
# Load ADS results into PostgreSQL (database dw_db) of the MAIN stack, so Grafana can query them.
# Requires: docker compose -f docker-compose.full.yml up -d postgres
set -euo pipefail
source "$(dirname "$0")/_common.sh"
docker exec mf-postgres psql -U mediflow -d postgres -tc "select 1 from pg_database where datname='dw_db'" | grep -q 1 \
  || docker exec mf-postgres psql -U mediflow -d postgres -c "create database dw_db"
docker exec mf-postgres rm -rf /tmp/export
docker cp bigdata/work/export mf-postgres:/tmp/export
docker exec -i mf-postgres psql -U mediflow -d dw_db -v ON_ERROR_STOP=1 <<'SQL'
create schema if not exists ads;
drop table if exists ads.diabetes_control, ads.top_conditions, ads.age_band_prevalence;
create table ads.diabetes_control (year int primary key, diabetic_patients int, with_hba1c int, controlled int, control_rate double precision);
create table ads.top_conditions (code text, description text, patients int);
create table ads.age_band_prevalence (age_band text primary key, patients int, diabetic int, prevalence double precision);
\copy ads.diabetes_control from '/tmp/export/ads_diabetes_control.csv' csv header
\copy ads.top_conditions from '/tmp/export/ads_top_conditions.csv' csv header
\copy ads.age_band_prevalence from '/tmp/export/ads_age_band_prevalence.csv' csv header
select 'diabetes_control' t, count(*) from ads.diabetes_control
union all select 'top_conditions', count(*) from ads.top_conditions
union all select 'age_band_prevalence', count(*) from ads.age_band_prevalence;
SQL
