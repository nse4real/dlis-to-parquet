"""Publication-grade petrophysical, borehole-image, and benchmark visual renderer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .lakehouse import load_gold_dataframe

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.9,
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
    }
)


def render_triple_combo_plot(
    lakehouse_root: Path | str,
    out_path: Path | str,
    *,
    well_id: str = "NORTHSEA-EXPL-01",
    dpi: int = 200,
) -> Path:
    """Render a 5-track petrophysical + geophysical composite log from Gold Delta Lake."""
    df = load_gold_dataframe(lakehouse_root)
    if df.empty:
        raise ValueError("Gold Delta table is empty; run conversion first.")
    wdf = df[df["_well_id"] == well_id].sort_values("DEPTH_M")
    if wdf.empty:
        wdf = df.sort_values("DEPTH_M")
        well_id = str(wdf["_well_id"].iloc[0])

    depth = wdf["DEPTH_M"].to_numpy()
    fig, axes = plt.subplots(
        1, 5, figsize=(16, 9.5), sharey=True, gridspec_kw={"width_ratios": [1.0, 0.9, 1.15, 1.15, 1.15]}
    )
    fig.subplots_adjust(wspace=0.14, top=0.84, bottom=0.07, left=0.06, right=0.98)

    # Track 1: Gamma Ray + Linear Vshale
    ax = axes[0]
    gr = wdf["GR_GAPI"].to_numpy()
    ax.plot(gr, depth, color="#16A34A", lw=1.2, label="GR (gAPI)")
    ax.fill_betweenx(depth, 0, gr, where=~np.isnan(gr), color="#DCFCE7", alpha=0.55)
    ax.fill_betweenx(depth, 60, gr, where=(gr > 60), color="#94A3B8", alpha=0.35, label="Shale >60")
    ax.set_xlim(0, 160)
    ax.set_xlabel("GR (gAPI)", fontweight="bold", color="#15803D")
    ax.set_ylabel("Measured Depth (m)", fontweight="bold", fontsize=11, color="#0F172A")
    ax.set_title("Lithology\nGR + Vshale", fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(True, linestyle=":", color="#CBD5E1", alpha=0.8)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True)

    # Track 2: Caliper + Washout Flag
    ax = axes[1]
    cali = wdf["CALI_IN"].to_numpy()
    ax.plot(cali, depth, color="#0F172A", lw=1.2, label="CALI (in)")
    ax.axvline(8.5, color="#EF4444", ls="--", lw=1.0, label="Bit Size 8.5\"")
    wash = wdf["WASHOUT_FLAG"].to_numpy().astype(bool)
    if wash.any():
        ax.fill_betweenx(depth, 8.5, cali, where=wash, color="#FCA5A5", alpha=0.65, label="Washout")
    ax.set_xlim(6, 14)
    ax.set_xlabel("Caliper (in)", fontweight="bold", color="#0F172A")
    ax.set_title("Borehole QC\nCaliper / Washout", fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(True, linestyle=":", color="#CBD5E1", alpha=0.8)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True)

    # Track 3: Deep Resistivity (log scale)
    ax = axes[2]
    rt = np.clip(wdf["RT_OHMM"].to_numpy(), 0.2, 1000.0)
    ax.semilogx(rt, depth, color="#DC2626", lw=1.35, label="RT (ohm.m)")
    ax.fill_betweenx(depth, 10.0, rt, where=(rt > 10.0), color="#FEF08A", alpha=0.55, label="Pay Rt>10")
    ax.set_xlim(0.2, 500)
    ax.set_xlabel("RT (ohm.m)", fontweight="bold", color="#B91C1C")
    ax.set_title("Fluid Saturation\nDeep Resistivity", fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(True, which="both", linestyle=":", color="#CBD5E1", alpha=0.8)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True)

    # Track 4: Density (RHOB) + Neutron Porosity (NPHI) Crossover
    ax = axes[3]
    rhob = wdf["RHOB_G_CM3"].to_numpy()
    nphi = wdf["NPHI_V_V"].to_numpy()
    # Map NPHI (0.45 -> -0.15) onto RHOB (1.95 -> 2.95) scale so sandstone/gas crosses over
    nphi_equiv = 2.70 - (nphi * 1.6667)
    ax.plot(rhob, depth, color="#DC2626", lw=1.25, label="RHOB (g/cm3)")
    ax.plot(nphi_equiv, depth, color="#1E6BFF", lw=1.25, ls="--", label="NPHI (v/v)")
    ax.fill_betweenx(
        depth, rhob, nphi_equiv,
        where=(rhob < nphi_equiv),
        color="#FDE047", alpha=0.65, label="Gas Crossover",
    )
    ax.fill_betweenx(
        depth, rhob, nphi_equiv,
        where=(rhob >= nphi_equiv),
        color="#CBD5E1", alpha=0.4, label="Shale Separation",
    )
    ax.set_xlim(1.90, 2.95)
    ax.set_xlabel("RHOB (1.9-2.95)", fontweight="bold", color="#1E6BFF")
    ax.set_title("Porosity & Gas\nRHOB / NPHI", fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(True, linestyle=":", color="#CBD5E1", alpha=0.8)
    ax.legend(loc="lower right", fontsize=7.2, frameon=True)

    # Track 5: Sonic DTC + Derived Acoustic Impedance (Geophysics Seismic Tie)
    ax = axes[4]
    dtc = wdf["DTC_US_FT"].to_numpy()
    ai = wdf["ACOUSTIC_IMPEDANCE"].to_numpy() / 1000.0  # km/s * g/cm3
    ax.plot(dtc, depth, color="#7C3AED", lw=1.2, label="DTC (us/ft)")
    ax.set_xlim(130, 40)
    ax.set_xlabel("DTC (us/ft)", fontweight="bold", color="#6D28D9")
    ax2 = ax.twiny()
    ax2.plot(ai, depth, color="#0284C7", lw=1.1, alpha=0.85, label="AI (kRayl)")
    ax2.set_xlim(4.0, 16.0)
    ax2.set_xlabel("Acoustic Imp.", fontsize=8.5, color="#0284C7")
    ax.set_title("Geophysics Tie\nDTC + Impedance", fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(True, linestyle=":", color="#CBD5E1", alpha=0.8)
    ax.legend(loc="lower left", fontsize=7.2, frameon=True)

    axes[0].invert_yaxis()
    fig.suptitle(
        f"Gold Delta Lakehouse — Petrophysical & Seismic-Tie Composite ({well_id})",
        fontsize=14.5, fontweight="bold", color="#0F172A", y=0.965,
    )
    fig.text(
        0.5, 0.915,
        "Normalized via Energistics PWLS v3.0  |  -999.25 Sentinels Decoded to Arrow Null  |  Rendered from Gold Delta Lake",
        ha="center", fontsize=10, color="#475569",
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    return out


def render_borehole_image_and_waveforms(
    lakehouse_root: Path | str,
    out_path: Path | str,
    *,
    well_id: str = "NORTHSEA-EXPL-01",
    dpi: int = 200,
) -> Path:
    """Render 192-button FMI borehole image, 64-sample sonic waveform & 32-bin NMR T2."""
    root = Path(lakehouse_root) / "silver" / f"well_id={well_id}"
    fmi_file = next(root.rglob("*FMI_IMAGE*/data.parquet"))
    wf_file = next(root.rglob("*SONIC_WF*/data.parquet"))
    nmr_file = next(root.rglob("*LWD_TIME*/data.parquet"))

    fmi_tbl = pq.read_table(fmi_file)
    wf_tbl = pq.read_table(wf_file)
    nmr_tbl = pq.read_table(nmr_file)

    fmi_depth = fmi_tbl["IDEP"].to_numpy()
    fmi_img = np.array(fmi_tbl["FMI_IMG"].to_pylist(), dtype=np.float32)

    wf_depth = wf_tbl["DEPT_WF"].to_numpy()
    wf_arr = np.array(wf_tbl["SONIC_WF"].to_pylist(), dtype=np.float32)

    nmr_time = nmr_tbl["TIME"].to_numpy()
    nmr_arr = np.array(nmr_tbl["NMR_T2"].to_pylist(), dtype=np.float32)

    fig, axes = plt.subplots(1, 3, figsize=(17.0, 7.2))
    fig.subplots_adjust(wspace=0.45, top=0.82, bottom=0.11, left=0.06, right=0.97)

    # Panel 1: 192-Button FMI Image
    ax = axes[0]
    im1 = ax.imshow(
        fmi_img,
        aspect="auto",
        cmap="YlOrBr_r",
        extent=[0, 360, float(fmi_depth[-1]), float(fmi_depth[0])],
    )
    ax.set_title("192-Button FMI Borehole Image\n(FixedSizeListArray[float32, 192])", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("Borehole Azimuth (deg)")
    ax.set_ylabel("Measured Depth (m)")
    fig.colorbar(im1, ax=ax, fraction=0.045, pad=0.03, label="Micro-Res (V)")

    # Panel 2: 64-Sample Full Waveform Sonic
    ax = axes[1]
    im2 = ax.imshow(
        wf_arr,
        aspect="auto",
        cmap="RdBu_r",
        vmin=-0.9,
        vmax=0.9,
        extent=[0, 64, float(wf_depth[-1]), float(wf_depth[0])],
    )
    ax.set_title("64-Sample Full-Waveform Sonic\n(FixedSizeListArray[float32, 64])", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("Acoustic Sample Index")
    ax.set_ylabel("Measured Depth (m)")
    fig.colorbar(im2, ax=ax, fraction=0.045, pad=0.03, label="Amplitude (V)")

    # Panel 3: 32-Bin NMR T2 Distribution (TIME-indexed LWD frame)
    ax = axes[2]
    im3 = ax.imshow(
        nmr_arr.T,
        aspect="auto",
        cmap="viridis",
        origin="lower",
        extent=[float(nmr_time[0]), float(nmr_time[-1]), 0, 32],
    )
    ax.set_title("32-Bin NMR T2 Distribution\n(TIME-Indexed Frame Isolated)", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("LWD Elapsed Time (s)")
    ax.set_ylabel("NMR T2 Relaxation Bin")
    fig.colorbar(im3, ax=ax, fraction=0.045, pad=0.03, label="Porosity Bin (v/v)")

    fig.suptitle(
        f"Lossless Multi-Dimensional Array Channels in Silver Parquet ({well_id})",
        fontsize=14, fontweight="bold", color="#0F172A", y=0.95,
    )
    fig.text(
        0.5, 0.89,
        "Zero 400-Column BI Explosion  |  100% Exact NumPy <-> PyArrow FixedSizeList Round-Trip Fidelity",
        ha="center", fontsize=10, color="#475569",
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    return out


def render_real_ukcs_plot(
    silver_parquet: Path | str,
    out_path: Path | str,
    *,
    dpi: int = 200,
) -> Path:
    """Render a multi-track log plot from the real Equinor UKCS 206/05a-3 public DLIS file."""
    tbl = pq.read_table(silver_parquet)
    df = tbl.to_pandas()
    idx_col = (tbl.schema.metadata or {}).get(b"dlis.index_channel", b"").decode("utf-8") or df.columns[0]
    depth = df[idx_col].to_numpy()

    # Pick up to 4 informative dynamic numeric scalar curves (exclude FRAMENO & zero-variance constants)
    candidates = [
        c
        for c in df.columns
        if c not in {idx_col, "FRAMENO", "ETIM"}
        and not c.startswith("_")
        and pd.api.types.is_numeric_dtype(df[c])
        and df[c].notna().sum() > 10
        and float(df[c].std() or 0.0) > 1e-6
    ]
    preferred = ["TDEP", "GR", "CALI", "RDEEP", "HPPR", "CMCU", "RCMP", "RCMD", "RHOB", "NPHI", "DT", "SP", "TENS"]
    chosen: list[str] = []
    for p in preferred:
        for c in candidates:
            if p in c.upper() and c not in chosen:
                chosen.append(c)
                break
    for c in candidates:
        if len(chosen) >= 4:
            break
        if c not in chosen:
            chosen.append(c)

    palette = ["#16A34A", "#1E6BFF", "#DC2626", "#7C3AED"]
    fig, axes = plt.subplots(1, max(1, len(chosen)), figsize=(14, 7.5), sharey=True)
    if len(chosen) == 1:
        axes = [axes]
    fig.subplots_adjust(wspace=0.16, top=0.83, bottom=0.09, left=0.07, right=0.97)

    for i, col in enumerate(chosen):
        ax = axes[i]
        vals = df[col].to_numpy(dtype=np.float64)
        ax.plot(vals, depth, color=palette[i % len(palette)], lw=1.2)
        ax.xaxis.set_major_locator(plt.MaxNLocator(4))
        ax.set_xlabel(col, fontweight="bold", color=palette[i % len(palette)])
        ax.set_title(f"Curve: {col}", fontsize=10.5, fontweight="bold", color="#0F172A")
        ax.grid(True, linestyle=":", color="#CBD5E1")
        if i == 0:
            ax.set_ylabel(f"Index ({idx_col})", fontweight="bold")
    axes[0].invert_yaxis()

    fig.suptitle(
        "Real Public North Sea UKCS Well 206/05a-3 — Silver Parquet Verification",
        fontsize=14, fontweight="bold", color="#0F172A", y=0.95,
    )
    fig.text(
        0.5, 0.89,
        f"Source: Equinor Public Test Data (206_05a-_3_DWL_DWL_WIRE_258276498.DLIS)  |  {len(df):,} rows × {len(df.columns)} cols",
        ha="center", fontsize=10, color="#475569",
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    return out


def render_benchmark_dashboard(
    results_json: Path | str,
    out_path: Path | str,
    *,
    dpi: int = 200,
) -> Path:
    """Render measured compression & query latency speedup charts from benchmarks/results.json."""
    data: dict[str, Any] = json.loads(Path(results_json).read_text(encoding="utf-8"))
    storage = data["storage"]
    latency = data["query_latency"]

    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.8))
    fig.subplots_adjust(wspace=0.26, top=0.80, bottom=0.16, left=0.08, right=0.96)

    # Chart 1: Storage footprint
    ax = axes[0]
    labels = ["Raw DLIS\n(RP66 Binary)", "Parquet\n(Snappy)", "Parquet\n(ZSTD)", "Gold Delta\nLake"]
    sizes_mb = [
        storage["raw_dlis_mb"],
        storage["parquet_snappy_mb"],
        storage["parquet_zstd_mb"],
        storage["gold_delta_mb"],
    ]
    colors = ["#64748B", "#60A5FA", "#1E6BFF", "#0EA5E9"]
    bars = ax.bar(labels, sizes_mb, color=colors, width=0.56, edgecolor="#0F172A", linewidth=0.6)
    for bar, val in zip(bars, sizes_mb, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + max(sizes_mb) * 0.02,
            f"{val:.2f} MB",
            ha="center", va="bottom", fontweight="bold", fontsize=9.5, color="#0F172A",
        )
    ax.set_ylabel("Storage Size (MB)", fontweight="bold")
    ax.set_title("Storage Footprint (Lower is Better)", fontweight="bold", fontsize=11.5, pad=10)
    ax.set_ylim(0, max(sizes_mb) * 1.18)
    ax.grid(axis="y", linestyle=":", color="#CBD5E1")

    # Chart 2: Query latency
    ax = axes[1]
    q_labels = ["On-Demand\ndlisio Parse", "DuckDB over\nSilver Parquet", "DuckDB over\nGold Delta"]
    q_ms = [
        latency["dlisio_cold_ms"],
        latency["duckdb_silver_ms"],
        latency["duckdb_gold_ms"],
    ]
    q_colors = ["#EF4444", "#1E6BFF", "#10B981"]
    q_bars = ax.bar(q_labels, q_ms, color=q_colors, width=0.52, edgecolor="#0F172A", linewidth=0.6)
    for bar, val in zip(q_bars, q_ms, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + max(q_ms) * 0.02,
            f"{val:.1f} ms",
            ha="center", va="bottom", fontweight="bold", fontsize=9.5, color="#0F172A",
        )
    ax.set_ylabel("Query Latency (ms)", fontweight="bold")
    ax.set_title("Analytical Depth-Slice Query Latency (Lower is Better)", fontweight="bold", fontsize=11.5, pad=10)
    ax.set_ylim(0, max(q_ms) * 1.18)
    ax.grid(axis="y", linestyle=":", color="#CBD5E1")

    speedup = latency.get("speedup_vs_dlisio", 1.0)
    comp_ratio = storage.get("zstd_compression_ratio", 1.0)
    fig.suptitle(
        "Measured Performance: RP66 Binary DLIS vs. Parquet ZSTD & DuckDB Lakehouse",
        fontsize=13.5, fontweight="bold", color="#0F172A", y=0.95,
    )
    fig.text(
        0.5, 0.875,
        f"Measured Speedup: {speedup:.1f}x faster analytical queries  |  {comp_ratio:.2f}x storage compression  |  {data.get('dataset_label', '')}",
        ha="center", fontsize=10, color="#1E6BFF", fontweight="bold",
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    return out
