"""Round-trip fidelity tests across scalar, 192-FMI, 64-sonic, 32-NMR, and array modes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from dlis_to_parquet import (
    ArrayMode,
    ConversionConfig,
    DLISToParquetConverter,
    IndexDomain,
    build_synthetic_northsea_dlis,
)


def test_synthetic_multiframe_exact_roundtrip_nested(tmp_path: Path) -> None:
    dlis_file = tmp_path / "northsea.dlis"
    _, truth = build_synthetic_northsea_dlis(dlis_file, include_absent_sentinels=False)

    conv = DLISToParquetConverter(
        ConversionConfig(
            array_mode=ArrayMode.NESTED,
            replace_absent_values=False,
            build_gold=False,
            write_delta_manifest=False,
            out_root=tmp_path / "lakehouse",
        )
    )
    report = conv.convert_file(dlis_file, out_root=tmp_path / "lakehouse")

    assert report.ok_count == 4
    assert report.fail_count == 0
    assert len(report.logical_files) == 2

    by_frame = {f.frame_id: f for f in report.frames}
    assert by_frame["MAIN_60B"].index_domain == IndexDomain.DEPTH
    assert by_frame["FMI_IMAGE"].index_domain == IndexDomain.DEPTH
    assert by_frame["SONIC_WF"].index_domain == IndexDomain.DEPTH
    assert by_frame["LWD_TIME"].index_domain == IndexDomain.TIME

    for lf_key, frames in truth.items():
        for frame_name, chans in frames.items():
            fr = by_frame[frame_name]
            assert fr.lf_id == lf_key
            tbl = pq.read_table(fr.silver_path)
            for ch_name, expected in chans.items():
                col = tbl[ch_name]
                got = np.array(col.to_pylist()) if expected.ndim > 1 else col.to_numpy()
                assert got.shape == expected.shape
                assert np.allclose(got, expected, atol=1e-4)


def test_hybrid_array_explode_and_binary_fallback(tmp_path: Path) -> None:
    """Channels <= 64 explode to columns; 192-button FMI falls back to binary blob."""
    dlis_file = tmp_path / "northsea_hybrid.dlis"
    _, truth = build_synthetic_northsea_dlis(dlis_file, include_absent_sentinels=False)

    conv = DLISToParquetConverter(
        ConversionConfig(
            array_mode=ArrayMode.EXPLODE,
            array_explode_max=64,
            build_gold=False,
            write_delta_manifest=False,
            out_root=tmp_path / "lh",
        )
    )
    rep = conv.convert_file(dlis_file, out_root=tmp_path / "lh")
    by_frame = {f.frame_id: f for f in rep.frames}

    # 64-sample sonic explodes to FRAMENO + DEPT_WF + SONIC_WF_000 .. SONIC_WF_063
    sonic_tbl = pq.read_table(by_frame["SONIC_WF"].silver_path)
    assert "FRAMENO" in sonic_tbl.schema.names
    assert "SONIC_WF_000" in sonic_tbl.schema.names
    assert "SONIC_WF_063" in sonic_tbl.schema.names
    assert sonic_tbl.num_columns == 66  # FRAMENO + DEPT_WF + 64 exploded cols

    # 192-button FMI (> 64) falls back to FMI_IMG__BINARY to avoid 400+ column BI explosion
    fmi_tbl = pq.read_table(by_frame["FMI_IMAGE"].silver_path)
    assert "FMI_IMG__BINARY" in fmi_tbl.schema.names
    assert pa.types.is_binary(fmi_tbl["FMI_IMG__BINARY"].type)
    first_row = np.frombuffer(fmi_tbl["FMI_IMG__BINARY"][0].as_py(), dtype=np.float32)
    assert np.allclose(first_row, truth["lf_00"]["FMI_IMAGE"]["FMI_IMG"][0], atol=1e-4)
