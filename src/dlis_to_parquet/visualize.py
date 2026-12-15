"""Editorial-grade petrophysical, borehole-image, and benchmark visual renderer.

Uses an archival geological-survey plate palette (#F6F4EE ground, #FFFFFF tracks,
#171614 carbon ink, #1B4D89 survey cobalt, #1E6B45 forest, #B93815 terracotta).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .lakehouse import load_gold_dataframe

_GROUND = "#F6F4EE"
_TRACK_BG = "#FFFFFF"
_INK = "#171614"
_MUTED = "#57534E"
_RULE = "#D6D1C7"
_COBALT = "#1B4D89"
_FOREST = "#1E6B45"
_TERRACOTTA = "#B93815"
_OCHRE = "#C57B14"
_PLUM = "#5B3A69"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": _RULE,
        "axes.linewidth": 0.9,
        "figure.facecolor": _GROUND,
        "axes.facecolor": _TRACK_BG,
        "text.color": _INK,
        "xtick.color": _MUTED,
        "ytick.color": _MUTED,
    }
)


def _despine(ax: Any, keep_top: bool = False) -> None:
    ax.spines["right"].set_visible(False)
    if not keep_top:
        ax.spines["top"].set_visible(False)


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
    wdf = df[df["_well_id"] == well_id].sort_values("DEPTH_M").drop_duplicates(subset=["DEPTH_M"])
    if wdf.empty:
        wdf = df.sort_values("DEPTH_M").drop_duplicates(subset=["DEPTH_M"])
        well_id = str(wdf["_well_id"].iloc[0])

    depth = wdf["DEPTH_M"].to_numpy()
    fig, axes = plt.subplots(
        1,
        5,
        figsize=(16, 9.4),
        sharey=True,
        gridspec_kw={"width_ratios": [1.0, 0.9, 1.15, 1.15, 1.15]},
    )
    fig.patch.set_facecolor(_GROUND)
    fig.subplots_adjust(wspace=0.14, top=0.83, bottom=0.07, left=0.06, right=0.98)

    # Track 1: Gamma Ray + Shale baseline
    ax = axes[0]
    _despine(ax)
    gr = wdf["GR_GAPI"].to_numpy()
    ax.plot(gr, depth, color=_FOREST, lw=1.15, label="GR (gAPI)")
    ax.fill_betweenx(depth, 0, gr, where=~np.isnan(gr), color="#DCEBE1", alpha=0.55)
    ax.fill_betweenx(depth, 60, gr, where=(gr > 60), color="#A8A29E", alpha=0.35, label="Shale >60")
    ax.set_xlim(0, 160)
    ax.set_xlabel("GR (gAPI)", fontweight="bold", color=_FOREST)
    ax.set_ylabel("Measured depth (m)", fontweight="bold", fontsize=11, color=_INK)
    ax.set_title("Lithology\nGamma ray & shale", fontsize=10, fontweight="bold", color=_INK, pad=8)
    ax.grid(True, linestyle=":", color=_RULE, alpha=0.85)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True, facecolor=_TRACK_BG, edgecolor=_RULE)

    # Track 2: Caliper + Washout Flag
    ax = axes[1]
    _despine(ax)
    cali = wdf["CALI_IN"].to_numpy()
    ax.plot(cali, depth, color=_INK, lw=1.15, label="Caliper (in)")
    ax.axvline(8.5, color=_TERRACOTTA, ls="--", lw=1.0, label="Bit size 8.5 in")
    wash = wdf["WASHOUT_FLAG"].to_numpy().astype(bool)
    if wash.any():
        ax.fill_betweenx(depth, 8.5, cali, where=wash, color="#E8B4A8", alpha=0.7, label="Washout")
    ax.set_xlim(6, 14)
    ax.set_xlabel("Caliper (in)", fontweight="bold", color=_INK)
    ax.set_title("Borehole quality\nCaliper & washout", fontsize=10, fontweight="bold", color=_INK, pad=8)
    ax.grid(True, linestyle=":", color=_RULE, alpha=0.85)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True, facecolor=_TRACK_BG, edgecolor=_RULE)

    # Track 3: Deep Resistivity (log scale)
    ax = axes[2]
    _despine(ax)
    rt = np.clip(wdf["RT_OHMM"].to_numpy(), 0.2, 1000.0)
    ax.semilogx(rt, depth, color=_TERRACOTTA, lw=1.3, label="RT (ohm.m)")
    ax.fill_betweenx(depth, 10.0, rt, where=(rt > 10.0), color="#F3E3B2", alpha=0.65, label="Pay Rt > 10")
    ax.set_xlim(0.2, 500)
    ax.set_xlabel("RT (ohm.m)", fontweight="bold", color=_TERRACOTTA)
    ax.set_title("Fluid saturation\nDeep resistivity", fontsize=10, fontweight="bold", color=_INK, pad=8)
    ax.grid(True, which="both", linestyle=":", color=_RULE, alpha=0.85)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True, facecolor=_TRACK_BG, edgecolor=_RULE)

    # Track 4: Density (RHOB) + Neutron Porosity (NPHI) Crossover
    ax = axes[3]
    _despine(ax)
    rhob = wdf["RHOB_G_CM3"].to_numpy()
    nphi = wdf["NPHI_V_V"].to_numpy()
    nphi_equiv = 2.70 - (nphi * 1.6667)
    ax.plot(rhob, depth, color=_TERRACOTTA, lw=1.2, label="RHOB (g/cm3)")
    ax.plot(nphi_equiv, depth, color=_COBALT, lw=1.2, ls="--", label="NPHI (v/v)")
    ax.fill_betweenx(
        depth,
        rhob,
        nphi_equiv,
        where=(rhob < nphi_equiv),
        color="#F0CF7B",
        alpha=0.65,
        label="Gas crossover",
    )
    ax.fill_betweenx(
        depth,
        rhob,
        nphi_equiv,
        where=(rhob >= nphi_equiv),
        color="#D6D1C7",
        alpha=0.45,
        label="Shale separation",
    )
    ax.set_xlim(1.90, 2.95)
    ax.set_xlabel("RHOB (1.90-2.95)", fontweight="bold", color=_COBALT)
    ax.set_title("Porosity & gas\nDensity / neutron", fontsize=10, fontweight="bold", color=_INK, pad=8)
    ax.grid(True, linestyle=":", color=_RULE, alpha=0.85)
    ax.legend(loc="lower right", fontsize=7.2, frameon=True, facecolor=_TRACK_BG, edgecolor=_RULE)

    # Track 5: Sonic DTC + Derived Acoustic Impedance
    ax = axes[4]
    ax.spines["right"].set_visible(False)
    dtc = wdf["DTC_US_FT"].to_numpy()
    ai = wdf["ACOUSTIC_IMPEDANCE"].to_numpy() / 1000.0
    ax.plot(dtc, depth, color=_PLUM, lw=1.15, label="DTC (us/ft)")
    ax.set_xlim(130, 40)
    ax.set_xlabel("DTC (us/ft)", fontweight="bold", color=_PLUM)
    ax2 = ax.twiny()
    ax2.spines["right"].set_visible(False)
    ax2.plot(ai, depth, color=_COBALT, lw=1.1, alpha=0.88, label="AI (kRayl)")
    ax2.set_xlim(4.0, 16.0)
    ax2.set_xlabel("Acoustic impedance (kRayl)", fontsize=8.5, color=_COBALT)
    ax.set_title("Seismic tie\nDTC & impedance", fontsize=10, fontweight="bold", color=_INK, pad=8)
    ax.grid(True, linestyle=":", color=_RULE, alpha=0.85)
    ax.legend(loc="lower left", fontsize=7.2, frameon=True, facecolor=_TRACK_BG, edgecolor=_RULE)

    axes[0].invert_yaxis()
    fig.suptitle(
        f"Gold Delta Lakehouse — Petrophysical & seismic-tie composite ({well_id})",
        fontsize=15,
        fontweight="bold",
        fontfamily="Georgia",
        color=_INK,
        y=0.96,
    )
    fig.text(
        0.5,
        0.912,
        "Normalized via Energistics PWLS v3.0 · -999.25 sentinels decoded to Arrow null · Read directly from Gold Delta Lake",
        ha="center",
        fontsize=9.8,
        color=_MUTED,
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor=_GROUND)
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
    fig.patch.set_facecolor(_GROUND)
    fig.subplots_adjust(wspace=0.45, top=0.81, bottom=0.11, left=0.06, right=0.97)

    # Panel 1: 192-Button FMI Image
    ax = axes[0]
    im1 = ax.imshow(
        fmi_img,
        aspect="auto",
        cmap="YlOrBr_r",
        extent=[0, 360, float(fmi_depth[-1]), float(fmi_depth[0])],
    )
    ax.set_title("192-button FMI borehole image\nFixedSizeListArray[float32, 192]", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("Borehole azimuth (deg)")
    ax.set_ylabel("Measured depth (m)")
    fig.colorbar(im1, ax=ax, fraction=0.045, pad=0.03, label="Micro-res (V)")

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
    ax.set_title("64-sample full-waveform sonic\nFixedSizeListArray[float32, 64]", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("Acoustic sample index")
    ax.set_ylabel("Measured depth (m)")
    fig.colorbar(im2, ax=ax, fraction=0.045, pad=0.03, label="Amplitude (V)")

    # Panel 3: 32-Bin NMR T2 Distribution (TIME-indexed LWD frame)
    ax = axes[2]
    im3 = ax.imshow(
        nmr_arr.T,
        aspect="auto",
        cmap="cividis",
        origin="lower",
        extent=[float(nmr_time[0]), float(nmr_time[-1]), 0, 32],
    )
    ax.set_title("32-bin NMR T2 distribution\nTIME-indexed frame isolated", fontweight="bold", fontsize=10.5)
    ax.set_xlabel("LWD elapsed time (s)")
    ax.set_ylabel("NMR T2 relaxation bin")
    fig.colorbar(im3, ax=ax, fraction=0.045, pad=0.03, label="Porosity bin (v/v)")

    fig.suptitle(
        f"Lossless multi-dimensional array channels in Silver Parquet ({well_id})",
        fontsize=14.5,
        fontweight="bold",
        fontfamily="Georgia",
        color=_INK,
        y=0.95,
    )
    fig.text(
        0.5,
        0.888,
        "Zero 400-column BI explosion · Exact NumPy to PyArrow FixedSizeList round-trip fidelity",
        ha="center",
        fontsize=10,
        color=_MUTED,
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor=_GROUND)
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

    palette = [_FOREST, _COBALT, _TERRACOTTA, _PLUM, _OCHRE]
    fig, axes = plt.subplots(1, max(1, len(chosen)), figsize=(14.5, 7.5), sharey=True)
    if len(chosen) == 1:
        axes = [axes]
    fig.patch.set_facecolor(_GROUND)
    fig.subplots_adjust(wspace=0.16, top=0.82, bottom=0.09, left=0.07, right=0.97)

    for i, col in enumerate(chosen):
        ax = axes[i]
        _despine(ax)
        vals = df[col].to_numpy(dtype=np.float64)
        ax.plot(vals, depth, color=palette[i % len(palette)], lw=1.2)
        ax.xaxis.set_major_locator(plt.MaxNLocator(4))
        ax.set_xlabel(col, fontweight="bold", color=palette[i % len(palette)])
        ax.set_title(col, fontsize=10.5, fontweight="bold", color=_INK)
        ax.grid(True, linestyle=":", color=_RULE)
        if i == 0:
            ax.set_ylabel(f"Index ({idx_col})", fontweight="bold", color=_INK)
    axes[0].invert_yaxis()

    fig.suptitle(
        "Real public North Sea UKCS well 206/05a-3 — Silver Parquet verification",
        fontsize=14.5,
        fontweight="bold",
        fontfamily="Georgia",
        color=_INK,
        y=0.95,
    )
    fig.text(
        0.5,
        0.888,
        f"Source: Equinor public archive (206_05a-_3_DWL_DWL_WIRE_258276498.DLIS) · {len(df):,} rows × {len(df.columns)} channels",
        ha="center",
        fontsize=10,
        color=_MUTED,
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor=_GROUND)
    plt.close(fig)
    return out


def render_benchmark_dashboard(
    results_json: Path | str,
    out_path: Path | str,
    *,
    dpi: int = 200,
) -> Path:
    """Render Tufte-style horizontal benchmark comparisons from benchmarks/results.json."""
    data: dict[str, Any] = json.loads(Path(results_json).read_text(encoding="utf-8"))
    storage = data["storage"]
    latency = data["query_latency"]

    fig, axes = plt.subplots(1, 2, figsize=(15.0, 5.4))
    fig.patch.set_facecolor(_GROUND)
    fig.subplots_adjust(wspace=0.40, top=0.77, bottom=0.15, left=0.14, right=0.95)

    # Panel 1: Horizontal storage bars
    ax = axes[0]
    ax.set_facecolor(_GROUND)
    _despine(ax)
    s_labels = ["Gold Delta Lake\n(curated scalar)", "Silver Parquet\n(ZSTD, +192-FMI)", "Raw RP66\n(.dlis binary)", "Silver Parquet\n(Snappy)"]
    s_vals = [
        storage["gold_delta_mb"],
        storage["parquet_zstd_mb"],
        storage["raw_dlis_mb"],
        storage["parquet_snappy_mb"],
    ]
    s_cols = [_COBALT, _FOREST, "#78716C", "#A8A29E"]
    y_pos = np.arange(len(s_labels))
    bars = ax.barh(y_pos, s_vals, color=s_cols, height=0.52)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(s_labels, fontsize=9.5, color=_INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(s_vals) * 1.24)
    ax.set_xlabel("Footprint (MB)", fontweight="bold", color=_INK)
    ax.set_title("Storage footprint (smaller is better)", loc="left", fontweight="bold", fontsize=11.5, color=_INK, pad=10)
    ax.grid(axis="x", linestyle=":", color=_RULE)
    for bar, val in zip(bars, s_vals, strict=True):
        ax.text(val + max(s_vals) * 0.025, bar.get_y() + bar.get_height() / 2, f"{val:.2f} MB", va="center", fontweight="bold", fontsize=9.5, color=_INK)

    # Panel 2: Horizontal query latency bars
    ax = axes[1]
    ax.set_facecolor(_GROUND)
    _despine(ax)
    q_labels = ["DuckDB on\nSilver Parquet", "DuckDB on\nGold Delta Lake", "On-demand\ndlisio parse"]
    q_vals = [
        latency["duckdb_silver_ms"],
        latency["duckdb_gold_ms"],
        latency["dlisio_cold_ms"],
    ]
    q_cols = [_COBALT, _FOREST, _TERRACOTTA]
    qy = np.arange(len(q_labels))
    qbars = ax.barh(qy, q_vals, color=q_cols, height=0.48)
    ax.set_yticks(qy)
    ax.set_yticklabels(q_labels, fontsize=9.5, color=_INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(q_vals) * 1.24)
    ax.set_xlabel("Median query latency (ms)", fontweight="bold", color=_INK)
    ax.set_title("Depth-slice query latency (faster is better)", loc="left", fontweight="bold", fontsize=11.5, color=_INK, pad=10)
    ax.grid(axis="x", linestyle=":", color=_RULE)
    for bar, val in zip(qbars, q_vals, strict=True):
        ax.text(val + max(q_vals) * 0.025, bar.get_y() + bar.get_height() / 2, f"{val:.1f} ms", va="center", fontweight="bold", fontsize=9.5, color=_INK)

    speedup = latency.get("speedup_vs_dlisio", 1.0)
    comp_ratio = storage.get("zstd_compression_ratio", 1.0)
    fig.suptitle(
        "Measured benchmark: RP66 binary DLIS vs. Parquet ZSTD and DuckDB",
        fontsize=14,
        fontweight="bold",
        fontfamily="Georgia",
        color=_INK,
        y=0.95,
    )
    fig.text(
        0.5,
        0.87,
        f"Measured speedup: {speedup:.1f}x faster queries ({latency['duckdb_silver_ms']:.2f} ms vs {latency['dlisio_cold_ms']:.1f} ms) · {comp_ratio:.2f}x ZSTD ratio · {data.get('dataset_label', '')}",
        ha="center",
        fontsize=9.5,
        color=_COBALT,
        fontweight="bold",
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor=_GROUND)
    plt.close(fig)
    return out
