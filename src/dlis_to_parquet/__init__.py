"""Cloud-native RP66 v1 DLIS to Medallion Parquet/Delta Lakehouse & OSDU engine."""

from .converter import DLISToParquetConverter, inspect_dlis, sanitize_id
from .lakehouse import (
    append_run_manifest,
    build_gold_canonical_table,
    load_gold_dataframe,
    load_runs_dataframe,
    query_lakehouse,
)
from .models import (
    ArrayMode,
    ConversionConfig,
    FrameReport,
    IndexDomain,
    QAScorecard,
    QuarantineReason,
    QuarantineRecord,
    RunReport,
)
from .osdu import generate_osdu_manifest
from .pwls import convert_unit, normalize_mnemonic
from .quality import validate_silver_frame
from .synthetic import build_synthetic_northsea_dlis

__version__ = "0.2.0"

__all__ = [
    "ArrayMode",
    "ConversionConfig",
    "DLISToParquetConverter",
    "FrameReport",
    "IndexDomain",
    "QAScorecard",
    "QuarantineReason",
    "QuarantineRecord",
    "RunReport",
    "__version__",
    "append_run_manifest",
    "build_gold_canonical_table",
    "build_synthetic_northsea_dlis",
    "convert_unit",
    "generate_osdu_manifest",
    "inspect_dlis",
    "load_gold_dataframe",
    "load_runs_dataframe",
    "normalize_mnemonic",
    "query_lakehouse",
    "sanitize_id",
    "validate_silver_frame",
]
