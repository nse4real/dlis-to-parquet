"""Tests for absent-value sentinel decoding, petrophysical QA gates & OSDU manifests."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq

from dlis_to_parquet import (
    ConversionConfig,
    DLISToParquetConverter,
    build_synthetic_northsea_dlis,
    validate_silver_frame,
)


def test_absent_sentinel_decoding_qa_and_osdu_manifest(tmp_path: Path) -> None:
    dlis_file = tmp_path / "northsea_qa.dlis"
    build_synthetic_northsea_dlis(dlis_file, include_absent_sentinels=True)

    out_root = tmp_path / "lh"
    conv = DLISToParquetConverter(ConversionConfig(out_root=out_root))
    rep = conv.convert_file(dlis_file, out_root=out_root)

    main_fr = next(f for f in rep.frames if f.frame_id == "MAIN_60B")
    tbl = pq.read_table(main_fr.silver_path)

    # -999.25 sentinels injected into RHOZ & TNPH must become Arrow nulls (not -999.25 floats!)
    assert tbl["RHOZ"].null_count == 8
    assert tbl["TNPH"].null_count == 8

    scorecard = validate_silver_frame(main_fr.silver_path, write_sidecar=False)
    assert scorecard.seismic_tie_ready is True
    assert scorecard.washout_rows > 0
    assert scorecard.quality_score >= 80.0

    # Verify OSDU WellLog:1.2.0 manifest
    osdu_files = list((out_root / "manifests" / "osdu").glob("*.json"))
    assert len(osdu_files) == 2
    osdu_doc = json.loads(osdu_files[0].read_text(encoding="utf-8"))
    assert osdu_doc["kind"] == "osdu:wks:work-product-component--WellLog:1.2.0"
    assert len(osdu_doc["data"]["Curves"]) >= 8
    assert len(osdu_doc["data"]["Datasets"]) >= 1
