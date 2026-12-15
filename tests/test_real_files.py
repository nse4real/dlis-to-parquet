"""Independent reader verification & malformed public DLIS resilience tests."""

from __future__ import annotations

from pathlib import Path

import dlisio
import numpy as np
import pyarrow.parquet as pq
import pytest

from dlis_to_parquet import ConversionConfig, DLISToParquetConverter, QuarantineReason

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "data" / "public"


@pytest.mark.skipif(
    not (PUBLIC_DIR / "206_05a-_3_DWL_DWL_WIRE_258276498.DLIS").exists(),
    reason="Real public UKCS DLIS not present locally",
)
def test_real_ukcs_206_05a_independent_reader_match(tmp_path: Path) -> None:
    """Verify Silver Parquet values match raw dlisio.dlis.load() independently."""
    src = PUBLIC_DIR / "206_05a-_3_DWL_DWL_WIRE_258276498.DLIS"
    conv = DLISToParquetConverter(
        ConversionConfig(
            replace_absent_values=False,
            build_gold=False,
            write_delta_manifest=False,
            out_root=tmp_path,
        )
    )
    rep = conv.convert_file(src, out_root=tmp_path)
    assert rep.ok_count == 2
    assert rep.fail_count == 0

    by_frame = {f.frame_id: f for f in rep.frames}
    with dlisio.dlis.load(str(src)) as (lf, *_):
        for frame in lf.frames:
            fr = by_frame[frame.name]
            tbl = pq.read_table(fr.silver_path)
            raw_curves = frame.curves()
            assert tbl.num_rows == len(raw_curves)
            for col_name in raw_curves.dtype.names:
                expected = raw_curves[col_name]
                if expected.dtype.kind in "SUO":
                    continue
                got = tbl[col_name].to_numpy()
                assert np.allclose(got, expected, rtol=1e-5, atol=1e-5, equal_nan=True)


@pytest.mark.skipif(
    not (PUBLIC_DIR / "encoded-obname.dlis").exists(),
    reason="Equinor encoded-obname.dlis fixture not present",
)
def test_encoded_obname_sanitizes_output_paths(tmp_path: Path) -> None:
    src = PUBLIC_DIR / "encoded-obname.dlis"
    conv = DLISToParquetConverter(ConversionConfig(build_gold=False, write_delta_manifest=False))
    rep = conv.convert_file(src, out_root=tmp_path)
    assert rep.ok_count >= 1
    for fr in rep.frames:
        if fr.ok:
            p = Path(fr.silver_path)
            assert p.exists()
            # Every path component must be clean ASCII
            assert p.name.isascii()
            assert p.parent.name.isascii()


@pytest.mark.skipif(
    not (PUBLIC_DIR / "many-logical-files.dlis").exists(),
    reason="Equinor malformed DLIS fixtures not present",
)
def test_malformed_equinor_files_quarantine_gracefully(tmp_path: Path) -> None:
    conv = DLISToParquetConverter(ConversionConfig(build_gold=False, write_delta_manifest=False))

    # 1. Missing channel reference inside one frame must not abort the other 4 frames
    rep_many = conv.convert_file(PUBLIC_DIR / "many-logical-files.dlis", out_root=tmp_path)
    assert rep_many.ok_count == 4
    assert rep_many.fail_count == 1
    assert len(rep_many.quarantined) == 1
    assert rep_many.quarantined[0].reason == QuarantineReason.MISSING_CHANNEL_REF

    # 2. Truncated tail file must log and preserve valid leading frames without crashing
    rep_trunc = conv.convert_file(
        PUBLIC_DIR / "many-logical-files-error-in-last.dlis", out_root=tmp_path
    )
    assert rep_trunc.ok_count >= 1

    # 3. Invalid date in origin with zero frames finishes cleanly
    rep_date = conv.convert_file(PUBLIC_DIR / "invalid-date-in-origin.dlis", out_root=tmp_path)
    assert len(rep_date.frames) == 0
