"""OSDU work-product-component--WellLog:1.2.0 manifest builder.

Generates standards-aligned OSDU metadata sidecars so downstream Wellbore DDMS
and cloud catalog pipelines can register converted DLIS datasets directly.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import LogicalFileSummary


def generate_osdu_manifest(
    *,
    well_id: str,
    lf_summary: LogicalFileSummary,
    eflr_meta: dict[str, Any],
    out_path: Path,
    namespace: str = "osdu",
) -> Path:
    """Write an OSDU WellLog:1.2.0 JSON manifest for one logical file."""
    origins = eflr_meta.get("origins") or [{}]
    origin0 = origins[0] if origins else {}

    depth_frames = [f for f in lf_summary.frames if f.ok and f.index_domain.value == "DEPTH"]
    active_frames = depth_frames or [f for f in lf_summary.frames if f.ok]

    mins = [f.index_min for f in active_frames if f.index_min is not None]
    maxs = [f.index_max for f in active_frames if f.index_max is not None]

    curves: list[dict[str, Any]] = []
    for frame_meta in eflr_meta.get("frames", []):
        for ch in frame_meta.get("channels", []):
            dims = ch.get("dimension") or [1]
            ncols = 1
            for d in dims:
                ncols *= int(d) if isinstance(d, int) and d > 0 else 1
            curves.append(
                {
                    "Mnemonic": ch.get("name", ""),
                    "CanonicalMnemonic": ch.get("canonical_name", ""),
                    "LogCurveTypeID": f"{namespace}:reference-data--LogCurveType:{ch.get('canonical_name', 'Unknown')}:",
                    "CurveUnit": ch.get("units", ""),
                    "CanonicalUnit": ch.get("canonical_unit", ""),
                    "NumberOfColumns": ncols,
                    "FrameName": frame_meta.get("name", ""),
                    "NullValue": -999.25,
                }
            )

    datasets = [
        {
            "FrameID": f.frame_id,
            "IndexDomain": f.index_domain.value,
            "RowCount": f.rows,
            "ColumnCount": f.cols,
            "QAGrade": f.qa_grade,
            "QAScore": f.qa_score,
            "FileFormat": "application/x-parquet",
            "StoragePath": f.silver_path,
        }
        for f in lf_summary.frames
        if f.ok
    ]

    manifest = {
        "id": f"{namespace}:work-product-component--WellLog:{well_id}_{lf_summary.lf_id}",
        "kind": f"{namespace}:wks:work-product-component--WellLog:1.2.0",
        "version": 1,
        "acl": {"owners": ["subsurface-data-owners"], "viewers": ["subsurface-data-consumers"]},
        "legal": {"legaltags": [f"{namespace}-public-data-legal"], "otherRelevantDataCountries": ["GB", "NO"]},
        "createTime": datetime.now(UTC).isoformat(),
        "data": {
            "Name": f"{origin0.get('well_name') or well_id} - {lf_summary.lf_id}",
            "WellboreID": f"{namespace}:master-data--Wellbore:{well_id}:",
            "FieldName": origin0.get("field_name") or "",
            "ServiceCompanyID": origin0.get("company") or origin0.get("producer_name") or "",
            "LogSource": "RP66-v1 DLIS",
            "IndexType": active_frames[0].index_domain.value if active_frames else "UNKNOWN",
            "TopMeasuredDepth": min(mins) if mins else None,
            "BottomMeasuredDepth": max(maxs) if maxs else None,
            "SourceSHA256": eflr_meta.get("sha256", ""),
            "Curves": curves,
            "Datasets": datasets,
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_path
