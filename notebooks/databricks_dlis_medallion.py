# Databricks notebook source
# MAGIC %md
# MAGIC # Subsurface Well-Log Medallion Pipeline (Azure Databricks + Unity Catalog)
# MAGIC Reads raw RP66 v1 `.dlis` files from ADLS Gen2 Bronze, converts to Silver Parquet + Gold Delta Lake,
# MAGIC and registers `well_logs_canonical` & `conversion_runs` into Unity Catalog.

# COMMAND ----------
# MAGIC %pip install dlisio pyarrow deltalake pydantic typer rich

# COMMAND ----------
from pathlib import Path
from pyspark.sql import SparkSession
from dlis_to_parquet import ConversionConfig, DLISToParquetConverter

dbutils.widgets.text("bronze_mount", "/Volumes/subsurface/raw/dlis_bronze")
dbutils.widgets.text("lakehouse_mount", "/Volumes/subsurface/lakehouse/medallion")
dbutils.widgets.text("uc_catalog", "subsurface")
dbutils.widgets.text("uc_schema", "well_logs")

bronze_dir = Path(dbutils.widgets.get("bronze_mount"))
out_root = Path(dbutils.widgets.get("lakehouse_mount"))
catalog = dbutils.widgets.get("uc_catalog")
schema = dbutils.widgets.get("uc_schema")

converter = DLISToParquetConverter(ConversionConfig(out_root=out_root, workers=4))
reports = converter.convert_batch(bronze_dir, out_root=out_root)
print(f"Processed {len(reports)} DLIS files -> {out_root}")

# COMMAND ----------
spark = SparkSession.builder.getOrCreate()
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")

gold_df = spark.read.format("delta").load(str(out_root / "gold" / "delta" / "well_logs_canonical"))
gold_df.write.mode("append").option("mergeSchema", "true").saveAsTable(
    f"{catalog}.{schema}.well_logs_canonical"
)

runs_df = spark.read.format("delta").load(str(out_root / "manifests" / "delta" / "conversion_runs"))
runs_df.write.mode("append").option("mergeSchema", "true").saveAsTable(
    f"{catalog}.{schema}.conversion_runs"
)

display(spark.sql(f"SELECT _well_id, COUNT(*) AS samples, AVG(PHID) AS avg_phid FROM {catalog}.{schema}.well_logs_canonical GROUP BY 1"))
