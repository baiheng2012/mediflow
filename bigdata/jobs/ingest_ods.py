"""
ODS 入库作业：
  1) 读取 HDFS 上的原始 CSV（全部按字符串读，ODS 不做类型转换）
  2) 列名统一小写；事实表增加分区列 year（取日期前 4 位）
  3) 写成 Parquet（按 year 分区）
  4) 行数对账：Parquet 行数必须等于 CSV 行数，否则作业失败
  5) 生成 Hive 外部表 DDL 到 /work/ods.sql
"""
import sys

from pyspark.sql import SparkSession, functions as F

HDFS = "hdfs://namenode:9000"
# 表名 -> 用于推导分区列 year 的日期列（None 表示不分区）
TABLES = {"patients": None, "encounters": "start", "conditions": "start",
          "observations": "date", "medications": "start"}

spark = (SparkSession.builder.appName("ods-ingest")
         .config("spark.sql.shuffle.partitions", "8").getOrCreate())
spark.sparkContext.setLogLevel("WARN")

ddl = ["CREATE DATABASE IF NOT EXISTS ods;"]
failed = False

for table, date_col in TABLES.items():
    raw = spark.read.option("header", "true").csv(f"{HDFS}/raw/synthea/{table}")   # 不推断类型：全是 string
    df = raw.toDF(*[c.strip().lower() for c in raw.columns])
    raw_count = df.count()

    if date_col:
        if date_col not in df.columns:
            raise SystemExit(f"表 {table} 缺少日期列 {date_col}，实际列：{df.columns}")
        df = df.withColumn("year", F.coalesce(F.substring(F.col(date_col), 1, 4), F.lit("unknown")))

    target = f"{HDFS}/warehouse/ods/{table}"
    writer = df.write.mode("overwrite")
    (writer.partitionBy("year") if date_col else writer).parquet(target)

    ods_count = spark.read.parquet(target).count()
    ok = raw_count == ods_count
    failed |= not ok
    print(f"RECON,{table},csv={raw_count},parquet={ods_count},{'OK' if ok else 'MISMATCH'}", flush=True)

    cols = ", ".join(f"`{c}` string" for c in df.columns if c != "year")
    part = " PARTITIONED BY (year string)" if date_col else ""
    ddl += [f"DROP TABLE IF EXISTS ods.{table};",
            f"CREATE EXTERNAL TABLE ods.{table} ({cols}){part} STORED AS PARQUET LOCATION '{target}';"]
    if date_col:
        ddl.append(f"MSCK REPAIR TABLE ods.{table};")      # 让 Hive 发现 year=xxxx 子目录

with open("/work/ods.sql", "w", encoding="utf-8") as f:
    f.write("\n".join(ddl) + "\n")
print("DDL 已写入 /work/ods.sql")
spark.stop()
sys.exit(1 if failed else 0)
