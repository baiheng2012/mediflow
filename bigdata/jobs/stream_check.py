"""Read back what the streaming job wrote to HDFS."""
from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("stream-check").getOrCreate()
spark.sparkContext.setLogLevel("ERROR")
df = spark.read.parquet("hdfs://namenode:9000/warehouse/stream/fhir_events")
print(f"STREAMCOUNT,{df.count()}")
df.groupBy("patientId").count().orderBy("patientId").show(20, False)
spark.stop()
