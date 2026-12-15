"""Measured storage & query-latency benchmark: Raw DLIS vs Parquet/Delta + DuckDB."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import dlisio
import duckdb
import numpy as np
import pyarrow as pa
from deltalake import DeltaTable

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from dlis_to_parquet import ConversionConfig, DLISToParquetConverter, build_synthetic_northsea_dlis  # noqa: E402
from dlis_to_parquet.visualize import render_benchmark_dashboard  # noqa: E402


def _dir_size_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.name.endswith(".json"))


def run_benchmarks(work_dir: Path, out_json: Path, out_chart: Path) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    bench_dlis = work_dir / "NORTHSEA-BENCH-20X.dlis"
    # scale_factor=20 creates ~25-30 MB RP66 binary with 40k main rows + 20k FMI(192) + 8k Sonic(64) + 12k NMR(32)
    build_synthetic_northsea_dlis(bench_dlis, scale_factor=20)
    raw_bytes = bench_dlis.stat().st_size

    # 1. Measure Parquet Snappy conversion
    snappy_root = work_dir / "lh_snappy"
    t0 = time.perf_counter()
    DLISToParquetConverter(
        ConversionConfig(compression="snappy", build_gold=False, write_delta_manifest=False, emit_osdu=False)
    ).convert_file(bench_dlis, out_root=snappy_root)
    snappy_sec = time.perf_counter() - t0
    snappy_bytes = sum(p.stat().st_size for p in (snappy_root / "silver").rglob("*.parquet"))

    # 2. Measure full Medallion Parquet ZSTD + Gold Delta + OSDU conversion
    zstd_root = work_dir / "lh_zstd"
    t0 = time.perf_counter()
    rep = DLISToParquetConverter(ConversionConfig(compression="zstd")).convert_file(
        bench_dlis, out_root=zstd_root
    )
    zstd_sec = time.perf_counter() - t0
    zstd_silver_bytes = sum(p.stat().st_size for p in (zstd_root / "silver").rglob("*.parquet"))
    gold_delta_bytes = sum(
        p.stat().st_size for p in (zstd_root / "gold" / "delta" / "well_logs_canonical").glob("*.parquet")
    )

    main_silver_parquet = next((zstd_root / "silver").rglob("*MAIN_60B*/data.parquet"))

    # 3. Query latency: On-demand dlisio parse + filter vs DuckDB Silver Parquet vs DuckDB Gold Delta
    # Median of 5 runs
    dlisio_times = []
    for _ in range(5):
        t0 = time.perf_counter()
        with dlisio.dlis.load(str(bench_dlis)) as (lf, *_):
            for fr in lf.frames:
                if fr.name == "MAIN_60B":
                    c = fr.curves()
                    d = c["DEPT"]
                    m = (d >= 2480.0) & (d <= 2555.0)
                    _ = float(np.mean(c["HCGR"][m])), float(np.mean(c["RHOZ"][m]))
        dlisio_times.append((time.perf_counter() - t0) * 1000.0)

    con = duckdb.connect()
    silver_times = []
    p_str = str(main_silver_parquet).replace("\\", "/")
    for _ in range(5):
        t0 = time.perf_counter()
        con.execute(
            f"SELECT AVG(HCGR), AVG(RHOZ) FROM read_parquet('{p_str}') WHERE DEPT BETWEEN 2480.0 AND 2555.0"
        ).fetchall()
        silver_times.append((time.perf_counter() - t0) * 1000.0)

    gold_dir = zstd_root / "gold" / "delta" / "well_logs_canonical"
    gold_times = []
    for _ in range(5):
        t0 = time.perf_counter()
        gold_tbl = pa.table(DeltaTable(str(gold_dir)).to_pyarrow_dataset().to_table())
        con.register("g", gold_tbl)
        con.execute(
            "SELECT AVG(GR_GAPI), AVG(PHID) FROM g WHERE DEPTH_M BETWEEN 2480.0 AND 2555.0"
        ).fetchall()
        gold_times.append((time.perf_counter() - t0) * 1000.0)
    con.close()

    dlisio_med = float(np.median(dlisio_times))
    silver_med = float(np.median(silver_times))
    gold_med = float(np.median(gold_times))

    results = {
        "dataset_label": f"NORTHSEA-BENCH-20X ({sum(f.rows for f in rep.frames):,} total samples across 4 frames, incl. 192-ch FMI)",
        "ingestion": {
            "snappy_seconds": round(snappy_sec, 3),
            "zstd_full_medallion_seconds": round(zstd_sec, 3),
            "throughput_mb_per_sec": round((raw_bytes / (1024 * 1024)) / zstd_sec, 2),
        },
        "storage": {
            "raw_dlis_mb": round(raw_bytes / (1024 * 1024), 2),
            "parquet_snappy_mb": round(snappy_bytes / (1024 * 1024), 2),
            "parquet_zstd_mb": round(zstd_silver_bytes / (1024 * 1024), 2),
            "gold_delta_mb": round(gold_delta_bytes / (1024 * 1024), 2),
            "zstd_compression_ratio": round(raw_bytes / max(1, zstd_silver_bytes), 2),
        },
        "query_latency": {
            "dlisio_cold_ms": round(dlisio_med, 2),
            "duckdb_silver_ms": round(silver_med, 2),
            "duckdb_gold_ms": round(gold_med, 2),
            "speedup_vs_dlisio": round(dlisio_med / max(0.01, silver_med), 1),
        },
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    render_benchmark_dashboard(out_json, out_chart)
    return results


if __name__ == "__main__":
    res = run_benchmarks(
        Path("benchmarks/out"),
        Path("benchmarks/results.json"),
        Path("docs/assets/benchmark_dashboard.png"),
    )
    print(json.dumps(res, indent=2))
