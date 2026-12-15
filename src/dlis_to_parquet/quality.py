"""Petrophysical, borehole, and geophysical QA gate for Silver Parquet frames."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from .models import IndexDomain, QACheck, QAScorecard
from .pwls import normalize_mnemonic


def _scalar_float_array(table: Any, col_name: str) -> np.ndarray | None:
    col = table[col_name]
    try:
        arr = col.to_numpy(zero_copy_only=False)
        if arr.dtype.kind in "fiu":
            return arr.astype(np.float64)
    except Exception:
        return None
    return None


def validate_silver_frame(
    parquet_path: Path | str,
    *,
    well_id: str | None = None,
    lf_id: str | None = None,
    frame_id: str | None = None,
    write_sidecar: bool = True,
) -> QAScorecard:
    """Run domain-specific QA checks on a converted Silver Parquet file."""
    path = Path(parquet_path)
    table = pq.read_table(path)
    meta = table.schema.metadata or {}

    resolved_well = well_id or meta.get(b"dlis.well_id", b"UNKNOWN").decode("utf-8", "replace")
    resolved_lf = lf_id or meta.get(b"dlis.logical_file", b"lf_00").decode("utf-8", "replace")
    resolved_frame = frame_id or meta.get(b"dlis.frame", b"FRAME").decode("utf-8", "replace")
    domain_raw = meta.get(b"dlis.index_domain", b"UNKNOWN").decode("utf-8", "replace")
    try:
        index_domain = IndexDomain(domain_raw)
    except ValueError:
        index_domain = IndexDomain.UNKNOWN
    index_col = meta.get(b"dlis.index_channel", b"").decode("utf-8", "replace")
    if not index_col and table.num_columns > 0:
        index_col = table.schema.names[0]

    checks: list[QACheck] = []
    score = 100.0
    washout_rows = 0
    seismic_tie_ready = False

    # 1. Row count & empty frame check
    if table.num_rows == 0:
        checks.append(
            QACheck(name="non_empty_frame", status="WARN", detail="Frame contains 0 sample rows", metric_value=0.0)
        )
        score -= 15.0
    else:
        checks.append(
            QACheck(name="non_empty_frame", status="PASS", detail=f"{table.num_rows} rows present", metric_value=float(table.num_rows))
        )

    # 2. Index integrity & monotonicity
    if index_col and index_col in table.schema.names and table.num_rows > 0:
        idx_arr = _scalar_float_array(table, index_col)
        if idx_arr is not None:
            null_cnt = int(np.isnan(idx_arr).sum())
            if null_cnt > 0:
                checks.append(
                    QACheck(name="index_non_null", status="FAIL", detail=f"Index '{index_col}' has {null_cnt} nulls", metric_value=float(null_cnt))
                )
                score -= 30.0
            else:
                checks.append(
                    QACheck(name="index_non_null", status="PASS", detail=f"Index '{index_col}' has 0 nulls", metric_value=0.0)
                )
            valid_idx = idx_arr[~np.isnan(idx_arr)]
            if len(valid_idx) >= 2:
                diffs = np.diff(valid_idx)
                mono_inc = bool(np.all(diffs > 0))
                mono_dec = bool(np.all(diffs < 0))
                if mono_inc or mono_dec:
                    step = float(np.median(np.abs(diffs)))
                    checks.append(
                        QACheck(name="index_monotonicity", status="PASS", detail=f"Strictly monotonic (median step {step:.4g})", metric_value=step)
                    )
                else:
                    reversals = int(np.sum(diffs == 0) + min(np.sum(diffs > 0), np.sum(diffs < 0)))
                    checks.append(
                        QACheck(name="index_monotonicity", status="WARN", detail=f"{reversals} duplicate/non-monotonic index steps", metric_value=float(reversals))
                    )
                    score -= 10.0

    # 3. Null ratios & PWLS physical range checks across scalar curves
    canonical_arrays: dict[str, np.ndarray] = {}
    high_null_cols: list[str] = []
    range_warnings: list[str] = []

    for name in table.schema.names:
        if name.startswith("_"):
            continue
        arr = _scalar_float_array(table, name)
        if arr is None or len(arr) == 0:
            continue
        pwls = normalize_mnemonic(name)
        canonical_arrays[pwls.canonical_name] = arr
        null_ratio = float(np.isnan(arr).mean())
        if null_ratio > 0.50:
            high_null_cols.append(f"{name} ({null_ratio:.0%})")
        elif null_ratio > 0.05:
            checks.append(
                QACheck(name=f"null_ratio:{name}", status="WARN", detail=f"{null_ratio:.1%} nulls (>5% threshold)", metric_value=null_ratio)
            )
            score -= 2.5

        valid = arr[~np.isnan(arr)]
        if len(valid) > 0 and pwls.min_valid is not None and pwls.max_valid is not None:
            # Skip unit-dependent check if source unit obviously differs from canonical
            out_mask = (valid < pwls.min_valid) | (valid > pwls.max_valid)
            out_pct = float(out_mask.mean())
            if out_pct > 0.15:
                range_warnings.append(f"{name} ({out_pct:.0%} outside [{pwls.min_valid}, {pwls.max_valid}] {pwls.canonical_unit})")

    if high_null_cols:
        checks.append(
            QACheck(name="channel_completeness", status="WARN", detail=f"High-null curves: {', '.join(high_null_cols[:5])}", metric_value=float(len(high_null_cols)))
        )
        score -= min(15.0, 4.0 * len(high_null_cols))
    else:
        checks.append(
            QACheck(name="channel_completeness", status="PASS", detail="All scalar curves within completeness thresholds", metric_value=0.0)
        )

    if range_warnings:
        checks.append(
            QACheck(name="pwls_physical_bounds", status="WARN", detail="; ".join(range_warnings[:4]), metric_value=float(len(range_warnings)))
        )
        score -= min(10.0, 2.5 * len(range_warnings))

    # 4. Borehole washout flag (if CALI & BS present, or CALI > 14 in)
    if "CALI" in canonical_arrays and table.num_rows > 0:
        cali = canonical_arrays["CALI"]
        if "BS" in canonical_arrays:
            bs = canonical_arrays["BS"]
            washout_rows = int(np.nansum((cali - bs) > 2.0))
        else:
            med_cali = float(np.nanmedian(cali)) if not np.all(np.isnan(cali)) else 8.5
            washout_rows = int(np.nansum((cali - med_cali) > 2.0))
        if washout_rows > 0:
            checks.append(
                QACheck(name="borehole_washout", status="WARN", detail=f"Detected {washout_rows} potential washout intervals (caliper breakout)", metric_value=float(washout_rows))
            )

    # 5. Geophysical seismic-tie readiness (Depth domain + DTC + RHOB)
    if index_domain == IndexDomain.DEPTH and "DTC" in canonical_arrays and "RHOB" in canonical_arrays:
        dtc_ok = float(np.mean(~np.isnan(canonical_arrays["DTC"]))) > 0.8
        rhob_ok = float(np.mean(~np.isnan(canonical_arrays["RHOB"]))) > 0.8
        seismic_tie_ready = dtc_ok and rhob_ok
        checks.append(
            QACheck(
                name="seismic_tie_readiness",
                status="PASS" if seismic_tie_ready else "WARN",
                detail="DTC + RHOB acoustic impedance curves available (>80% valid)" if seismic_tie_ready else "DTC/RHOB sparse for synthetic seismogram",
                metric_value=1.0 if seismic_tie_ready else 0.0,
            )
        )

    bounded_score = max(0.0, min(100.0, round(score, 1)))
    has_fail = any(c.status == "FAIL" for c in checks)
    has_warn = any(c.status == "WARN" for c in checks)
    grade = "FAIL" if (has_fail or bounded_score < 60.0) else ("WARN" if (has_warn or bounded_score < 90.0) else "PASS")

    scorecard = QAScorecard(
        well_id=resolved_well,
        lf_id=resolved_lf,
        frame_id=resolved_frame,
        index_domain=index_domain,
        rows=table.num_rows,
        cols=table.num_columns,
        quality_score=bounded_score,
        grade=grade,
        seismic_tie_ready=seismic_tie_ready,
        washout_rows=washout_rows,
        checks=checks,
    )
    if write_sidecar:
        sc_path = path.parent / "qa_scorecard.json"
        sc_path.write_text(scorecard.model_dump_json(indent=2), encoding="utf-8")
    return scorecard
