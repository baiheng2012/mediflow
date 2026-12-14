"""
DWD (detail layer): typed, de-duplicated, plausibility-checked facts.
  dwd.fact_observation  only the LOINC codes we use; value as double; out-of-range values dropped; partitioned by year
  dwd.fact_condition    start date typed, de-duplicated; partitioned by year
  dwd.dim_patient       gender, birth date, age (as of 2025-12-31, or at death), age band
"""
from pyspark.sql import functions as F

from common import W, flush_ddl, get_spark, save

REF_DATE = "2025-12-31"          # fixed reference date so results are reproducible
# LOINC code -> (feature name, plausible low, plausible high)
OBS = {
    "8480-6": ("sbp", 50, 300), "8462-4": ("dbp", 30, 200), "39156-5": ("bmi", 8, 80),
    "29463-7": ("weight", 2, 400), "8302-2": ("height", 30, 250), "4548-4": ("hba1c", 3, 20),
    "2339-0": ("glucose", 20, 800), "2345-7": ("glucose", 20, 800), "2093-3": ("total_chol", 50, 600),
}

spark = get_spark("dwd-build")

# ---- fact_observation ----
raw = spark.read.parquet(f"{W}/ods/observations")
mapping = spark.createDataFrame([(c, f, float(lo), float(hi)) for c, (f, lo, hi) in OBS.items()],
                                ["code", "feature", "lo", "hi"])
typed = (raw.join(F.broadcast(mapping), "code")
         .withColumn("value", F.col("value").cast("double"))
         .withColumn("obs_date", F.to_date(F.substring("date", 1, 10))))
valid = typed.filter(F.col("value").isNotNull() & F.col("obs_date").isNotNull()
                     & F.col("value").between(F.col("lo"), F.col("hi")))
obs = (valid.select(F.col("patient").alias("patient_id"), "obs_date", "code", "feature", "value",
                    F.col("units").alias("unit"), F.year("obs_date").alias("year"))
       .dropDuplicates(["patient_id", "obs_date", "code"]))
print(f"RESULT,observations matched={typed.count()},kept={obs.count()}", flush=True)
save(spark, obs, "dwd", "fact_observation", part="year")

# ---- fact_condition ----
cond = (spark.read.parquet(f"{W}/ods/conditions")
        .select(F.col("patient").alias("patient_id"), F.to_date("start").alias("start_date"), "code", "description")
        .filter(F.col("start_date").isNotNull())
        .dropDuplicates(["patient_id", "code", "start_date"])
        .withColumn("year", F.year("start_date")))
save(spark, cond, "dwd", "fact_condition", part="year")

# ---- dim_patient ----
end = F.coalesce(F.to_date("death_date"), F.lit(REF_DATE).cast("date"))
dim = (spark.read.parquet(f"{W}/ods/patients")
       .select(F.col("id").alias("patient_id"), "gender",
               F.to_date("birthdate").alias("birth_date"), F.to_date("deathdate").alias("death_date"))
       .withColumn("age", F.floor(F.months_between(end, F.col("birth_date")) / 12).cast("int"))
       .withColumn("age_band", F.when(F.col("age") < 18, "0-17").when(F.col("age") < 40, "18-39")
                   .when(F.col("age") < 65, "40-64").otherwise("65+")))
save(spark, dim, "dwd", "dim_patient")

flush_ddl("/work/dwd.sql")
spark.stop()
