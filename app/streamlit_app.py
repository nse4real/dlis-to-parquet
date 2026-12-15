"""Interactive Subsurface Well-Log Lakehouse Studio (Streamlit + Plotly + DuckDB)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pyarrow.parquet as pq
import streamlit as st
from plotly.subplots import make_subplots

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from dlis_to_parquet.lakehouse import (  # noqa: E402
    load_gold_dataframe,
    load_runs_dataframe,
    query_lakehouse,
)
from dlis_to_parquet.pwls import get_pwls_catalog  # noqa: E402

st.set_page_config(
    page_title="DLIS-to-Parquet | Subsurface Lakehouse Studio",
    page_icon="🛢️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .stApp { background-color: #F6F4EE; color: #171614; }
      section[data-testid="stSidebar"] { background-color: #ECE8DF; border-right: 1px solid #D6D1C7; }
      h1, h2, h3 { color: #171614; font-family: Georgia, 'Times New Roman', serif; }
      div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #D6D1C7;
        border-radius: 2px;
        padding: 14px 18px;
      }
      .hero-strip {
        background: #FFFFFF;
        border: 1px solid #D6D1C7;
        border-left: 5px solid #1B4D89;
        color: #171614;
        padding: 20px 24px;
        margin-bottom: 18px;
      }
      .hero-strip h1 { color: #171614 !important; margin: 0 0 6px 0; font-size: 1.85rem; }
      .hero-strip p { color: #57534E; margin: 0; font-size: 0.98rem; font-family: 'Segoe UI', system-ui, sans-serif; }
      button[kind="primary"] { background-color: #1B4D89 !important; border-color: #1B4D89 !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("### Lakehouse Workspace")
    lakehouse_str = st.text_input("Lakehouse Root Path", value="work/demo_lakehouse")
    lakehouse_root = Path(lakehouse_str)
    st.markdown("---")
    st.markdown(
        "**Architecture**\n"
        "- **Bronze**: Raw RP66 v1 `.dlis`\n"
        "- **Silver**: Hive-partitioned Parquet ZSTD\n"
        "- **Gold**: PWLS-normalized Delta Lake\n"
        "- **Governance**: OSDU `WellLog:1.2.0` + DLQ"
    )

st.markdown(
    """
    <div class="hero-strip">
      <h1>DLIS-to-Parquet — Subsurface well-log lakehouse studio</h1>
      <p>Binary RP66 v1 archives to petrophysical QA scorecards, Energistics PWLS v3.0 Delta Lake, and OSDU WellLog:1.2.0</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if not lakehouse_root.exists():
    st.error(f"Lakehouse directory `{lakehouse_root}` not found. Run `dlis2parquet demo` first.")
    st.stop()

runs_df = load_runs_dataframe(lakehouse_root)
gold_df = load_gold_dataframe(lakehouse_root)
osdu_files = sorted((lakehouse_root / "manifests" / "osdu").glob("*.json")) if (lakehouse_root / "manifests" / "osdu").exists() else []
quarantine_files = sorted((lakehouse_root / "quarantine").glob("*.json")) if (lakehouse_root / "quarantine").exists() else []

total_frames = int(len(runs_df)) if not runs_df.empty else 0
ok_frames = int((runs_df["status"] == "OK").sum()) if not runs_df.empty else 0
q_frames = int((runs_df["status"] == "QUARANTINED").sum()) if not runs_df.empty else 0
avg_qa = float(runs_df.loc[runs_df["status"] == "OK", "qa_score"].mean()) if ok_frames > 0 else 0.0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Wells Converted", int(runs_df["well_id"].nunique()) if not runs_df.empty else 0)
c2.metric("Frames (OK / Total)", f"{ok_frames} / {total_frames}")
c3.metric("Gold Delta Rows", f"{len(gold_df):,}")
c4.metric("Mean QA Score", f"{avg_qa:.1f} / 100")
c5.metric("Quarantined Frames", q_frames)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "Overview & QA Scorecard",
        "Interactive Triple-Combo Log",
        "192-FMI Image & Waveforms",
        "EFLR, PWLS & OSDU Manifest",
        "Quarantine & DuckDB SQL",
    ]
)

with tab1:
    st.subheader("Delta Lake Conversion Run Manifest (`manifests/delta/conversion_runs`)")
    if not runs_df.empty:
        display_cols = [
            "well_id", "source_file", "lf_id", "frame_id", "index_domain",
            "rows", "cols", "status", "qa_grade", "qa_score",
        ]
        st.dataframe(runs_df[display_cols], use_container_width=True, hide_index=True)

        col_a, col_b = st.columns(2)
        with col_a:
            fig_qa = go.Figure(
                go.Bar(
                    x=runs_df["frame_id"] + " (" + runs_df["well_id"] + ")",
                    y=runs_df["qa_score"],
                    marker_color=["#10B981" if s == "OK" else "#EF4444" for s in runs_df["status"]],
                    text=runs_df["qa_grade"],
                    textposition="auto",
                )
            )
            fig_qa.update_layout(
                title="Per-Frame Petrophysical QA Score",
                yaxis_title="Score (0-100)",
                yaxis_range=[0, 110],
                height=340,
                margin=dict(t=45, b=20, l=20, r=20),
            )
            st.plotly_chart(fig_qa, use_container_width=True)

        with col_b:
            dom_counts = runs_df["index_domain"].value_counts().reset_index()
            dom_counts.columns = ["Index Domain", "Frames"]
            fig_dom = go.Figure(
                go.Pie(
                    labels=dom_counts["Index Domain"],
                    values=dom_counts["Frames"],
                    hole=0.52,
                    marker_colors=["#1E6BFF", "#0EA5E9", "#64748B"],
                )
            )
            fig_dom.update_layout(
                title="Index Domain Isolation (DEPTH vs TIME)",
                height=340,
                margin=dict(t=45, b=20, l=20, r=20),
            )
            st.plotly_chart(fig_dom, use_container_width=True)

with tab2:
    st.subheader("Gold Delta Lake — Interactive 5-Track Triple-Combo & Seismic Tie")
    if gold_df.empty:
        st.info("No Gold depth-indexed records available.")
    else:
        wells = sorted(gold_df["_well_id"].unique().tolist())
        sel_well = st.selectbox("Select Well ID", wells, index=0)
        wdf = gold_df[gold_df["_well_id"] == sel_well].sort_values("DEPTH_M").drop_duplicates(subset=["DEPTH_M"])
        d_min, d_max = float(wdf["DEPTH_M"].min()), float(wdf["DEPTH_M"].max())
        depth_win = st.slider("Measured Depth Window (m)", min_value=d_min, max_value=d_max, value=(d_min, d_max))
        sub = wdf[(wdf["DEPTH_M"] >= depth_win[0]) & (wdf["DEPTH_M"] <= depth_win[1])]

        fig = make_subplots(
            rows=1, cols=5, shared_yaxes=True, horizontal_spacing=0.04,
            subplot_titles=("GR (gAPI)", "Caliper (in)", "Resistivity (ohm.m)", "RHOB / PHID", "DTC & Impedance"),
        )
        fig.add_trace(go.Scatter(x=sub["GR_GAPI"], y=sub["DEPTH_M"], name="GR", line=dict(color="#16A34A", width=1.6)), row=1, col=1)
        fig.add_trace(go.Scatter(x=sub["CALI_IN"], y=sub["DEPTH_M"], name="CALI", line=dict(color="#0F172A", width=1.6)), row=1, col=2)
        fig.add_trace(go.Scatter(x=sub["RT_OHMM"], y=sub["DEPTH_M"], name="RT", line=dict(color="#DC2626", width=1.8)), row=1, col=3)
        fig.update_xaxes(type="log", row=1, col=3)
        fig.add_trace(go.Scatter(x=sub["RHOB_G_CM3"], y=sub["DEPTH_M"], name="RHOB", line=dict(color="#DC2626", width=1.6)), row=1, col=4)
        fig.add_trace(go.Scatter(x=sub["NPHI_V_V"], y=sub["DEPTH_M"], name="NPHI", line=dict(color="#1E6BFF", width=1.6, dash="dot")), row=1, col=4)
        fig.add_trace(go.Scatter(x=sub["DTC_US_FT"], y=sub["DEPTH_M"], name="DTC", line=dict(color="#7C3AED", width=1.6)), row=1, col=5)
        fig.update_yaxes(autorange="reversed", title_text="Measured Depth (m)", row=1, col=1)
        fig.update_layout(height=620, template="plotly_white", margin=dict(t=50, b=20, l=20, r=20))
        st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.subheader("Lossless Multi-Dimensional Arrays (FixedSizeListArray in Silver Parquet)")
    fmi_files = sorted((lakehouse_root / "silver").rglob("*FMI_IMAGE*/data.parquet"))
    wf_files = sorted((lakehouse_root / "silver").rglob("*SONIC_WF*/data.parquet"))
    nmr_files = sorted((lakehouse_root / "silver").rglob("*LWD_TIME*/data.parquet"))

    col_left, col_right = st.columns(2)
    if fmi_files:
        fmi_tbl = pq.read_table(fmi_files[0])
        fmi_d = fmi_tbl["IDEP"].to_numpy()
        fmi_arr = np.array(fmi_tbl["FMI_IMG"].to_pylist(), dtype=np.float32)
        fig_fmi = go.Figure(
            go.Heatmap(z=fmi_arr[::2], y=fmi_d[::2], colorscale="YlOrBr", reversescale=True)
        )
        fig_fmi.update_layout(
            title="192-Button FMI Borehole Image (Dipping Beds & Fracture)",
            xaxis_title="Button Index (0-191)", yaxis_title="Depth (m)",
            yaxis_autorange="reversed", height=460,
        )
        col_left.plotly_chart(fig_fmi, use_container_width=True)

    if wf_files:
        wf_tbl = pq.read_table(wf_files[0])
        wf_d = wf_tbl["DEPT_WF"].to_numpy()
        wf_arr = np.array(wf_tbl["SONIC_WF"].to_pylist(), dtype=np.float32)
        fig_wf = go.Figure(go.Heatmap(z=wf_arr, y=wf_d, colorscale="RdBu", zmid=0.0))
        fig_wf.update_layout(
            title="64-Sample Full-Waveform Sonic Array",
            xaxis_title="Waveform Sample (0-63)", yaxis_title="Depth (m)",
            yaxis_autorange="reversed", height=460,
        )
        col_right.plotly_chart(fig_wf, use_container_width=True)

    if nmr_files:
        nmr_tbl = pq.read_table(nmr_files[0])
        nmr_t = nmr_tbl["TIME"].to_numpy()
        nmr_arr = np.array(nmr_tbl["NMR_T2"].to_pylist(), dtype=np.float32)
        fig_nmr = go.Figure(go.Heatmap(z=nmr_arr.T, x=nmr_t, colorscale="Viridis"))
        fig_nmr.update_layout(
            title="32-Bin NMR T2 Distribution (TIME-Indexed LWD Frame)",
            xaxis_title="Elapsed Time (s)", yaxis_title="T2 Bin (0-31)", height=360,
        )
        st.plotly_chart(fig_nmr, use_container_width=True)

with tab4:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Energistics PWLS v3.0 Canonical Curve Dictionary")
        cat = get_pwls_catalog()
        cat_df = pd.DataFrame(
            [
                {
                    "Canonical": v.canonical_name,
                    "PWLS Class": v.pwls_class,
                    "Unit": v.canonical_unit,
                    "Min": v.min_valid,
                    "Max": v.max_valid,
                }
                for v in cat.values()
            ]
        )
        st.dataframe(cat_df, use_container_width=True, hide_index=True)

    with col2:
        st.subheader("OSDU `work-product-component--WellLog:1.2.0` Manifest")
        if osdu_files:
            sel_osdu = st.selectbox("Select Manifest", osdu_files, format_func=lambda p: p.name)
            manifest_txt = sel_osdu.read_text(encoding="utf-8")
            st.json(json.loads(manifest_txt))
        else:
            st.info("No OSDU manifests generated.")

with tab5:
    st.subheader("Live DuckDB SQL Console (Gold Delta + Silver Parquet + Audit Runs)")
    default_sql = (
        "SELECT _well_id, COUNT(*) AS rows, ROUND(MIN(DEPTH_M), 1) AS top_m, "
        "ROUND(MAX(DEPTH_M), 1) AS base_m, ROUND(AVG(GR_GAPI), 1) AS mean_gr, "
        "ROUND(AVG(PHID), 3) AS mean_phid, SUM(CASE WHEN WASHOUT_FLAG THEN 1 ELSE 0 END) AS washout_pts "
        "FROM gold_logs GROUP BY _well_id"
    )
    sql_input = st.text_area("SQL Query", value=default_sql, height=110)
    if st.button("Execute DuckDB Query", type="primary"):
        try:
            res_df = query_lakehouse(lakehouse_root, sql_input)
            st.dataframe(res_df, use_container_width=True, hide_index=True)
        except Exception as exc:
            st.error(f"SQL Error: {exc}")

    st.markdown("---")
    st.subheader("Quarantine Dead-Letter Queue (Malformed / Corrupt DLIS Records)")
    if quarantine_files:
        for qf in quarantine_files:
            with st.expander(f"Quarantine Record: {qf.name}", expanded=True):
                st.json(json.loads(qf.read_text(encoding="utf-8")))
    else:
        st.success("Zero quarantined frames in current lakehouse.")
