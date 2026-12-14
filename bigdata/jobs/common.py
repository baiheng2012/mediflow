"""Shared helpers for the warehouse jobs: write Parquet, record Hive DDL, export small results as CSV."""
import csv
import os

from pyspark.sql import SparkSession

HDFS = "hdfs://namenode:9000"
W = f"{HDFS}/warehouse"

_ddl: list = []
_dbs: set = set()


def get_spark(name: str) -> SparkSession:
    spark = (SparkSession.builder.appName(name)
             .config("spark.sql.shuffle.partitions", "16").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    return spark


def save(spark, df, db: str, name: str, part: str = None) -> int:
    """Write df as Parquet to /warehouse/<db>/<name> and record the matching Hive external-table DDL."""
    path = f"{W}/{db}/{name}"
    writer = df.write.mode("overwrite")
    (writer.partitionBy(part) if part else writer).parquet(path)
    n = spark.read.parquet(path).count()
    print(f"BUILT,{db}.{name},{n}", flush=True)

    if db not in _dbs:
        _ddl.append(f"CREATE DATABASE IF NOT EXISTS {db};")
        _dbs.add(db)
    cols = ", ".join(f"`{c}` {t}" for c, t in df.dtypes if c != part)
    ptype = dict(df.dtypes).get(part) if part else None
    pclause = f" PARTITIONED BY (`{part}` {ptype})" if part else ""
    #_ddl += [f"DROP TABLE IF EXISTS {db}.{name};",
    #         f"CREATE EXTERNAL TABLE {db}.{name} ({cols}){pclause} STORED AS PARQUET LOCATION '{path}';"]
    _ddl.append(f"DROP TABLE IF EXISTS {db}.{name};")
    _ddl.append(f"CREATE EXTERNAL TABLE {db}.{name} ({cols}){pclause} STORED AS PARQUET LOCATION '{path}';")    
    if part:
        _ddl.append(f"MSCK REPAIR TABLE {db}.{name};")
    return n


def flush_ddl(path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(_ddl) + "\n")
    print(f"DDL written to {path}", flush=True)


def export_csv(df, path: str, columns=None) -> None:
    """Collect a SMALL dataframe on the driver and write a CSV (the driver container mounts /work)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cols = columns or df.columns
    rows = df.select(*cols).collect()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
    print(f"EXPORT,{path},{len(rows)}", flush=True)
