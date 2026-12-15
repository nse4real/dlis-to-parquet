"""Tests for Delta Lake Medallion Gold builder, ACID run manifests & DuckDB queries."""

from __future__ import annotations

from pathlib import Path

from dlis_to_parquet import (
    ConversionConfig,
    DLISToParquetConverter,
    build_synthetic_northsea_dlis,
    load_gold_dataframe,
    load_runs_dataframe,
    query_lakehouse,
)


def test_delta_lakehouse_gold_and_duckdb_sql(tmp_path: Path) -> None:
    dlis_file = tmp_path / "northsea_delta.dlis"
    build_synthetic_northsea_dlis(dlis_file)

    out_root = tmp_path / "lakehouse"
    conv = DLISToParquetConverter(ConversionConfig(out_root=out_root))
    rep = conv.convert_file(dlis_file, out_root=out_root)

    assert rep.gold_rows_written == 2000
    assert (out_root / "gold" / "delta" / "well_logs_canonical" / "_delta_log").exists()
    assert (out_root / "manifests" / "delta" / "conversion_runs" / "_delta_log").exists()

    gold_df = load_gold_dataframe(out_root)
    assert len(gold_df) == 2000
    assert "VSH_LINEAR" in gold_df.columns
    assert "PHID" in gold_df.columns
    assert "ACOUSTIC_IMPEDANCE" in gold_df.columns
    assert gold_df["WASHOUT_FLAG"].sum() > 0

    runs_df = load_runs_dataframe(out_root)
    assert len(runs_df) == 4
    assert set(runs_df["index_domain"]) == {"DEPTH", "TIME"}

    # DuckDB analytical SQL across Gold Delta table
    sql_df = query_lakehouse(
        out_root,
        """
        SELECT _well_id,
               COUNT(*) AS samples,
               ROUND(AVG(GR_GAPI), 2) AS avg_gr,
               ROUND(AVG(PHID), 3) AS avg_phid
        FROM gold_logs
        WHERE DEPTH_M BETWEEN 2480 AND 2555
        GROUP BY _well_id
        """,
    )
    assert len(sql_df) == 1
    assert sql_df.loc[0, "samples"] > 400
    assert sql_df.loc[0, "avg_gr"] < 45.0  # Clean Brent Sandstone reservoir!
