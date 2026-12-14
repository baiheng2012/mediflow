"""
Feature engineering for the diabetes risk model (patient-level, leakage-safe).
  label = 1 if the patient has a type 2 diabetes diagnosis, else 0
  reference date: cases -> diagnosis date; controls -> a deterministic pseudo-random date inside the observation span
  features: latest value in the 730 days STRICTLY BEFORE the reference date (never uses data from the diagnosis day or later)
Output: features.diabetes_train (Parquet + Hive) and /work/export/diabetes_train.csv with exactly the 6 columns risk-service uses.
"""
from functools import reduce

from pyspark.sql import functions as F

from common import W, export_csv, flush_ddl, get_spark, save

DIABETES = "44054006"
LOOKBACK_DAYS = 730
MODEL_FEATURES = ["bmi", "fpg", "hba1c", "sbp", "dbp", "total_chol"]     # must match risk-service app/features.py
spark = get_spark("feature-build")

obs = spark.read.parquet(f"{W}/dwd/fact_observation").select("patient_id", "obs_date", "feature", "value")
cond = spark.read.parquet(f"{W}/dwd/fact_condition")
dim = spark.read.parquet(f"{W}/dwd/dim_patient")

dia = cond.filter(F.col("code") == DIABETES).groupBy("patient_id").agg(F.min("start_date").alias("dx_date"))
span = obs.groupBy("patient_id").agg(F.min("obs_date").alias("d0"), F.max("obs_date").alias("d1"))

base = (dim.join(span, "patient_id").join(dia, "patient_id", "left")
        .withColumn("label", F.when(F.col("dx_date").isNotNull(), 1).otherwise(0))
        .withColumn("u", F.pmod(F.hash("patient_id"), F.lit(1000)) / 1000.0)    # deterministic "random" in [0,1)
        .withColumn("ref_date", F.when(F.col("label") == 1, F.col("dx_date"))
                    .otherwise(F.expr("date_add(d0, cast(datediff(d1, d0) * u as int))")))
        .withColumn("age_at_ref", F.floor(F.months_between("ref_date", "birth_date") / 12).cast("int"))
        .filter(F.col("age_at_ref") >= 18)
        .select("patient_id", "gender", "label", "ref_date", "age_at_ref"))


def latest(feature: str, alias: str):
    """Value of the most recent observation of `feature` (max over struct(date, value) ignores nulls)."""
    return F.max(F.when(F.col("feature") == feature, F.struct("obs_date", "value"))).getField("value").alias(alias)


win = (base.join(obs, "patient_id")
       .filter((F.col("obs_date") < F.col("ref_date"))                                   # strictly before: no leakage
               & (F.col("obs_date") >= F.expr(f"date_sub(ref_date, {LOOKBACK_DAYS})"))))
agg = (win.groupBy("patient_id", "gender", "label", "ref_date", "age_at_ref")
       .agg(latest("bmi", "bmi_raw"), latest("glucose", "fpg"), latest("hba1c", "hba1c"),
            latest("sbp", "sbp"), latest("dbp", "dbp"), latest("total_chol", "total_chol"),
            latest("weight", "weight"), latest("height", "height"),
            F.avg(F.when(F.col("feature") == "hba1c", F.col("value"))).alias("hba1c_mean"),
            F.stddev(F.when(F.col("feature") == "sbp", F.col("value"))).alias("sbp_std"),
            F.count(F.lit(1)).cast("int").alias("n_obs")))

feat = (agg.withColumn("bmi", F.coalesce("bmi_raw", F.col("weight") / F.pow(F.col("height") / 100, 2)))
        .select("patient_id", "gender", "label", "ref_date", "age_at_ref",
                *[F.round(c, 2).alias(c) for c in MODEL_FEATURES],
                F.round("hba1c_mean", 2).alias("hba1c_mean_730d"), F.round("sbp_std", 2).alias("sbp_std_730d"), "n_obs"))
n_valid = reduce(lambda a, b: a + b, [F.col(c).isNotNull().cast("int") for c in MODEL_FEATURES])
feat = feat.filter(n_valid >= 2)                    # same minimum as the online service

save(spark, feat, "features", "diabetes_train")
bal = {r["label"]: r["count"] for r in feat.groupBy("label").count().collect()}
print(f"RESULT,class_balance,negatives={bal.get(0, 0)},positives={bal.get(1, 0)}", flush=True)
for c in MODEL_FEATURES:
    print(f"RESULT,missing_rate,{c},{feat.filter(F.col(c).isNull()).count() / max(feat.count(), 1):.3f}", flush=True)

export_csv(feat, "/work/export/diabetes_train.csv", MODEL_FEATURES + ["label"])
flush_ddl("/work/features.sql")
spark.stop()
