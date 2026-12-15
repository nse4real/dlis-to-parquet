"""Secretless Azure ADLS Gen2 & Data Factory sync helpers using DefaultAzureCredential."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient


def get_datalake_client(account_name: str) -> DataLakeServiceClient:
    """Create a secretless ADLS Gen2 client via DefaultAzureCredential (az login / Managed Identity)."""
    account_url = f"https://{account_name}.dfs.core.windows.net"
    credential = DefaultAzureCredential()
    return DataLakeServiceClient(account_url=account_url, credential=credential)


def upload_file_to_adls(
    service_client: DataLakeServiceClient,
    container: str,
    local_path: Path,
    remote_path: str,
) -> int:
    """Upload a local file to an ADLS Gen2 filesystem container."""
    fs = service_client.get_file_system_client(container)
    file_client = fs.get_file_client(remote_path.replace("\\", "/"))
    data = local_path.read_bytes()
    file_client.upload_data(data, overwrite=True)
    return len(data)


def sync_lakehouse_to_adls(
    *,
    account_name: str,
    local_lakehouse_root: Path | str,
    bronze_files: list[Path] | None = None,
) -> dict[str, Any]:
    """Upload Bronze DLIS files and Silver/Gold/Manifests/Quarantine artifacts to ADLS Gen2."""
    root = Path(local_lakehouse_root)
    client = get_datalake_client(account_name)
    stats: dict[str, Any] = {"account": account_name, "containers": {}}

    if bronze_files:
        cnt, total_bytes = 0, 0
        for bf in bronze_files:
            if bf.exists() and bf.is_file():
                total_bytes += upload_file_to_adls(client, "bronze", bf, f"dlis/{bf.name}")
                cnt += 1
        stats["containers"]["bronze"] = {"files": cnt, "bytes": total_bytes}

    for zone in ("silver", "gold", "manifests", "quarantine"):
        zone_dir = root / zone
        if not zone_dir.exists():
            continue
        cnt, total_bytes = 0, 0
        for fp in sorted(zone_dir.rglob("*")):
            if fp.is_file():
                rel = fp.relative_to(zone_dir).as_posix()
                total_bytes += upload_file_to_adls(client, zone, fp, rel)
                cnt += 1
        stats["containers"][zone] = {"files": cnt, "bytes": total_bytes}

    return stats
