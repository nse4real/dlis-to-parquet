# Microsoft Fabric Notebook — OneLake Well-Log Lakehouse Ingestion
# Attach your Fabric Lakehouse before running.

from pathlib import Path
from dlis_to_parquet import ConversionConfig, DLISToParquetConverter

BRONZE_FILES = Path("/lakehouse/default/Files/bronze/dlis")
LAKEHOUSE_FILES = Path("/lakehouse/default/Files/medallion")

converter = DLISToParquetConverter(
    ConversionConfig(
        out_root=LAKEHOUSE_FILES,
        array_mode="auto",
        compression="zstd",
        build_gold=True,
        emit_osdu=True,
    )
)

reports = converter.convert_batch(BRONZE_FILES, out_root=LAKEHOUSE_FILES)
for rep in reports:
    print(f"{rep.well_id}: {rep.ok_count} OK, {rep.fail_count} quarantined, {rep.gold_rows_written} Gold rows")

# Register Gold Delta Lake table directly into Fabric Lakehouse Tables/ for Direct Lake Power BI!
gold_spark_df = spark.read.format("delta").load("Files/medallion/gold/delta/well_logs_canonical")
gold_spark_df.write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable("well_logs_canonical")
