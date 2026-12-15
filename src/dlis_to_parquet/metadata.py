"""Full RP66 v1 EFLR provenance extraction and safe JSON serialization."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .pwls import normalize_mnemonic


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file without loading it all into RAM."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def json_safe(value: Any) -> Any:
    """Recursively coerce dlisio / numpy / datetime objects into JSON-safe primitives."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return None if (np.isnan(value) or np.isinf(value)) else value
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        f = float(value)
        return None if (np.isnan(f) or np.isinf(f)) else f
    if isinstance(value, np.ndarray):
        return [json_safe(v) for v in value.tolist()]
    if isinstance(value, bytes):
        return value.decode("latin1", errors="replace").strip()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    # Fallback for dlisio object references (Channel, Axis, Origin, etc.)
    name = getattr(value, "name", None)
    if name is not None:
        return str(name)
    return str(value)


def _safe_attr(obj: Any, attr: str, default: Any = None) -> Any:
    try:
        return getattr(obj, attr, default)
    except Exception:
        return default


def _extract_origins(lf: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        for origin in lf.origins:
            out.append(
                {
                    "name": json_safe(_safe_attr(origin, "name", "")),
                    "file_id": json_safe(_safe_attr(origin, "file_id", "")),
                    "file_set_name": json_safe(_safe_attr(origin, "file_set_name", "")),
                    "file_set_number": json_safe(_safe_attr(origin, "file_set_number")),
                    "file_number": json_safe(_safe_attr(origin, "file_number")),
                    "well_id": json_safe(_safe_attr(origin, "well_id", "")),
                    "well_name": json_safe(_safe_attr(origin, "well_name", "")),
                    "field_name": json_safe(_safe_attr(origin, "field_name", "")),
                    "company": json_safe(_safe_attr(origin, "company", "")),
                    "producer_name": json_safe(_safe_attr(origin, "producer_name", "")),
                    "product": json_safe(_safe_attr(origin, "product", "")),
                    "version": json_safe(_safe_attr(origin, "version", "")),
                    "run_number": json_safe(_safe_attr(origin, "run_number")),
                    "creation_time": json_safe(_safe_attr(origin, "creation_time")),
                    "absent_value": json_safe(_safe_attr(origin, "absent_value")),
                }
            )
    except Exception:
        pass
    return out


def _extract_named_objects(objs: Any, attrs: tuple[str, ...]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        for obj in objs:
            rec: dict[str, Any] = {"name": json_safe(_safe_attr(obj, "name", ""))}
            for attr in attrs:
                val = json_safe(_safe_attr(obj, attr))
                if val not in (None, "", []):
                    rec[attr] = val
            records.append(rec)
    except Exception:
        pass
    return records


def extract_eflr_sidecar(
    lf: Any,
    *,
    lf_id: str,
    well_id: str,
    source_file: str,
    sha256: str,
) -> dict[str, Any]:
    """Extract full EFLR provenance sidecar dictionary from a dlisio LogicalFile."""
    origins = _extract_origins(lf)
    absent_values: list[float] = []
    for org in origins:
        av = org.get("absent_value")
        if isinstance(av, (int, float)):
            absent_values.append(float(av))

    frames_meta: list[dict[str, Any]] = []
    try:
        for fr in lf.frames:
            ch_list = []
            for ch in getattr(fr, "channels", []) or []:
                if ch is None:
                    continue
                ch_name = str(_safe_attr(ch, "name", ""))
                pwls = normalize_mnemonic(ch_name)
                ch_list.append(
                    {
                        "name": ch_name,
                        "canonical_name": pwls.canonical_name,
                        "pwls_class": pwls.pwls_class,
                        "units": json_safe(_safe_attr(ch, "units", "")),
                        "canonical_unit": pwls.canonical_unit,
                        "long_name": json_safe(_safe_attr(ch, "long_name", "")),
                        "dimension": json_safe(_safe_attr(ch, "dimension", [])),
                        "reprc": json_safe(_safe_attr(ch, "reprc", "")),
                    }
                )
            frames_meta.append(
                {
                    "name": json_safe(_safe_attr(fr, "name", "")),
                    "description": json_safe(_safe_attr(fr, "description", "")),
                    "index_type": json_safe(_safe_attr(fr, "index_type", "")),
                    "index_min": json_safe(_safe_attr(fr, "index_min")),
                    "index_max": json_safe(_safe_attr(fr, "index_max")),
                    "spacing": json_safe(_safe_attr(fr, "spacing")),
                    "direction": json_safe(_safe_attr(fr, "direction", "")),
                    "channels": ch_list,
                }
            )
    except Exception:
        pass

    fileheader = {}
    try:
        fh = lf.fileheader
        if fh is not None:
            fileheader = {
                "id": json_safe(_safe_attr(fh, "id", "")),
                "sequencenr": json_safe(_safe_attr(fh, "sequencenr", "")),
            }
    except Exception:
        pass

    return {
        "schema_version": "1.0.0",
        "well_id": well_id,
        "lf_id": lf_id,
        "source_file": source_file,
        "sha256": sha256,
        "absent_values": sorted(set(absent_values)),
        "fileheader": fileheader,
        "origins": origins,
        "frames": frames_meta,
        "tools": _extract_named_objects(
            getattr(lf, "tools", []), ("description", "trademark_name", "status", "generic_name")
        ),
        "equipments": _extract_named_objects(
            getattr(lf, "equipments", []), ("trademark_name", "status", "type", "serial_number")
        ),
        "parameters": _extract_named_objects(
            getattr(lf, "parameters", []), ("long_name", "dimension", "values", "zones")
        ),
        "calibrations": _extract_named_objects(
            getattr(lf, "calibrations", []), ("method", "calibrated", "uncalibrated", "coefficients")
        ),
        "zones": _extract_named_objects(
            getattr(lf, "zones", []), ("description", "domain", "maximum", "minimum")
        ),
    }
