"""Delta Lake Medallion Gold builder, ACID run manifests, and DuckDB query engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from deltalake import DeltaTable, write_deltalake

from .models import IndexDomain, RunReport
from .pwls import convert_unit, normalize_mnemonic

_GOLD_COLUMNS = [
    "DEPTH_M",
    "GR_GAPI",
    "RHOB_G_CM3",
    "NPHI_V_V",
    "RT_OHMM",
    "DTC_US_FT",
    "CALI_IN",
    "PEF_B_E",
    "SP_MV",
    "VSH_LINEAR",
    "PHID",
    "ACOUSTIC_IMPEDANCE",
    "WASHOUT_FLAG",
    "_well_id",
    "_lf_id",
    "_frame_id",
    "_run_id",
    "_qa_grade",
]

_CANONICAL_OUTPUT_COL = {
    "DEPTH": ("DEPTH_M", "m"),
    "GR": ("GR_GAPI", "gAPI"),
    "RHOB": ("RHOB_G_CM3", "g/cm3"),
    "NPHI": ("NPHI_V_V", "v/v"),
    "RT": ("RT_OHMM", "ohm.m"),
    "DTC": ("DTC_US_FT", "us/ft"),
    "CALI": ("CALI_IN", "in"),
    "PEF": ("PEF_B_E", "b/e"),
    "SP": ("SP_MV", "mV"),
}


def append_run_manifest(out_root: Path | str, report: RunReport) -> Path:
    """Append frame-level run audit records into a Delta Lake manifest table."""
    root = Path(out_root)
    delta_dir = root / "manifests" / "delta" / "conversion_runs"
    delta_dir.mkdir(parents=True, exist_ok=True)

    osdu_by_lf = {lf.lf_id: lf.osdu_manifest_path for lf in report.logical_files}
    rows: list[dict[str, Any]] = []
    for fr in report.frames:
        rows.append(
            {
                "run_id": report.run_id,
                "timestamp_utc": report.timestamp_utc,
                "source_file": report.source_file,
                "sha256": report.sha256,
                "source_bytes": int(report.source_bytes),
                "well_id": fr.well_id,
                "lf_id": fr.lf_id,
                "frame_id": fr.frame_id,
                "index_domain": fr.index_domain.value,
                "rows": int(fr.rows),
                "cols": int(fr.cols),
                "status": "OK" if fr.ok else "QUARANTINED",
                "qa_grade": fr.qa_grade,
                "qa_score": float(fr.qa_score),
                "silver_path": fr.silver_path,
                "osdu_manifest_path": osdu_by_lf.get(fr.lf_id, ""),
                "error": fr.error or "",
            }
        )

    if not rows:
        rows.append(
            {
                "run_id": report.run_id,
                "timestamp_utc": report.timestamp_utc,
                "source_file": report.source_file,
                "sha256": report.sha256,
                "source_bytes": int(report.source_bytes),
                "well_id": report.well_id,
                "lf_id": "",
                "frame_id": "",
                "index_domain": "UNKNOWN",
                "rows": 0,
                "cols": 0,
                "status": "QUARANTINED" if report.quarantined else "NO_FRAMES",
                "qa_grade": "FAIL" if report.quarantined else "WARN",
                "qa_score": 0.0,
                "silver_path": "",
                "osdu_manifest_path": "",
                "error": report.quarantined[0].error_detail if report.quarantined else "No frames found",
            }
        )

    df = pd.DataFrame(rows)
    table = pa.Table.from_pandas(df, preserve_index=False)
    write_deltalake(
        str(delta_dir),
        table,
        mode="append",
        schema_mode="merge",
    )
    return delta_dir


def _build_gold_frame_df(
    silver_parquet: Path,
    *,
    well_id: str,
    lf_id: str,
    frame_id: str,
    run_id: str,
    qa_grade: str,
) -> pd.DataFrame | None:
    """Map a depth-indexed Silver Parquet frame into the canonical Gold schema."""
    table = pq.read_table(silver_parquet)
    if table.num_rows == 0:
        return None

    meta = table.schema.metadata or {}
    channels_meta = json.loads(meta.get(b"dlis.channels", b"{}").decode("utf-8"))
    index_col = meta.get(b"dlis.index_channel", b"").decode("utf-8")

    # Identify scalar canonical columns
    extracted: dict[str, np.ndarray] = {}
    for col_name in table.schema.names:
        if col_name.startswith("_"):
            continue
        col = table[col_name]
        # Skip fixed-size lists or binary blobs in scalar Gold table
        if pa.types.is_fixed_size_list(col.type) or pa.types.is_list(col.type) or pa.types.is_binary(col.type):
            continue
        try:
            raw = col.to_numpy(zero_copy_only=False).astype(np.float64)
        except Exception:
            continue

        pwls = normalize_mnemonic(col_name)
        canon_key = "DEPTH" if col_name == index_col else pwls.canonical_name
        if canon_key not in _CANONICAL_OUTPUT_COL:
            continue
        gold_col, target_unit = _CANONICAL_OUTPUT_COL[canon_key]
        if gold_col in extracted:
            continue
        src_unit = (channels_meta.get(col_name) or {}).get("units") or ""
        converted = convert_unit(raw, src_unit, target_unit)
        extracted[gold_col] = converted

    if "DEPTH_M" not in extracted or len(extracted) < 2:
        return None

    n = table.num_rows
    df = pd.DataFrame({c: np.full(n, np.nan, dtype=np.float64) for c in _GOLD_COLUMNS[:12]})
    for col_name, arr in extracted.items():
        df[col_name] = arr

    # Derived petrophysical & geophysical features
    gr = df["GR_GAPI"].to_numpy()
    valid_gr = gr[~np.isnan(gr)]
    if len(valid_gr) >= 10:
        gr_min = float(np.percentile(valid_gr, 5))
        gr_max = float(np.percentile(valid_gr, 95))
        if gr_max > gr_min:
            df["VSH_LINEAR"] = np.clip((gr - gr_min) / (gr_max - gr_min), 0.0, 1.0)

    rhob = df["RHOB_G_CM3"].to_numpy()
    if not np.all(np.isnan(rhob)):
        df["PHID"] = (2.65 - rhob) / (2.65 - 1.0)

    dtc = df["DTC_US_FT"].to_numpy()
    if not np.all(np.isnan(rhob)) and not np.all(np.isnan(dtc)):
        # Acoustic impedance AI = RHOB (g/cm3) * Vp (m/s), where Vp = 304800 / DTC(us/ft)
        with np.errstate(divide="ignore", invalid="ignore"):
            vp_m_s = np.where(dtc > 1e-3, 304800.0 / dtc, np.nan)
            df["ACOUSTIC_IMPEDANCE"] = rhob * vp_m_s

    cali = df["CALI_IN"].to_numpy()
    if not np.all(np.isnan(cali)):
        med_cali = float(np.nanmedian(cali))
        df["WASHOUT_FLAG"] = np.where(np.isnan(cali), False, (cali - med_cali) > 2.0)
    else:
        df["WASHOUT_FLAG"] = False

    df["_well_id"] = well_id
    df["_lf_id"] = lf_id
    df["_frame_id"] = frame_id
    df["_run_id"] = run_id
    df["_qa_grade"] = qa_grade
    return df[_GOLD_COLUMNS]


def build_gold_canonical_table(
    out_root: Path | str, report: RunReport
) -> tuple[Path | None, int]:
    """Append curated depth-indexed petrophysical frames into Gold Delta Lake."""
    root = Path(out_root)
    gold_dir = root / "gold" / "delta" / "well_logs_canonical"

    frames_dfs: list[pd.DataFrame] = []
    for fr in report.frames:
        if not fr.ok or fr.index_domain != IndexDomain.DEPTH or not fr.silver_path:
            continue
        if fr.qa_grade == "FAIL":
            continue
        gdf = _build_gold_frame_df(
            Path(fr.silver_path),
            well_id=fr.well_id,
            lf_id=fr.lf_id,
            frame_id=fr.frame_id,
            run_id=report.run_id,
            qa_grade=fr.qa_grade,
        )
        if gdf is not None and len(gdf) > 0:
            frames_dfs.append(gdf)

    if not frames_dfs:
        return None, 0

    combined = pd.concat(frames_dfs, ignore_index=True)
    gold_dir.mkdir(parents=True, exist_ok=True)
    pa_table = pa.Table.from_pandas(combined, preserve_index=False)
    write_deltalake(
        str(gold_dir),
        pa_table,
        mode="append",
        schema_mode="merge",
    )
    return gold_dir, len(combined)


def query_lakehouse(out_root: Path | str, sql: str) -> pd.DataFrame:
    """Execute DuckDB SQL with convenient views (`gold_logs`, `conversion_runs`, `silver_logs`)."""
    root = Path(out_root)
    con = duckdb.connect()
    try:
        gold_dir = root / "gold" / "delta" / "well_logs_canonical"
        if gold_dir.exists() and (gold_dir / "_delta_log").exists():
            gold_arrow = pa.table(DeltaTable(str(gold_dir)).to_pyarrow_dataset().to_table())
            con.register("gold_logs", gold_arrow)

        runs_dir = root / "manifests" / "delta" / "conversion_runs"
        if runs_dir.exists() and (runs_dir / "_delta_log").exists():
            runs_arrow = pa.table(DeltaTable(str(runs_dir)).to_pyarrow_dataset().to_table())
            con.register("conversion_runs", runs_arrow)

        silver_glob = str(root / "silver" / "**" / "*.parquet").replace("\\", "/")
        silver_files = list((root / "silver").rglob("*.parquet")) if (root / "silver").exists() else []
        if silver_files:
            con.execute(
                f"CREATE OR REPLACE VIEW silver_files AS SELECT * FROM read_parquet('{silver_glob}', union_by_name=true)"
            )

        return con.execute(sql).df()
    finally:
        con.close()


def load_gold_dataframe(out_root: Path | str) -> pd.DataFrame:
    """Read Gold Delta Lake table into pandas (or empty DataFrame if absent)."""
    gold_dir = Path(out_root) / "gold" / "delta" / "well_logs_canonical"
    if not (gold_dir / "_delta_log").exists():
        return pd.DataFrame()
    return pa.table(DeltaTable(str(gold_dir)).to_pyarrow_dataset().to_table()).to_pandas()


def load_runs_dataframe(out_root: Path | str) -> pd.DataFrame:
    """Read Delta conversion_runs audit table into pandas (or empty DataFrame)."""
    runs_dir = Path(out_root) / "manifests" / "delta" / "conversion_runs"
    if not (runs_dir / "_delta_log").exists():
        return pd.DataFrame()
    return pa.table(DeltaTable(str(runs_dir)).to_pyarrow_dataset().to_table()).to_pandas()
