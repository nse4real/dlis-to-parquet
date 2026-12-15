"""Hardened RP66 v1 DLIS-to-Parquet Bronze->Silver converter.

Handles:
- Multiple logical files & multi-frame schemas (1 Hive-partitioned Parquet per frame)
- Strict DEPTH vs TIME index domain classification & isolation
- ASCII-safe filename/partition sanitization (e.g. encoded-obname.dlis)
- Absent-value sentinel decoding (-999.25 / origin absent_value -> Arrow null)
- Hybrid multi-dimensional channels (nested FixedSizeList, explode <= 64, or binary blob)
- Non-fatal per-frame quarantine logging on corrupt/truncated DLIS records
"""

from __future__ import annotations

import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import dlisio
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .metadata import compute_sha256, extract_eflr_sidecar
from .models import (
    ArrayMode,
    ConversionConfig,
    FrameReport,
    IndexDomain,
    LogicalFileSummary,
    QuarantineReason,
    QuarantineRecord,
    RunReport,
)
from .osdu import generate_osdu_manifest
from .pwls import normalize_mnemonic
from .quality import validate_silver_frame

_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_DEPTH_UNITS = {"m", "ft", "feet", "in", "cm", "mm", "km"}
_TIME_UNITS = {"s", "ms", "min", "h", "hr"}


def sanitize_id(value: Any, fallback: str = "unknown") -> str:
    """Sanitize arbitrary RP66 bytes/obnames into ASCII-safe path & partition IDs."""
    text = str(value or "").strip()
    cleaned = _SAFE_RE.sub("_", text).strip("._-")
    return cleaned[:64] if cleaned else fallback


def classify_index_domain(frame: Any) -> tuple[IndexDomain, str, str]:
    """Infer whether a frame is DEPTH-indexed, TIME-indexed, or UNKNOWN."""
    idx_type = str(getattr(frame, "index_type", "") or "").upper()
    channels = [c for c in (getattr(frame, "channels", []) or []) if c is not None]
    idx_ch_name = str(channels[0].name) if channels else ""
    idx_unit = str(getattr(channels[0], "units", "") or "").strip() if channels else ""
    u_low = idx_unit.lower()
    ch_up = idx_ch_name.upper()

    if "DEPTH" in idx_type or u_low in _DEPTH_UNITS or ch_up in {"DEPT", "DEPTH", "TDEP", "MD", "IDEP"}:
        return IndexDomain.DEPTH, idx_ch_name, idx_unit
    if "TIME" in idx_type or u_low in _TIME_UNITS or ch_up in {"TIME", "ETIM", "ETME"}:
        return IndexDomain.TIME, idx_ch_name, idx_unit
    return IndexDomain.UNKNOWN, idx_ch_name, idx_unit


def _replace_sentinels(values: np.ndarray, sentinels: set[float]) -> np.ndarray:
    """Replace DLIS absent-value sentinels with NaN on floating-point arrays."""
    if values.dtype.kind not in "f" or not sentinels:
        return values
    arr = values.copy()
    mask = np.zeros(arr.shape, dtype=bool)
    for s in sentinels:
        mask |= np.isclose(arr, s, rtol=0.0, atol=1e-5, equal_nan=False)
    if mask.any():
        arr[mask] = np.nan
    return arr


def _arrow_columns_for_channel(
    name: str,
    values: np.ndarray,
    *,
    array_mode: ArrayMode,
    array_explode_max: int,
    sentinels: set[float],
) -> tuple[list[str], list[pa.Array], str]:
    """Convert one numpy channel array (N, *dims) into 1+ Arrow columns."""
    clean = _replace_sentinels(values, sentinels)

    # String / bytes / object arrays
    if clean.dtype.kind in "SUO":
        n = len(clean)
        flat = clean.reshape(n, -1)[:, 0] if n > 0 else clean
        items = [v.decode("latin1", "replace").strip() if isinstance(v, bytes) else str(v) for v in flat]
        return [name], [pa.array(items, type=pa.string())], "scalar_string"

    # Scalar 1D channel
    if clean.ndim == 1:
        if clean.dtype.kind == "f":
            return [name], [pa.array(clean, mask=np.isnan(clean))], "scalar"
        return [name], [pa.array(clean)], "scalar"

    n = clean.shape[0]
    inner_shape = clean.shape[1:]
    flat_width = int(np.prod(inner_shape))

    if flat_width == 1:
        flat1d = clean.reshape(n)
        if flat1d.dtype.kind == "f":
            return [name], [pa.array(flat1d, mask=np.isnan(flat1d))], "scalar"
        return [name], [pa.array(flat1d)], "scalar"

    use_explode = array_mode == ArrayMode.EXPLODE and flat_width <= array_explode_max
    use_binary = array_mode == ArrayMode.BINARY or (
        array_mode == ArrayMode.EXPLODE and flat_width > array_explode_max
    )

    if use_explode:
        reshaped = clean.reshape(n, flat_width)
        col_names = [f"{name}_{i:03d}" for i in range(flat_width)]
        if reshaped.dtype.kind == "f":
            col_arrays = [pa.array(reshaped[:, i], mask=np.isnan(reshaped[:, i])) for i in range(flat_width)]
        else:
            col_arrays = [pa.array(reshaped[:, i]) for i in range(flat_width)]
        return col_names, col_arrays, f"exploded_{flat_width}"

    if use_binary:
        if n == 0:
            return [f"{name}__BINARY"], [pa.array([], type=pa.binary())], "binary_blob"
        blobs = [np.ascontiguousarray(clean[i]).tobytes() for i in range(n)]
        return [f"{name}__BINARY"], [pa.array(blobs, type=pa.binary())], "binary_blob"

    # Default (AUTO / NESTED): lossless PyArrow FixedSizeListArray
    pa_scalar_type = pa.from_numpy_dtype(clean.dtype)
    if n == 0:
        return [name], [pa.array([], type=pa.list_(pa_scalar_type, flat_width))], "fixed_size_list"
    flat_vals = pa.array(np.ascontiguousarray(clean).reshape(-1), type=pa_scalar_type)
    return [name], [pa.FixedSizeListArray.from_arrays(flat_vals, flat_width)], "fixed_size_list"


def _classify_exception(exc: Exception) -> QuarantineReason:
    msg = repr(exc).lower()
    if "not found" in msg or "not present" in msg or "missing" in msg or "keyerror" in msg:
        return QuarantineReason.MISSING_CHANNEL_REF
    if "eof" in msg or "truncat" in msg or "unexpected end" in msg:
        return QuarantineReason.TRUNCATED_FILE
    return QuarantineReason.CORRUPT_CURVE_DATA


def inspect_dlis(dlis_path: Path | str) -> dict[str, Any]:
    """Inspect a DLIS file's logical files, frames, channels, and index domains."""
    path = Path(dlis_path)
    handler = dlisio.common.ErrorHandler(
        critical=dlisio.common.Actions.LOG_ERROR,
        major=dlisio.common.Actions.LOG_ERROR,
        minor=dlisio.common.Actions.LOG_WARNING,
        info=dlisio.common.Actions.LOG_DEBUG,
    )
    dlisio.common.set_encodings(["latin1"])
    info: dict[str, Any] = {
        "file": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": compute_sha256(path),
        "logical_files": [],
    }
    with dlisio.dlis.load(str(path), error_handler=handler) as logical_files:
        for idx, lf in enumerate(logical_files):
            eflr = extract_eflr_sidecar(
                lf,
                lf_id=f"lf_{idx:02d}",
                well_id=sanitize_id(path.stem),
                source_file=path.name,
                sha256=info["sha256"],
            )
            info["logical_files"].append(eflr)
    return info


class DLISToParquetConverter:
    """Production RP66 v1 DLIS to Medallion Silver/Gold Parquet & Delta converter."""

    def __init__(self, config: ConversionConfig | None = None) -> None:
        self.config = config or ConversionConfig()

    def _infer_well_id(self, path: Path, logical_files: list[Any], explicit_well_id: str | None) -> str:
        if explicit_well_id:
            return sanitize_id(explicit_well_id)
        for lf in logical_files:
            try:
                for org in lf.origins:
                    w = getattr(org, "well_name", None) or getattr(org, "well_id", None)
                    if w and str(w).strip():
                        return sanitize_id(w)
            except Exception:
                continue
        return sanitize_id(path.stem)

    def _convert_frame(
        self,
        *,
        frame: Any,
        out_path: Path,
        well_id: str,
        lf_id: str,
        source_file: str,
        sha256: str,
        run_id: str,
        sentinels: set[float],
    ) -> FrameReport:
        frame_id = sanitize_id(getattr(frame, "name", "FRAME"), "FRAME")
        origin_id = sanitize_id(getattr(frame, "origin", "0"), "0")
        index_domain, idx_ch_name, idx_unit = classify_index_domain(frame)

        curves = frame.curves()
        chan_by_name = {
            c.name: c for c in (getattr(frame, "channels", []) or []) if c is not None
        }

        col_names: list[str] = []
        col_arrays: list[pa.Array] = []
        fields: list[pa.Field] = []
        channels_meta: dict[str, Any] = {}

        for name in curves.dtype.names or ():
            raw_vals = curves[name]
            ch = chan_by_name.get(name)
            pwls = normalize_mnemonic(name)
            units = str(getattr(ch, "units", "") or "")
            long_name = str(getattr(ch, "long_name", "") or "")
            dims = [int(d) for d in (getattr(ch, "dimension", None) or [1])]

            out_cols, out_arrs, storage_mode = _arrow_columns_for_channel(
                name,
                raw_vals,
                array_mode=self.config.array_mode,
                array_explode_max=self.config.array_explode_max,
                sentinels=sentinels,
            )
            ch_info = {
                "name": name,
                "canonical_name": pwls.canonical_name,
                "pwls_class": pwls.pwls_class,
                "units": units,
                "canonical_unit": pwls.canonical_unit,
                "long_name": long_name,
                "dimension": dims,
                "shape": list(raw_vals.shape[1:]) if raw_vals.ndim > 1 else [1],
                "dtype": str(raw_vals.dtype),
                "storage_mode": storage_mode,
            }
            channels_meta[name] = ch_info
            encoded_meta = {b"dlis": json.dumps(ch_info).encode("utf-8")}
            for c_name, c_arr in zip(out_cols, out_arrs, strict=True):
                col_names.append(c_name)
                col_arrays.append(c_arr)
                fields.append(pa.field(c_name, c_arr.type, metadata=encoded_meta))

        idx_min: float | None = None
        idx_max: float | None = None
        if idx_ch_name and idx_ch_name in (curves.dtype.names or ()) and len(curves) > 0:
            idx_vals = _replace_sentinels(np.asarray(curves[idx_ch_name]), sentinels)
            if idx_vals.dtype.kind in "fiu":
                valid = idx_vals[~np.isnan(idx_vals.astype(np.float64))]
                if len(valid) > 0:
                    idx_min = float(np.min(valid))
                    idx_max = float(np.max(valid))

        schema = pa.schema(
            fields,
            metadata={
                b"dlis.well_id": well_id.encode("utf-8"),
                b"dlis.source_file": source_file.encode("utf-8"),
                b"dlis.sha256": sha256.encode("utf-8"),
                b"dlis.logical_file": lf_id.encode("utf-8"),
                b"dlis.frame": frame_id.encode("utf-8"),
                b"dlis.origin": origin_id.encode("utf-8"),
                b"dlis.index_domain": index_domain.value.encode("utf-8"),
                b"dlis.index_channel": idx_ch_name.encode("utf-8"),
                b"dlis.index_unit": idx_unit.encode("utf-8"),
                b"dlis.run_id": run_id.encode("utf-8"),
                b"dlis.channels": json.dumps(channels_meta).encode("utf-8"),
            },
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_arrays(col_arrays, schema=schema)
        pq.write_table(table, out_path, compression=self.config.compression)

        scorecard = validate_silver_frame(
            out_path,
            well_id=well_id,
            lf_id=lf_id,
            frame_id=frame_id,
            write_sidecar=True,
        )

        return FrameReport(
            well_id=well_id,
            lf_id=lf_id,
            frame_id=frame_id,
            origin=origin_id,
            index_domain=index_domain,
            index_channel=idx_ch_name,
            index_unit=idx_unit,
            index_min=idx_min,
            index_max=idx_max,
            rows=table.num_rows,
            cols=table.num_columns,
            ok=True,
            silver_path=str(out_path),
            qa_grade=scorecard.grade,
            qa_score=scorecard.quality_score,
        )

    def convert_file(
        self,
        dlis_path: Path | str,
        *,
        out_root: Path | str | None = None,
        well_id: str | None = None,
        run_id: str | None = None,
    ) -> RunReport:
        """Convert one RP66 v1 DLIS file to Silver Parquet, EFLR/OSDU JSONs, Gold Delta & Quarantine."""
        t0 = time.perf_counter()
        path = Path(dlis_path)
        root = Path(out_root) if out_root is not None else self.config.out_root
        resolved_run_id = run_id or uuid.uuid4().hex[:12]
        sha = compute_sha256(path)
        source_bytes = path.stat().st_size
        fallback_well = sanitize_id(well_id or path.stem)

        handler = dlisio.common.ErrorHandler(
            critical=dlisio.common.Actions.LOG_ERROR,
            major=dlisio.common.Actions.LOG_ERROR,
            minor=dlisio.common.Actions.LOG_WARNING,
            info=dlisio.common.Actions.LOG_DEBUG,
        )
        dlisio.common.set_encodings(["latin1"])

        report = RunReport(
            run_id=resolved_run_id,
            source_file=path.name,
            sha256=sha,
            source_bytes=source_bytes,
            well_id=fallback_well,
        )

        try:
            loaded = dlisio.dlis.load(str(path), error_handler=handler)
        except Exception as exc:
            q = QuarantineRecord(
                run_id=resolved_run_id,
                source_file=path.name,
                sha256=sha,
                well_id=fallback_well,
                reason=QuarantineReason.LOAD_FAILURE,
                error_detail=repr(exc),
            )
            report.quarantined.append(q)
            self._write_quarantine(root, path.stem, report.quarantined)
            report.elapsed_seconds = round(time.perf_counter() - t0, 4)
            return report

        with loaded as logical_files:
            lf_list = list(logical_files)
            resolved_well = self._infer_well_id(path, lf_list, well_id)
            report.well_id = resolved_well

            for idx, lf in enumerate(lf_list):
                lf_id = f"lf_{idx:02d}"
                eflr_meta = extract_eflr_sidecar(
                    lf,
                    lf_id=lf_id,
                    well_id=resolved_well,
                    source_file=path.name,
                    sha256=sha,
                )
                lf_dir = root / "silver" / f"well_id={resolved_well}" / f"lf={lf_id}"
                lf_dir.mkdir(parents=True, exist_ok=True)
                eflr_path = lf_dir / "meta_eflr.json"
                eflr_path.write_text(json.dumps(eflr_meta, indent=2), encoding="utf-8")

                sentinels: set[float] = set()
                if self.config.replace_absent_values:
                    sentinels.update(self.config.default_absent_values)
                    sentinels.update(eflr_meta.get("absent_values", []))

                lf_summary = LogicalFileSummary(
                    lf_id=lf_id,
                    well_id=resolved_well,
                    well_name=str((eflr_meta.get("origins") or [{}])[0].get("well_name", "")),
                    field_name=str((eflr_meta.get("origins") or [{}])[0].get("field_name", "")),
                    company=str((eflr_meta.get("origins") or [{}])[0].get("company", "")),
                    eflr_meta_path=str(eflr_path),
                )

                for frame in getattr(lf, "frames", []) or []:
                    frame_id = sanitize_id(getattr(frame, "name", "FRAME"), "FRAME")
                    origin_id = sanitize_id(getattr(frame, "origin", "0"), "0")
                    domain, _, _ = classify_index_domain(frame)
                    out_parquet = (
                        lf_dir
                        / f"index_domain={domain.value}"
                        / f"frame={frame_id}__{origin_id}"
                        / "data.parquet"
                    )
                    try:
                        fr = self._convert_frame(
                            frame=frame,
                            out_path=out_parquet,
                            well_id=resolved_well,
                            lf_id=lf_id,
                            source_file=path.name,
                            sha256=sha,
                            run_id=resolved_run_id,
                            sentinels=sentinels,
                        )
                        lf_summary.frames.append(fr)
                        report.frames.append(fr)
                    except Exception as exc:
                        reason = _classify_exception(exc)
                        fr_fail = FrameReport(
                            well_id=resolved_well,
                            lf_id=lf_id,
                            frame_id=frame_id,
                            origin=origin_id,
                            index_domain=domain,
                            ok=False,
                            qa_grade="FAIL",
                            qa_score=0.0,
                            error=repr(exc),
                            quarantine_reason=reason,
                        )
                        lf_summary.frames.append(fr_fail)
                        report.frames.append(fr_fail)
                        report.quarantined.append(
                            QuarantineRecord(
                                run_id=resolved_run_id,
                                source_file=path.name,
                                sha256=sha,
                                well_id=resolved_well,
                                lf_id=lf_id,
                                frame_id=frame_id,
                                reason=reason,
                                error_detail=repr(exc),
                            )
                        )

                if self.config.emit_osdu:
                    osdu_path = (
                        root / "manifests" / "osdu" / f"{resolved_well}__{lf_id}__osdu_welllog.json"
                    )
                    generate_osdu_manifest(
                        well_id=resolved_well,
                        lf_summary=lf_summary,
                        eflr_meta=eflr_meta,
                        out_path=osdu_path,
                    )
                    lf_summary.osdu_manifest_path = str(osdu_path)

                report.logical_files.append(lf_summary)

        if report.quarantined:
            self._write_quarantine(root, path.stem, report.quarantined)

        if self.config.build_gold or self.config.write_delta_manifest:
            from .lakehouse import append_run_manifest, build_gold_canonical_table

            if self.config.write_delta_manifest:
                report.delta_manifest_path = str(append_run_manifest(root, report))
            if self.config.build_gold:
                gold_path, gold_rows = build_gold_canonical_table(root, report)
                report.gold_path = str(gold_path) if gold_path else ""
                report.gold_rows_written = gold_rows

        run_json_path = root / "manifests" / "runs" / f"{report.well_id}__{resolved_run_id}.json"
        run_json_path.parent.mkdir(parents=True, exist_ok=True)
        report.elapsed_seconds = round(time.perf_counter() - t0, 4)
        run_json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return report

    def convert_batch(
        self,
        input_path: Path | str,
        *,
        out_root: Path | str | None = None,
        workers: int | None = None,
    ) -> list[RunReport]:
        """Convert a single DLIS file or all .dlis/.DLIS files in a directory."""
        src = Path(input_path)
        root = Path(out_root) if out_root is not None else self.config.out_root
        if src.is_file():
            return [self.convert_file(src, out_root=root)]

        files = sorted({*src.rglob("*.dlis"), *src.rglob("*.DLIS")})
        if not files:
            return []

        max_workers = workers or self.config.workers
        if max_workers <= 1 or len(files) == 1:
            return [self.convert_file(f, out_root=root) for f in files]

        # Write Silver/OSDU in parallel, while Delta manifest appends happen sequentially via convert_file
        # To prevent concurrent Delta commit conflicts on local disk, disable shared Delta writes in workers
        # and flush manifests sequentially on the main thread.
        worker_cfg = self.config.model_copy(
            update={"write_delta_manifest": False, "build_gold": False}
        )
        worker_conv = DLISToParquetConverter(worker_cfg)
        reports: list[RunReport] = []
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(worker_conv.convert_file, f, out_root=root): f for f in files}
            for fut in as_completed(futs):
                reports.append(fut.result())

        if self.config.write_delta_manifest or self.config.build_gold:
            from .lakehouse import append_run_manifest, build_gold_canonical_table

            for rep in reports:
                if self.config.write_delta_manifest:
                    rep.delta_manifest_path = str(append_run_manifest(root, rep))
                if self.config.build_gold:
                    gp, gr = build_gold_canonical_table(root, rep)
                    rep.gold_path = str(gp) if gp else ""
                    rep.gold_rows_written = gr
        return reports

    @staticmethod
    def _write_quarantine(root: Path, stem: str, records: list[QuarantineRecord]) -> Path:
        q_path = root / "quarantine" / f"{sanitize_id(stem)}__quarantine.json"
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(
            json.dumps([r.model_dump() for r in records], indent=2), encoding="utf-8"
        )
        return q_path
