"""
DWS (summary) and ADS (application) layers.
  dws.patient_month_vitals   patient x month averages and blood-pressure control rate
  dws.condition_year_stats   new patients per diagnosis per year (2017-2025)
  ads.diabetes_control       per year: diabetic patients, how many have HbA1c, share with HbA1c < 7%
  ads.top_conditions         most common disorders
  ads.age_band_prevalence    type 2 diabetes prevalence by age band
ADS tables are also exported as CSV (loaded into PostgreSQL by load_ads_pg.sh).
"""
from pyspark.sql import functions as F

from common import W, export_csv, flush_ddl, get_spark, save

DIABETES = "44054006"        # SNOMED: Diabetes mellitus type 2
FEATS = ["sbp", "dbp", "bmi", "glucose", "hba1c", "total_chol", "weight", "height"]
spark = get_spark("dws-ads-build")

obs = spark.read.parquet(f"{W}/dwd/fact_observation")
cond = spark.read.parquet(f"{W}/dwd/fact_condition")
dim = spark.read.parquet(f"{W}/dwd/dim_patient")

# one row per patient per day, one column per feature
wide = obs.groupBy("patient_id", "obs_date").pivot("feature", FEATS).agg(F.first("value")).cache()

# ---------------- DWS ----------------
paired = F.col("sbp").isNotNull() & F.col("dbp").isNotNull()
monthly = (wide.withColumn("month", F.date_format("obs_date", "yyyy-MM"))
           .withColumn("bp_ok", F.when(paired & (F.col("sbp") < 140) & (F.col("dbp") < 90), 1.0)
                       .when(paired, 0.0))
           .groupBy("patient_id", "month")
           .agg(F.round(F.avg("sbp"), 1).alias("avg_sbp"), F.round(F.avg("dbp"), 1).alias("avg_dbp"),
                F.round(F.avg("bmi"), 1).alias("avg_bmi"), F.round(F.avg("glucose"), 1).alias("avg_glucose"),
                F.round(F.avg("hba1c"), 2).alias("avg_hba1c"),
                F.round(F.avg("bp_ok"), 3).alias("bp_controlled_rate"),
                F.count(F.lit(1)).cast("int").alias("n_visit_days")))
save(spark, monthly, "dws", "patient_month_vitals")

first_dx = cond.groupBy("patient_id", "code", "description").agg(F.min("start_date").alias("first_date"))
cond_year = (first_dx.withColumn("year", F.year("first_date")).filter(F.col("year").between(2017, 2025))
             .groupBy("code", "description", "year")
             .agg(F.countDistinct("patient_id").cast("int").alias("new_patients")))
save(spark, cond_year, "dws", "condition_year_stats")

# ---------------- ADS ----------------
dia = (cond.filter(F.col("code") == DIABETES).groupBy("patient_id")
       .agg(F.min("start_date").alias("dx_date")))
years = spark.range(2017, 2026).select(F.col("id").cast("int").alias("year"))
dia_y = dia.crossJoin(years).filter(F.col("dx_date") <= F.expr("make_date(year, 12, 31)"))
a1c = (wide.filter(F.col("hba1c").isNotNull())
       .groupBy("patient_id", F.year("obs_date").alias("year"))
       .agg(F.max(F.struct("obs_date", "hba1c")).alias("s"))
       .select("patient_id", "year", F.col("s.hba1c").alias("hba1c")))     # latest HbA1c in that year
control = (dia_y.join(a1c, ["patient_id", "year"], "left").groupBy("year")
           .agg(F.count(F.lit(1)).cast("int").alias("diabetic_patients"),
                F.count("hba1c").cast("int").alias("with_hba1c"),
                F.sum(F.when(F.col("hba1c") < 7, 1).otherwise(0)).cast("int").alias("controlled"))
           .withColumn("control_rate", F.round(F.col("controlled") / F.col("with_hba1c"), 4))
           .orderBy("year"))
save(spark, control, "ads", "diabetes_control")

top = (cond.filter(F.col("description").contains("(disorder)"))
       .groupBy("code", "description").agg(F.countDistinct("patient_id").cast("int").alias("patients"))
       .orderBy(F.desc("patients")).limit(20))
save(spark, top, "ads", "top_conditions")

band = (dim.join(dia, "patient_id", "left").groupBy("age_band")
        .agg(F.count(F.lit(1)).cast("int").alias("patients"),
             F.sum(F.when(F.col("dx_date").isNotNull(), 1).otherwise(0)).cast("int").alias("diabetic"))
        .withColumn("prevalence", F.round(F.col("diabetic") / F.col("patients"), 4)).orderBy("age_band"))
save(spark, band, "ads", "age_band_prevalence")

for name, df in [("ads_diabetes_control", control), ("ads_top_conditions", top), ("ads_age_band_prevalence", band)]:
    export_csv(df, f"/work/export/{name}.csv")
control.show(truncate=False)
flush_ddl("/work/dws_ads.sql")
spark.stop()
