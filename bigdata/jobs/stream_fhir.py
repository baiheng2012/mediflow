"""
Structured Streaming job: consume Kafka topic fhir.updated.
  q1  parsed events -> HDFS Parquet (append, checkpointed)
  q2  per-patient count in 5-min windows sliding every 1 min; rows with count >= 3 are printed as ALERTS
  q3  total events per 1-min tumbling window (console)
Usage: spark-submit ... stream_fhir.py [run_seconds=180]
"""
import sys

from pyspark.sql import SparkSession, functions as F, types as T

RUN_SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
HDFS = "hdfs://namenode:9000"

spark = (SparkSession.builder.appName("stream-fhir-updated")
         .config("spark.sql.shuffle.partitions", "4").getOrCreate())
spark.sparkContext.setLogLevel("WARN")

# Payload written by record-service (fhir.updated)
schema = T.StructType([
    T.StructField("patientId", T.LongType()),
    T.StructField("recordId", T.LongType()),
    T.StructField("observationCodes", T.ArrayType(T.StringType())),
    T.StructField("resourceCount", T.IntegerType()),
])

raw = (spark.readStream.format("kafka")
       .option("kafka.bootstrap.servers", "kafka:29092")
       .option("subscribe", "fhir.updated")
       .option("startingOffsets", "latest")
       .option("failOnDataLoss", "false").load())

events = (raw.select(F.from_json(F.col("value").cast("string"), schema).alias("e"),
                     F.col("timestamp").alias("event_time"))     # Kafka message timestamp = event time
          .select("e.*", "event_time")
          .filter(F.col("patientId").isNotNull()))                # drop malformed messages

q1 = (events.writeStream.format("parquet").outputMode("append")
      .option("path", f"{HDFS}/warehouse/stream/fhir_events")
      .option("checkpointLocation", f"{HDFS}/checkpoints/fhir_events")
      .trigger(processingTime="10 seconds").start())

counts = (events.withWatermark("event_time", "10 minutes")
          .groupBy(F.window("event_time", "5 minutes", "1 minute"), "patientId").count())
q2 = (counts.filter(F.col("count") >= 3)
      .writeStream.outputMode("update").format("console").option("truncate", "false")
      .queryName("alerts").trigger(processingTime="10 seconds").start())

per_min = events.withWatermark("event_time", "10 minutes").groupBy(F.window("event_time", "1 minute")).count()
q3 = (per_min.writeStream.outputMode("update").format("console").option("truncate", "false")
      .queryName("per_minute").trigger(processingTime="10 seconds").start())

print("STREAM READY: listening on fhir.updated", flush=True)
spark.streams.awaitAnyTermination(RUN_SECONDS)       # timeout in seconds
for q in (q1, q2, q3):
    q.stop()
print("STREAM STOPPED", flush=True)
spark.stop()
