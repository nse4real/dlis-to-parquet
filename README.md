<div align="center">

![dlis-to-parquet Hero Banner](docs/assets/hero_banner.png)

# dlis-to-parquet

**Convert RP66 v1 binary well-log archives into a QA-verified Subsurface Medallion Lakehouse — with lossless 192-button FMI borehole images, Energistics PWLS v3.0 Delta Lake tables, OSDU `WellLog:1.2.0` manifests, and DuckDB SQL.**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%20%7C%203.13-1B4D89?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![RP66 v1](https://img.shields.io/badge/Standard-API%20RP66%20v1%20DLIS-171614?style=flat-square)](docs/DOMAIN_DATA_CONTRACT.md)
[![OSDU WellLog](https://img.shields.io/badge/OSDU-WellLog%3A1.2.0-1E6B45?style=flat-square)](docs/DOMAIN_DATA_CONTRACT.md)
[![Delta Lake + DuckDB](https://img.shields.io/badge/Lakehouse-Delta%20Lake%20%2B%20DuckDB-C57B14?style=flat-square)](docs/ARCHITECTURE.md)
[![Azure Bicep + ADF](https://img.shields.io/badge/Azure-ADLS%20Gen2%20%2B%20ADF-1B4D89?style=flat-square&logo=microsoftazure&logoColor=white)](infra/main.bicep)
[![License: MIT](https://img.shields.io/badge/License-MIT-57534E?style=flat-square)](LICENSE)

[Plain-English Guide](docs/plain-english/README.md) &bull;
[How it works](#how-it-works) &bull;
[Subsurface outputs](#subsurface-outputs) &bull;
[Architecture](#architecture) &bull;
[5 failure modes](#why-naive-dlis-to-parquet-fails) &bull;
[Benchmarks](#measured-benchmarks) &bull;
[Live Azure](#live-azure-cloud-deployment) &bull;
[Docs map](#documentation--technical--plain-english-editions) &bull;
[Quickstart](#3-command-quickstart)

</div>

---

> **Reading: Technical Edition** &nbsp;|&nbsp; **New to oil &amp; gas or prefer plain English?** &rarr; [**Read the Plain-English Guide**](docs/plain-english/README.md) *(same project, zero jargon, 2-minute read)*

---

## How it works

> **In 20 seconds (Plain English):** Underground well sensors save data in a 1991 binary format (`.dlis`) that dashboards, spreadsheets, and AI tools cannot read natively. `dlis-to-parquet` automatically unpacks, cleans, quality-grades, and standardizes those files into fast cloud tables (**119.2x faster** queries) while safely quarantining damaged sections &mdash; [**read the full Plain-English overview &rarr;**](docs/plain-english/README.md)

**The problem:** Decades of oil and gas wireline and LWD well logs sit locked inside **RP66 v1 (`.dlis`)** — a 1991 binary format that Databricks, Microsoft Fabric, DuckDB, and Power BI cannot read natively. Simply "dumping DLIS to Parquet" silently corrupts depths, breaks BI tools on 192-column borehole images, and lets `-999.25` tool dropouts poison reservoir averages.

**The solution:** `dlis-to-parquet` transforms raw `.dlis` archives into a governed **Medallion Lakehouse** in one command:

<table>
  <tr>
    <td width="54%" align="center">
      <img src="docs/assets/scene_dlis_pipeline.gif" alt="How dlis2parquet converts binary DLIS crates into Parquet, Delta, and OSDU while isolating bad frames to DLQ" />
      <br />
      <sub><b>Ingest &amp; Quarantine:</b> RP66 binary in &rarr; Silver Parquet, Gold Delta &amp; OSDU out; corrupt frames routed to DLQ.</sub>
    </td>
    <td width="46%" align="center">
      <img src="docs/assets/scene_duckdb_query.gif" alt="Querying Parquet and Delta Lake via DuckDB in 6.3 ms" />
      <br />
      <sub><b>119.2x faster analytics:</b> Pull depth-slice SQL logs in <b>6.3 ms</b> with DuckDB instead of 746 ms cold binary parses.</sub>
    </td>
  </tr>
</table>

1. **Bronze to Silver:** Hive-partitioned ZSTD Parquet per `(well_id, logical_file, index_domain, frame)` with lossless `FixedSizeListArray` multi-dim arrays and full **EFLR** metadata sidecars.
2. **Governance & QA Gate:** Decodes `-999.25` sentinels to true Apache Arrow `null`s, scores every frame (`0–100`), quarantines corrupt frames without aborting batches, and emits **OSDU `WellLog:1.2.0`** JSON manifests.
3. **Silver to Gold Delta Lake:** Normalizes 80+ vendor mnemonics (`HCGR/SGR -> GR`, `RHOZ/ZDEN -> RHOB`, `AT90/ILD -> RT`) via **Energistics PWLS v3.0**, derives `VSH_LINEAR`, `PHID`, `ACOUSTIC_IMPEDANCE`, and `WASHOUT_FLAG`, and queries **119.2x faster** with DuckDB.

<div align="center">

![CLI Live Demo](docs/assets/cli_demo.gif)

</div>

---

## Subsurface outputs

### 1. Gold Delta Lake: 5-track triple-combo and seismic-tie composite
Rendered directly from `gold/delta/well_logs_canonical/` showing Gamma Ray + Vshale, Caliper washout interval flagging, Log Resistivity pay zone, RHOB/NPHI gas crossover, and Acoustic Impedance (`RHOB x Vp`) for geophysical well-to-seismic ties.

![Triple-Combo Well Log](docs/assets/triple_combo_well_log.png)

### 2. Lossless multi-dimensional arrays (192-button FMI + 64-sample sonic + 32-bin NMR)
Zero 400-column BI explosion — stored losslessly as PyArrow `FixedSizeListArray` in Silver Parquet with `DEPTH` and `TIME` frames strictly isolated.

![192-Button FMI Borehole Image and Waveforms](docs/assets/borehole_image_waveform.png)

### 3. Verified on real North Sea public data (`UKCS 206/05a-3`)
Independently cross-checked row-for-row against raw `dlisio.dlis.load()` across all 44 wireline channels (`206_05a-_3_DWL_DWL_WIRE_258276498.DLIS`, Equinor public test archive).

![Real UKCS 206/05a-3 Well Log](docs/assets/real_ukcs_well_log.png)

### 4. Interactive Well-Log Lakehouse Studio (`app/streamlit_app.py`)
Five interactive tabs: Overview & QA Scorecard, Plotly Triple-Combo, 192-FMI Heatmap & Waveforms, PWLS/OSDU Manifest Inspector, and Quarantine DLQ + Live DuckDB SQL Console.

<div align="center">

![Streamlit Lakehouse Studio Demo](docs/assets/dashboard_demo.gif)

</div>

---

## Architecture

*Deep dive: [Technical Architecture ADRs](docs/ARCHITECTURE.md) &nbsp;|&nbsp; [Plain-English Architecture Guide](docs/plain-english/ARCHITECTURE.md)*

![Subsurface Lakehouse Architecture](docs/assets/architecture.png)

<details>
<summary><b>View Mermaid diagram &amp; partition layout</b></summary>

```mermaid
flowchart LR
    B["Bronze: Raw RP66 .DLIS<br/>(ADLS Gen2 /bronze/)"] -->|"ADF BlobCreated Trigger"| E["Hardened Parser<br/>dlisio + Latin1 + Sanitizer"]
    E -->|"Missing Ref / Corrupt Frame"| Q["Quarantine DLQ<br/>/quarantine/*.json"]
    E -->|"1 Parquet per Frame + EFLR JSON"| S["Silver: Hive ZSTD Parquet<br/>well_id / lf / index_domain / frame"]
    S -->|"Petrophysical & Seismic QA"| QA{"QA Gate<br/>Score 0-100"}
    QA -->|"PASS / WARN (DEPTH)"| G["Gold: PWLS v3.0 Delta Lake<br/>VSH_LINEAR, PHID, AI, WASHOUT"]
    QA -->|"Per-LF Provenance"| O["OSDU WellLog:1.2.0<br/>+ Delta Run Manifest"]
    G --> D["DuckDB SQL / Databricks<br/>Fabric / Streamlit Studio"]
```

```text
lakehouse/
├── bronze/                          # Raw immutable RP66 v1 .dlis files
├── silver/
│   └── well_id=NORTHSEA-EXPL-01/
│       └── lf=lf_00/
│           ├── meta_eflr.json       # Full Origin, Tool, Equipment, Calibration, Zone JSON
│           └── index_domain=DEPTH/
│               ├── frame=MAIN_60B__0/
│               │   ├── data.parquet
│               │   └── qa_scorecard.json
│               └── frame=FMI_IMAGE__0/
│                   ├── data.parquet # FixedSizeListArray[float32, 192]
│                   └── qa_scorecard.json
├── gold/
│   └── delta/well_logs_canonical/   # ACID Delta Lake (PWLS v3.0 + derived curves)
├── manifests/
│   ├── delta/conversion_runs/       # ACID run lineage table (SHA-256, rows, QA grade)
│   └── osdu/                        # osdu:wks:work-product-component--WellLog:1.2.0 JSONs
└── quarantine/                      # Structured dead-letter records for bad frames
```

</details>

---

## Why naive DLIS-to-Parquet fails

*Data rules &amp; QA scorecard: [Technical Domain Data Contract](docs/DOMAIN_DATA_CONTRACT.md) &nbsp;|&nbsp; [Plain-English Data Rules Guide](docs/plain-english/DOMAIN_DATA_CONTRACT.md)*

| Trap in real well logs | What breaks naively | How `dlis-to-parquet` solves it |
|---|---|---|
| **1. Mixed `DEPTH` & `TIME` frames** | Concatenating drilling time frames (`HKLD`, `WOB`) with wireline depth frames injects `NaN` depths and false depth regressions. | Classifies every frame (`DEPTH`, `TIME`, `UNKNOWN`) and isolates them into separate Hive partitions; Gold only ingests `DEPTH`. |
| **2. 192-button borehole images** | Exploding FMI/FMS arrays to 192–360 columns creates 400+ column tables that choke BI tools. | Lossless `FixedSizeListArray` (`auto`), or hybrid `explode` (<= 64 cols) with automatic binary blob fallback (> 64). |
| **3. `-999.25` absent sentinels** | Treating tool-dropout magic numbers (`-999.25`) as floats destroys reservoir `AVG()` and porosity models. | Masks Origin `absent_value` + `-999.25` / `-9999.0` directly into true Apache Arrow validity-bitmap `null`s. |
| **4. Vendor schema drift** | SLB (`HCGR`, `RHOZ`, `AT90`), HAL (`SGR`, `ZDEN`), and BHI (`GR`, `ILD`) use incompatible mnemonics and units (`ft` vs `m`, `%` vs `v/v`). | Normalizes 80+ aliases via **Energistics PWLS v3.0** + **UOM conversions** in Gold while keeping unknown curves as passthrough. |
| **5. Corrupt / non-ASCII archives** | One missing channel link (`CHANN1`) or non-ASCII obname (`encoded-obname.dlis`) crashes the entire job. | Configures log-only `dlisio.ErrorHandler`, sanitizes all IDs to ASCII, and routes bad frames to `quarantine/` without aborting valid frames. |

---

## Built across 8 upstream disciplines

<details>
<summary><b>Data Engineer &amp; Lakehouse Architect</b> — Medallion Bronze to Gold, ACID Delta, DuckDB, Parallel Batch</summary>

- Explicit PyArrow schema generation with embedded file-level (`dlis.well_id`, `dlis.sha256`, `dlis.index_domain`, `dlis.run_id`) and field-level (`dlis.shape`, `dlis.dtype`, `pwls_class`) metadata.
- ZSTD compression, `ThreadPoolExecutor` batch conversion with main-thread Delta Lake commit serialization, and sub-10ms DuckDB SQL queries.

</details>

<details>
<summary><b>Senior Petrophysicist</b> — RP66 Fidelity, PWLS v3.0, Washout QC &amp; Reservoir Porosity</summary>

- Preserves multi-logical-file, multi-frame structure without lossy outer joins.
- Computes `VSH_LINEAR` (P5/P95 normalized Gamma Ray), `PHID` (sandstone matrix density porosity), caliper `WASHOUT_FLAG`, and validates against physical bounds (`GR`, `RHOB`, `NPHI`, `RT`, `DTC`, `CALI`, `PEF`).

</details>

<details>
<summary><b>Geologist &amp; Stratigrapher</b> — Triple-Combo Tracks, Gas Crossover &amp; Borehole Images</summary>

- Produces ready-to-interpret 5-track composite logs highlighting shale baselines, clean reservoir sands, and neutron-density gas crossover alongside unwrapped 192-button FMI borehole images showing dipping beds and fractures.

</details>

<details>
<summary><b>Geophysicist</b> — Acoustic Impedance &amp; Seismic-Tie Readiness</summary>

- Enforces strict depth monotonicity checks, preserves 64-sample full-waveform sonic arrays losslessly, and computes `ACOUSTIC_IMPEDANCE` ($AI = \text{RHOB} \times V_p$) with an explicit `seismic_tie_readiness` flag in every QA scorecard.

</details>

<details>
<summary><b>Drilling / MWD-LWD Engineer</b> — Surface &amp; Time-Series Frame Isolation</summary>

- Separates time-indexed drilling mechanics (`HKLD`, `WOB`, `ROP`, `RPM`, `SPP`, `TEMP`) and 32-bin LWD NMR T2 distributions into `index_domain=TIME` partitions so time-based runs are preserved cleanly without polluting depth logs.

</details>

<details>
<summary><b>Upstream Data Governance &amp; OSDU Specialist</b> — EFLR Sidecars, OSDU WellLog:1.2.0 &amp; DLQ</summary>

- Extracts full RP66 EFLR provenance (Origins, Tools, Equipment, Parameters, Calibrations, Zones) to `meta_eflr.json`.
- Emits standards-aligned `osdu:wks:work-product-component--WellLog:1.2.0` JSON manifests and typed Quarantine Dead-Letter records (`MISSING_CHANNEL_REF`, `TRUNCATED_FILE`, `LOAD_FAILURE`).

</details>

<details>
<summary><b>Cloud Architect &amp; FinOps Engineer</b> — Parameterized Bicep IaC, Secretless RBAC &amp; Spark Notebooks</summary>

- Single-command Bicep deployment for ADLS Gen2 (Hierarchical Namespace), Azure Data Factory v2 (`SystemAssigned` Managed Identity), and Log Analytics.
- Zero storage keys or SAS tokens — uses `DefaultAzureCredential` + `Storage Blob Data Contributor` RBAC, plus ready-to-run Azure Databricks & Microsoft Fabric notebooks.

</details>

<details>
<summary><b>Delivery Lead &amp; Quality Engineer</b> — Independent Reader Verification &amp; Automated CI</summary>

- Every conversion is cross-checked against raw `dlisio` reads, synthetic multi-LF round-trips, and Equinor's real malformed DLIS test suite under automated `ruff` + `pytest` CI.

</details>

---

## Measured benchmarks

Measured locally on `NORTHSEA-BENCH-20X` (**80,000 total samples** across 4 frames: 40k scalar Triple-Combo rows, 20k x 192-button FMI rows, 8k x 64-sample Sonic rows, and 12k x 32-bin NMR rows):

![Benchmark Dashboard](docs/assets/benchmark_dashboard.png)

| Metric | Raw RP66 `.dlis` | Silver Parquet (Snappy) | Silver Parquet (ZSTD) | Gold Delta Lake |
|---|---|---|---|---|
| **Storage Size** | `21.81 MB` | `23.10 MB` | **`20.23 MB`** (lossless 192-FMI) | **`3.66 MB`** (curated scalar) |
| **Full Medallion Ingestion** | — | `2.20 s` (Silver only) | **`2.51 s`** (`8.69 MB/s` full pipeline) | Included in `2.51 s` |
| **Depth-Slice Query Latency** | `746.0 ms` (cold `dlisio` parse) | — | **`6.26 ms`** (DuckDB — **119.2x faster**) | **`25.11 ms`** (DuckDB Delta scan) |

Reproduce yourself anytime: `python benchmarks/run_benchmarks.py`.

---

## Live Azure cloud deployment

Deployed and verified live on Azure (`ukwest`) using parameterized Bicep IaC (`infra/main.bicep`), secretless `DefaultAzureCredential` RBAC, ADLS Gen2 Hierarchical Namespace, and Azure Data Factory (`pl_dlis_medallion_audit` — **Succeeded in 18.9 s**):

![Live Azure Deployment Proof](docs/assets/azure_live_proof.png)

<details>
<summary><b>Deploy to your own Azure subscription in 1 command + Databricks / Fabric integration</b></summary>

```powershell
# 1. Provision ADLS Gen2 (HNS) + ADF + Log Analytics + Secretless RBAC
./infra/deploy.ps1 -ResourceGroup rg-dlis-to-parquet-uk -Location ukwest

# 2. Sync local Medallion Lakehouse (Bronze/Silver/Gold/Manifests/Quarantine)
dlis2parquet azure-sync --account <your_adls_account> --lakehouse-root work/demo_lakehouse --bronze-dir work/azure_bronze
```

- **Azure Function Serverless Trigger:** [`azure_func/function_app.py`](azure_func/function_app.py)
- **Azure Databricks Unity Catalog Notebook:** [`notebooks/databricks_dlis_medallion.py`](notebooks/databricks_dlis_medallion.py)
- **Microsoft Fabric OneLake Direct Lake Notebook:** [`notebooks/fabric_well_log_lakehouse.py`](notebooks/fabric_well_log_lakehouse.py)
- **ADF BlobCreated Event Trigger Template:** [`infra/adf/trigger_blob_created.json`](infra/adf/trigger_blob_created.json)

</details>

---

## 3-command quickstart

Requires **Python 3.12 or 3.13** (`dlisio` does not yet publish wheels for Python 3.15).

```bash
# 1. Create venv & install
py -3.12 -m venv .venv
.venv/Scripts/pip install -e ".[dev,app,azure]"

# 2. Run the end-to-end showcase (synthetic + real UKCS 206/05a-3 -> Silver/Gold/OSDU + plots)
.venv/Scripts/dlis2parquet demo --out-root work/demo_lakehouse --assets-dir docs/assets

# 3. Launch the interactive 5-tab Subsurface Lakehouse Studio
.venv/Scripts/streamlit run app/streamlit_app.py
```

### CLI command reference

| Command | Purpose |
|---|---|
| `dlis2parquet inspect <file.dlis>` | Inspect logical files, frames, units, and PWLS mnemonic mapping |
| `dlis2parquet convert <path> <out_root>` | Convert a file or folder in parallel (`--array-mode auto\|nested\|explode\|binary`) |
| `dlis2parquet validate <silver_root>` | Run petrophysical, washout & seismic-tie QA scorecards |
| `dlis2parquet query <out_root> "<SQL>"` | Run DuckDB SQL against `gold_logs`, `conversion_runs`, or `silver_files` |
| `dlis2parquet generate-sample <out.dlis>` | Generate multi-LF North Sea test DLIS (Triple-Combo + 192-FMI + Sonic + NMR) |
| `dlis2parquet azure-sync --account <sa>` | Sync Bronze/Silver/Gold/OSDU/Quarantine to ADLS Gen2 via `DefaultAzureCredential` |

<details>
<summary><b>Python API &amp; OSDU WellLog:1.2.0 manifest example</b></summary>

```python
from dlis_to_parquet import ConversionConfig, DLISToParquetConverter, query_lakehouse

converter = DLISToParquetConverter(ConversionConfig(compression="zstd", array_explode_max=64))
report = converter.convert_file("path/to/well.dlis", out_root="out/lakehouse")
print(f"OK: {report.ok_count}, Quarantined: {report.fail_count}, Gold rows: {report.gold_rows_written}")

df = query_lakehouse("out/lakehouse", "SELECT _well_id, AVG(PHID) AS avg_phid FROM gold_logs GROUP BY 1")
```

```json
{
  "id": "osdu:work-product-component--WellLog:NORTHSEA-EXPL-01_lf_00",
  "kind": "osdu:wks:work-product-component--WellLog:1.2.0",
  "data": {
    "WellboreID": "osdu:master-data--Wellbore:NORTHSEA-EXPL-01:",
    "IndexType": "DEPTH",
    "TopMeasuredDepth": 2400.0,
    "BottomMeasuredDepth": 2700.0,
    "LogSource": "RP66-v1 DLIS"
  }
}
```

</details>

---

## Documentation — Technical & Plain-English editions

Every markdown document in this repository has a matched **Plain-English Guide** written without jargon for executives, hiring managers, recruiters, founders, and cross-functional teammates:

| Guide | Technical Edition (Engineering &amp; Domain Specs) | Plain-English Edition (Zero Jargon, Analogies) |
|---|---|---|
| **Project Overview** | *You are here* &mdash; [`README.md`](README.md) | [Plain-English Project Guide](docs/plain-english/README.md) |
| **System Architecture** | [Architecture Decision Records (ADRs)](docs/ARCHITECTURE.md) | [Plain-English Architecture Guide](docs/plain-english/ARCHITECTURE.md) |
| **Subsurface Data Rules &amp; QA** | [Subsurface Domain Data Contract](docs/DOMAIN_DATA_CONTRACT.md) | [Plain-English Data Rules &amp; QA Guide](docs/plain-english/DOMAIN_DATA_CONTRACT.md) |

---

## Project structure

```text
dlis-to-parquet/
├── src/dlis_to_parquet/     # Core engine (converter, pwls, metadata, quality, osdu, lakehouse, cli, azure_io)
├── app/streamlit_app.py     # 5-tab interactive Subsurface Lakehouse Studio
├── tests/                   # Unit, round-trip, independent real-UKCS, malformed DLIS & CLI tests
├── benchmarks/              # Reproducible storage & DuckDB query latency harness
├── infra/                   # Parameterized Azure Bicep IaC (ADLS Gen2 + ADF + RBAC) & deploy scripts
├── azure_func/              # Serverless Azure Functions v2 ingestion handler
├── notebooks/               # Azure Databricks Unity Catalog & Microsoft Fabric Lakehouse notebooks
├── docs/                    # Architecture ADRs, Domain Data Contract, plain-english/ guides & PNG/GIF assets
└── .github/workflows/ci.yml # Automated Ruff lint + Pytest + CLI smoke CI
```

---

## License & attribution

- Licensed under the **[MIT License](LICENSE)**.
- Built on Equinor's open-source [`dlisio`](https://github.com/equinor/dlisio) (LGPL-3.0, used dynamically as a library).
- Animated engineering explainers built with [`nilbuild/stick-scene`](https://github.com/nilbuild/stick-scene) (MIT License).

---

<div align="center">

**Built by [Senam Udoh](https://github.com/nse4real)** &mdash; Subsurface Data &amp; AI Engineering  
*Open to subsurface lakehouse architecture, OSDU data quality modernization, and energy AI collaborations.*

</div>
