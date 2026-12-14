"""用 Spark 直接读 Parquet 统计行数，供与 Hive 对比"""
from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("verify-ods").getOrCreate()
spark.sparkContext.setLogLevel("ERROR")
for t in ["patients", "encounters", "conditions", "observations", "medications"]:
    print(f"SPARKCOUNT,{t},{spark.read.parquet(f'hdfs://namenode:9000/warehouse/ods/{t}').count()}")
spark.stop()
