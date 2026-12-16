<div align="center">

![dlis-to-parquet Hero Banner](../assets/hero_banner.png)

# dlis-to-parquet (Plain-English Guide)

**Unlocking decades of locked oil & gas underground sensor data so spreadsheets, dashboards, cloud warehouses, and AI can read it in milliseconds — without technical headaches.**

[The 20-second version](#the-20-second-version) &bull;
[See it work](#see-it-work) &bull;
[Why it matters](#why-energy-teams-founders-and-hiring-managers-care) &bull;
[Real outputs explained](#what-the-real-outputs-look-like-no-phd-required) &bull;
[5 sneaky traps solved](#5-sneaky-problems-this-solves-automatically) &bull;
[More plain-English guides](#explore-every-guide-in-plain-english-or-technical-detail)

</div>

---

> **Reading: Plain-English Guide** *(non-technical, zero jargon)* &nbsp;|&nbsp; **Want the deep engineering & subsurface specs?** &rarr; [**Switch to the Technical README**](../../README.md)

---

## The 20-second version

**What is a well log?**
When an energy company drills miles underground, engineers lower high-tech sensors down the hole to scan the rock layers — like an **MRI scan of the Earth**.

**Why is that data stuck?**
For over 30 years, those scans have been saved in a rigid 1991 binary file format called **`.dlis`**. Modern cloud databases, Excel-style spreadsheets, Power BI dashboards, and AI models cannot open `.dlis` files directly.

**What does `dlis-to-parquet` do?**
Think of it like turning boxes of locked 1991 cassette tapes into a clean, searchable Spotify library:
- **Unpacks & organizes** every sensor reading automatically without dropping rare 360-degree wall scans.
- **Checks quality & spots bad data** on a simple `0–100` grade so damaged sections go into a safe Quarantine inbox instead of crashing the job.
- **Speaks one universal language** across competing oilfield service companies so teams can query underground rock data **119.2x faster** (`6.3 ms` instead of `746.0 ms`).

---

## See it work

<table>
  <tr>
    <td width="54%" align="center">
      <img src="../assets/scene_dlis_pipeline.gif" alt="Plain-English animation showing locked binary crates unpacked, sorted into clean files, and damaged frames sent to quarantine" />
      <br />
      <sub><b>Sort &amp; protect:</b> Locked 1991 binary crates go in; clean analytics tables come out. Any damaged chunk is flagged and set aside instead of crashing the batch.</sub>
    </td>
    <td width="46%" align="center">
      <img src="../assets/scene_duckdb_query.gif" alt="Plain-English animation showing instant 6.3 ms lookup compared to slow 746 ms manual binary reading" />
      <br />
      <sub><b>119.2x faster lookup:</b> Pulling an underground depth slice takes <b>6.3 milliseconds</b> instead of waiting 746 milliseconds to crack open the old binary file.</sub>
    </td>
  </tr>
</table>

---

## Why energy teams, founders, and hiring managers care

- **Instant speed (`119.2x faster`):** Analysts stop waiting on slow legacy file parsers and query clean data in `6.3 ms` — shrinking an `21.81 MB` raw archive down to `3.66 MB` for everyday scalar analytics (or `20.23 MB` when keeping 100% of heavy 192-sensor borehole photos lossless).
- **Built-in trust (`0–100` Quality Scorecard):** Every section is graded automatically. Broken files go to a labeled **Quarantine inbox** instead of silently poisoning reservoir models or halting overnight cloud pipelines.
- **Universal translation:** Different oilfield contractors call the exact same rock measurement by 80+ different nicknames and mix feet with meters. This engine standardizes all of them automatically and attaches an industry-standard **OSDU** digital shipping label.
- **Proven in the live cloud (not just slides):** Deployed on Microsoft Azure with enterprise security (zero hardcoded passwords or storage keys), where a full cloud pipeline run completed cleanly in **18.9 seconds**.

---

## What the real outputs look like (no PhD required)

### 1. The 5-column underground rock scorecard
After cleaning the raw file, analysts get a clean side-by-side rock profile:
- **Column 1 (Shale Meter):** Spots clay-rich seal rock vs. clean porous sand where oil, gas, water, or stored CO2 can sit.
- **Column 2 (Hole Width Check):** Red alerts highlight spots where the drilled wall caved in slightly — warning teams not to trust shallow-surface readings there.
- **Columns 3–5 (Pay Zone & Echo Match):** Combines electrical resistance, density vs. neutron crossover (a classic gas indicator), and acoustic rock stiffness so geologists and geophysicists agree on the same numbers.

![Five-track underground rock composite chart](../assets/triple_combo_well_log.png)

### 2. Unwrapping 360-degree underground wall photos
Imagine rolling a paper straw down a drilled hole, pressing it against the rock wall, and slicing it flat into a strip. Those 192 tiny button sensors capture cracks and tilted rock beds — preserved losslessly alongside 64-part sound echoes and fluid-pore scans without freezing normal spreadsheets.

![Unwrapped 192-button borehole wall scan and sound waveforms](../assets/borehole_image_waveform.png)

### 3. Point-and-click web dashboard for non-coders
Teams do not need to write Python just to check a file. The included 5-tab **Subsurface Lakehouse Studio** lets anyone inspect `0–100` quality grades, zoom into rock charts, check universal data labels, inspect quarantined errors, and run fast queries interactively.

<div align="center">

![Interactive 5-tab Subsurface Lakehouse Studio demo](../assets/dashboard_demo.gif)

</div>

### 4. Real speed & live Microsoft Azure cloud proof
Verified end-to-end on synthetic test archives (`80,000` total sample rows across 4 frames), on **real public North Sea data** from Equinor (`UKCS 206/05a-3`), and live on Microsoft Azure (`ukwest`):

| What we measured | Old raw `.dlis` file | Clean Lakehouse (`dlis-to-parquet`) | Plain-English takeaway |
|---|---|---|---|
| **Storage size** | `21.81 MB` | **`3.66 MB`** (curated summary) / **`20.23 MB`** (full lossless) | Smaller footprint even while keeping giant wall images intact |
| **Full processing time** | — | **`2.51 s`** (`8.69 MB/s`) | Unpacks, cleans, grades, and builds cloud tables in under 3 seconds |
| **Query lookup speed** | `746.0 ms` | **`6.26 ms`** (**`119.2x faster`**) | Dashboards feel instant instead of sluggish |
| **Live Azure cloud run** | Manual batch scripts | **`18.9 s`** (`pl_dlis_medallion_audit`) | Runs automatically on Microsoft Azure without human babysitting |

![Measured storage and query speed benchmarks](../assets/benchmark_dashboard.png)

![Live Microsoft Azure deployment and pipeline success proof](../assets/azure_live_proof.png)

---

## 5 sneaky problems this solves automatically

| Real-world headache | What usually goes wrong | How `dlis-to-parquet` handles it |
|---|---|---|
| **1. Mixing distance & clock time** | Mixing "meters underground" with "seconds on the rig clock" scrambles charts and creates impossible jumps. | Separates **Depth** and **Time** records into separate clean folders automatically. |
| **2. Giant 192-sensor wall photos** | Turning 192 wall sensors into 192 separate columns makes dashboards freeze and choke. | Packs all 192 buttons neatly inside **one tidy container cell** (or splits smaller arrays only when safe). |
| **3. Fake `-999.25` error numbers** | When a sensor blinks out, old files write `-999.25` instead of blank — dragging averages and AI predictions off a cliff. | Replaces `-999.25` and `-9999.0` with **true blank nulls** so averages stay honest. |
| **4. 80+ contractor nicknames** | Contractor A names a sensor `HCGR`, Contractor B calls it `SGR`, and one uses feet while another uses meters. | Translates 80+ nicknames into **one shared dictionary** and standardizes units automatically. |
| **5. One broken piece crashes everything** | A single corrupted line or odd symbol in a 1990s archive crashes the whole pipeline. | Sends the damaged frame to a **Quarantine inbox** with a plain reason label while saving everything healthy. |

---

## Explore every guide in plain English or technical detail

Every document in this repository has two matched versions — click whichever fits your perspective:

| Topic | Plain-English Guide (Simple, Visual) | Technical Edition (Engineering & Specs) |
|---|---|---|
| **Project Overview** | *You are here* &mdash; [Plain-English README](README.md) | [Technical README](../../README.md) |
| **System Architecture** | [Why We Built It This Way](ARCHITECTURE.md) | [Architecture Decision Records (ADRs)](../ARCHITECTURE.md) |
| **Data Dictionary & Quality Rules** | [Universal Names, Grades & Labels](DOMAIN_DATA_CONTRACT.md) | [Subsurface Domain Data Contract](../DOMAIN_DATA_CONTRACT.md) |

---

<div align="center">

**Built by [Senam Udoh](https://github.com/nse4real)** &mdash; Subsurface Data &amp; AI Engineering  
*Open to subsurface lakehouse architecture, OSDU data quality modernization, and energy AI collaborations.*

</div>
