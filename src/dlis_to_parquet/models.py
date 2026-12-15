"""Pydantic data contracts for the DLIS-to-Parquet subsurface lakehouse engine."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field


class ArrayMode(StrEnum):
    """How multi-dimensional channels (images, waveforms, NMR T2) are stored in Silver."""

    AUTO = "auto"
    NESTED = "nested"
    EXPLODE = "explode"
    BINARY = "binary"


class IndexDomain(StrEnum):
    """Physical domain of a DLIS frame's primary index channel."""

    DEPTH = "DEPTH"
    TIME = "TIME"
    UNKNOWN = "UNKNOWN"


class QuarantineReason(StrEnum):
    """Structured failure taxonomy for malformed or corrupt DLIS frames/files."""

    LOAD_FAILURE = "LOAD_FAILURE"
    TRUNCATED_FILE = "TRUNCATED_FILE"
    MISSING_CHANNEL_REF = "MISSING_CHANNEL_REF"
    EMPTY_FRAME = "EMPTY_FRAME"
    CORRUPT_CURVE_DATA = "CORRUPT_CURVE_DATA"
    QA_THRESHOLD_BREACH = "QA_THRESHOLD_BREACH"


class ChannelMeta(BaseModel):
    """Schema & Energistics PWLS provenance metadata for a single DLIS channel."""

    name: str
    canonical_name: str
    pwls_class: str = "Unknown"
    units: str = ""
    canonical_unit: str = ""
    long_name: str = ""
    dimension: list[int] = Field(default_factory=list)
    reprc: str = ""
    storage_mode: str = "scalar"
    null_count: int = 0
    null_ratio: float = 0.0


class QACheck(BaseModel):
    """Individual petrophysical or geophysical QA assertion result."""

    name: str
    status: str  # PASS | WARN | FAIL
    detail: str
    metric_value: float | None = None


class QAScorecard(BaseModel):
    """Per-frame petrophysical, borehole, and geophysical QA scorecard."""

    well_id: str
    lf_id: str
    frame_id: str
    index_domain: IndexDomain
    rows: int
    cols: int
    quality_score: float = Field(ge=0.0, le=100.0)
    grade: str  # PASS | WARN | FAIL
    seismic_tie_ready: bool = False
    washout_rows: int = 0
    checks: list[QACheck] = Field(default_factory=list)


class FrameReport(BaseModel):
    """Outcome summary for a single converted (logical file, frame) dataset."""

    well_id: str
    lf_id: str
    frame_id: str
    origin: str = ""
    index_domain: IndexDomain = IndexDomain.UNKNOWN
    index_channel: str = ""
    index_unit: str = ""
    index_min: float | None = None
    index_max: float | None = None
    rows: int = 0
    cols: int = 0
    ok: bool = True
    silver_path: str = ""
    qa_grade: str = "PASS"
    qa_score: float = 100.0
    error: str | None = None
    quarantine_reason: QuarantineReason | None = None


class LogicalFileSummary(BaseModel):
    """Metadata summary for one logical file inside an RP66 physical DLIS file."""

    lf_id: str
    well_id: str
    well_name: str = ""
    field_name: str = ""
    company: str = ""
    frames: list[FrameReport] = Field(default_factory=list)
    eflr_meta_path: str = ""
    osdu_manifest_path: str = ""


class QuarantineRecord(BaseModel):
    """Dead-letter record describing why a frame or file was quarantined."""

    run_id: str
    timestamp_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    source_file: str
    sha256: str
    well_id: str
    lf_id: str = ""
    frame_id: str = ""
    reason: QuarantineReason
    error_detail: str


class RunReport(BaseModel):
    """End-to-end conversion run summary across one or more DLIS files."""

    run_id: str
    timestamp_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    source_file: str
    sha256: str
    source_bytes: int
    well_id: str
    elapsed_seconds: float = 0.0
    logical_files: list[LogicalFileSummary] = Field(default_factory=list)
    frames: list[FrameReport] = Field(default_factory=list)
    quarantined: list[QuarantineRecord] = Field(default_factory=list)
    gold_rows_written: int = 0
    gold_path: str = ""
    delta_manifest_path: str = ""

    @property
    def ok_count(self) -> int:
        return sum(1 for f in self.frames if f.ok)

    @property
    def fail_count(self) -> int:
        return sum(1 for f in self.frames if not f.ok)


class ConversionConfig(BaseModel):
    """Runtime configuration for DLISToParquetConverter."""

    array_mode: ArrayMode = ArrayMode.AUTO
    array_explode_max: int = Field(default=64, ge=1, le=512)
    compression: str = "zstd"
    replace_absent_values: bool = True
    default_absent_values: tuple[float, ...] = (-999.25, -9999.0)
    build_gold: bool = True
    emit_osdu: bool = True
    write_delta_manifest: bool = True
    workers: int = Field(default=4, ge=1, le=32)
    out_root: Path = Path("out")
