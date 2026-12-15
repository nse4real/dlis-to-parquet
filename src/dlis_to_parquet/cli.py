"""Rich + Typer CLI for dlis-to-parquet subsurface lakehouse workflows."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .converter import DLISToParquetConverter, inspect_dlis
from .lakehouse import query_lakehouse
from .models import ArrayMode, ConversionConfig
from .quality import validate_silver_frame
from .synthetic import build_synthetic_northsea_dlis
from .visualize import (
    render_borehole_image_and_waveforms,
    render_real_ukcs_plot,
    render_triple_combo_plot,
)

app = typer.Typer(
    name="dlis2parquet",
    help="Cloud-native RP66 v1 DLIS to Medallion Parquet/Delta Lakehouse & OSDU engine.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def inspect(dlis_path: Path = typer.Argument(..., exists=True, help="Path to .dlis/.DLIS file")) -> None:
    """Inspect RP66 logical files, frames, channels, units & PWLS normalization."""
    info = inspect_dlis(dlis_path)
    console.print(
        Panel.fit(
            f"[bold cyan]{info['file']}[/]  |  Size: [bold]{info['size_bytes']:,} B[/]  |  SHA-256: [dim]{info['sha256'][:16]}...[/]",
            title="RP66 v1 DLIS Inspector",
        )
    )
    for lf in info["logical_files"]:
        org = (lf.get("origins") or [{}])[0]
        console.print(
            f"\n[bold blue]{lf['lf_id']}[/]  Well: [bold]{org.get('well_name') or 'N/A'}[/]  "
            f"Field: {org.get('field_name') or 'N/A'}  Company: {org.get('company') or 'N/A'}"
        )
        tbl = Table(show_header=True, header_style="bold white on #1E6BFF")
        tbl.add_column("Frame")
        tbl.add_column("Index Type")
        tbl.add_column("Channel")
        tbl.add_column("PWLS Canonical")
        tbl.add_column("Unit")
        tbl.add_column("Dim")
        for fr in lf.get("frames", []):
            for ch in fr.get("channels", []):
                tbl.add_row(
                    fr.get("name", ""),
                    str(fr.get("index_type", "")),
                    ch.get("name", ""),
                    ch.get("canonical_name", ""),
                    str(ch.get("units", "")),
                    str(ch.get("dimension", [])),
                )
        console.print(tbl)


@app.command()
def convert(
    input_path: Path = typer.Argument(..., exists=True, help="DLIS file or directory"),
    out_root: Path = typer.Argument(Path("out"), help="Medallion lakehouse output directory"),
    array_mode: ArrayMode = typer.Option(ArrayMode.AUTO, help="Multi-dim strategy: auto|nested|explode|binary"),
    explode_max: int = typer.Option(64, help="Max width before switching exploded arrays to binary"),
    compression: str = typer.Option("zstd", help="Parquet codec (zstd|snappy|gzip)"),
    no_gold: bool = typer.Option(False, help="Skip Gold Delta Lake canonical table build"),
    workers: int = typer.Option(4, help="Parallel worker count for directory batches"),
) -> None:
    """Convert DLIS file(s) into Medallion Silver Parquet, Gold Delta, EFLR & OSDU manifests."""
    cfg = ConversionConfig(
        array_mode=array_mode,
        array_explode_max=explode_max,
        compression=compression,
        build_gold=not no_gold,
        workers=workers,
        out_root=out_root,
    )
    conv = DLISToParquetConverter(cfg)
    reports = conv.convert_batch(input_path, out_root=out_root, workers=workers)

    tbl = Table(title="DLIS-to-Parquet Conversion Summary", header_style="bold white on #1E6BFF")
    tbl.add_column("Source File")
    tbl.add_column("Well ID")
    tbl.add_column("Frame")
    tbl.add_column("Domain")
    tbl.add_column("Rows", justify="right")
    tbl.add_column("Cols", justify="right")
    tbl.add_column("QA Grade")
    tbl.add_column("Status")

    for rep in reports:
        if not rep.frames:
            tbl.add_row(rep.source_file, rep.well_id, "-", "-", "0", "0", "WARN", "NO FRAMES")
        for fr in rep.frames:
            status = "[green]OK[/]" if fr.ok else f"[red]{fr.quarantine_reason}[/]"
            grade_color = "green" if fr.qa_grade == "PASS" else ("yellow" if fr.qa_grade == "WARN" else "red")
            tbl.add_row(
                rep.source_file,
                fr.well_id,
                fr.frame_id,
                fr.index_domain.value,
                f"{fr.rows:,}",
                str(fr.cols),
                f"[{grade_color}]{fr.qa_grade} ({fr.qa_score:.0f})[/]",
                status,
            )
    console.print(tbl)


@app.command()
def validate(silver_root: Path = typer.Argument(..., exists=True, help="Silver output root directory")) -> None:
    """Re-run petrophysical & geophysical QA scorecards on all Silver Parquet frames."""
    files = sorted(silver_root.rglob("*.parquet"))
    tbl = Table(title="Subsurface QA Gate Scorecards", header_style="bold white on #1E6BFF")
    tbl.add_column("Well")
    tbl.add_column("Frame")
    tbl.add_column("Domain")
    tbl.add_column("Rows", justify="right")
    tbl.add_column("Score", justify="right")
    tbl.add_column("Grade")
    tbl.add_column("Seismic Tie")
    tbl.add_column("Washout Rows", justify="right")

    for fp in files:
        sc = validate_silver_frame(fp)
        tbl.add_row(
            sc.well_id,
            sc.frame_id,
            sc.index_domain.value,
            f"{sc.rows:,}",
            f"{sc.quality_score:.1f}",
            sc.grade,
            "READY" if sc.seismic_tie_ready else "-",
            str(sc.washout_rows),
        )
    console.print(tbl)


@app.command()
def query(
    out_root: Path = typer.Argument(..., exists=True, help="Lakehouse root directory"),
    sql: str = typer.Argument(..., help="DuckDB SQL query referencing gold_logs, conversion_runs, or silver_files"),
) -> None:
    """Run an ad-hoc DuckDB analytical SQL query against Gold Delta or Silver Parquet."""
    df = query_lakehouse(out_root, sql)
    console.print(df.to_string(index=False))


@app.command("generate-sample")
def generate_sample(
    out_file: Path = typer.Argument(Path("work/NORTHSEA-EXPL-01.dlis"), help="Target synthetic .dlis path"),
    scale_factor: int = typer.Option(1, help="Row scale multiplier for benchmark datasets"),
) -> None:
    """Generate a realistic multi-LF North Sea synthetic DLIS (triple-combo + 192-FMI + 64-sonic + LWD NMR)."""
    path, _ = build_synthetic_northsea_dlis(out_file, scale_factor=scale_factor)
    console.print(f"[green]Generated synthetic RP66 DLIS:[/] {path} ({path.stat().st_size:,} bytes)")


@app.command()
def demo(
    out_root: Path = typer.Option(Path("work/demo_lakehouse"), help="Demo lakehouse output directory"),
    assets_dir: Path = typer.Option(Path("docs/assets"), help="Directory for rendered PNG plots"),
) -> None:
    """Run an end-to-end local showcase: synthetic + real UKCS DLIS -> Silver/Gold/OSDU -> plots."""
    dlis_path = out_root / "bronze" / "NORTHSEA-EXPL-01.dlis"
    build_synthetic_northsea_dlis(dlis_path)
    conv = DLISToParquetConverter(ConversionConfig(out_root=out_root))
    rep = conv.convert_file(dlis_path, out_root=out_root)
    console.print(f"[bold green]Synthetic run complete:[/] {rep.ok_count} frames OK, Gold rows={rep.gold_rows_written}")

    render_triple_combo_plot(out_root, assets_dir / "triple_combo_well_log.png")
    render_borehole_image_and_waveforms(out_root, assets_dir / "borehole_image_waveform.png")

    real_file = Path("data/public/206_05a-_3_DWL_DWL_WIRE_258276498.DLIS")
    if real_file.exists():
        real_rep = conv.convert_file(real_file, out_root=out_root)
        best_frame = max((f for f in real_rep.frames if f.ok), key=lambda x: x.rows)
        render_real_ukcs_plot(best_frame.silver_path, assets_dir / "real_ukcs_well_log.png")
        console.print(f"[bold green]Real UKCS 206/05a-3 run complete:[/] {real_rep.ok_count} frames OK")


@app.command("azure-sync")
def azure_sync(
    account_name: str = typer.Option(..., "--account", help="ADLS Gen2 storage account name"),
    lakehouse_root: Path = typer.Option(Path("work/demo_lakehouse"), help="Local lakehouse root"),
    bronze_dir: Path | None = typer.Option(None, help="Optional folder of .dlis files to upload to bronze/dlis/"),
) -> None:
    """Sync local Medallion lakehouse (Bronze/Silver/Gold/Manifests/Quarantine) to ADLS Gen2 secretlessly."""
    from .azure_io import sync_lakehouse_to_adls

    bronze_files = sorted({*bronze_dir.glob("*.dlis"), *bronze_dir.glob("*.DLIS")}) if bronze_dir and bronze_dir.exists() else None
    stats = sync_lakehouse_to_adls(
        account_name=account_name,
        local_lakehouse_root=lakehouse_root,
        bronze_files=bronze_files,
    )
    console.print_json(json.dumps(stats, indent=2))


if __name__ == "__main__":
    app()
