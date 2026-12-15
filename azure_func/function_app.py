"""Azure Functions v2 serverless ingestion entrypoint for DLIS-to-Parquet."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient

from dlis_to_parquet import ConversionConfig, DLISToParquetConverter
from dlis_to_parquet.azure_io import sync_lakehouse_to_adls

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.route(route="convert_dlis", methods=["POST"])
def convert_dlis_http(req: func.HttpRequest) -> func.HttpResponse:
    """Download a Bronze .dlis from ADLS Gen2, convert to Silver/Gold/OSDU, and sync back."""
    try:
        payload = req.get_json()
        account_name = payload.get("storage_account") or os.environ["ADLS_ACCOUNT_NAME"]
        blob_path = payload["bronze_blob_path"]  # e.g. "dlis/NORTHSEA-EXPL-01.dlis"
    except Exception as exc:
        return func.HttpResponse(
            json.dumps({"error": f"Invalid request payload: {exc}"}),
            status_code=400,
            mimetype="application/json",
        )

    credential = DefaultAzureCredential()
    service = DataLakeServiceClient(
        account_url=f"https://{account_name}.dfs.core.windows.net",
        credential=credential,
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        local_dlis = tmp_dir / Path(blob_path).name
        file_client = service.get_file_system_client("bronze").get_file_client(blob_path)
        local_dlis.write_bytes(file_client.download_file().readall())

        out_root = tmp_dir / "lakehouse"
        conv = DLISToParquetConverter(ConversionConfig(out_root=out_root))
        report = conv.convert_file(local_dlis, out_root=out_root)

        sync_stats = sync_lakehouse_to_adls(
            account_name=account_name,
            local_lakehouse_root=out_root,
        )

    return func.HttpResponse(
        json.dumps(
            {
                "well_id": report.well_id,
                "run_id": report.run_id,
                "ok_frames": report.ok_count,
                "quarantined_frames": report.fail_count,
                "gold_rows": report.gold_rows_written,
                "adls_sync": sync_stats,
            },
            indent=2,
        ),
        status_code=200,
        mimetype="application/json",
    )
