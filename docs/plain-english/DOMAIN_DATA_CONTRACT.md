# Data Dictionary & Quality Rules in Plain English

> **Reading: Plain-English Guide** ([Plain-English Home](README.md)) &nbsp;|&nbsp; **Want the full technical schema & formulas?** &rarr; [**Switch to Technical Data Contract**](../DOMAIN_DATA_CONTRACT.md)

Whenever data moves between companies or into AI tools, everyone needs to agree on **what columns mean**, **what units they use**, and **what counts as trustworthy data**. This guide explains our data contract without specialized jargon.

---

## 1. One Universal Dictionary (Translating 80+ Contractor Nicknames)

Different oilfield contractors (Schlumberger, Halliburton, Baker Hughes, Weatherford) label the exact same rock sensor with completely different abbreviations — and one contractor records depth in **feet** while another uses **meters**.

`dlis-to-parquet` automatically maps **80+ vendor nicknames** into one standard international dictionary (**Energistics PWLS v3.0**) while still keeping any rare custom sensors alongside them:

| Standard Name | What it actually measures (Plain English) | Standard Unit | Contractor Nicknames We Translate | Normal Physical Range |
|---|---|---|---|---|
| `DEPTH` | How deep down the hole the sensor is | `m` (meters) | `DEPT`, `TDEP`, `MD`, `IDEP` | `0 – 15,000 m` |
| `TIME` | Elapsed stopwatch seconds while drilling | `s` (seconds) | `TIME`, `ETIM`, `ETME` | `>= 0 s` |
| `GR` | Natural rock radiation (distinguishes tight shale clay from clean porous sandstone) | `gAPI` | `SGR`, `CGR`, `HCGR`, `ECGR`, `GR_EDTC` | `0 – 400 gAPI` |
| `RHOB` | How heavy and dense the rock is | `g/cm3` | `RHOZ`, `ZDEN`, `RHO8`, `HRHO`, `DEN` | `1.0 – 3.5 g/cm3` |
| `NPHI` | Hydrogen pockets in the rock (a clue for fluid/pore space) | `v/v` (fraction) | `TNPH`, `CNPOR`, `NPOR`, `HNPO`, `CNCF` | `-0.15 – 0.75 v/v` |
| `RT` | Electrical resistance (water conducts electricity; oil & gas resist it) | `ohm.m` | `ILD`, `AT90`, `AHT90`, `LLD`, `M2RX`, `RLA5` | `0.05 – 100,000 ohm.m` |
| `DTC` | How slowly sound waves travel through the rock | `us/ft` | `DT`, `DTCO`, `AC`, `DT4P`, `DT24` | `35 – 220 us/ft` |
| `CALI` | Mechanical "arms" measuring the real width of the drilled hole | `in` (inches) | `CALX`, `HCAL`, `LCAL`, `C1`, `C2` | `3 – 36 in` |
| `PEF` | Light-absorption fingerprint that identifies mineral type (sandstone vs limestone) | `b/e` | `PEFZ`, `PE`, `PEF8`, `HPEF` | `0.5 – 15 b/e` |
| `FMI_IMG` | High-resolution 192-button 360-degree wall camera | Array | `IMG`, `IMAG`, `FMI`, `PAD1` | Multi-button strip |
| `SONIC_WF` | Full 64-part recorded sound echo waveform | Array | `WAVE`, `WF`, `SWF` | Full sound wave |
| `NMR_T2` | Magnetic pore-size scan showing how freely fluids can move | `v/v` | `T2DIST`, `T2_DIST`, `CMR_T2` | `0 – 1 v/v` |

---

## 2. Four Ready-Made Insights Computed Automatically

Inside the final **Gold** analytics table (`gold/delta/well_logs_canonical`), the engine calculates four everyday helper columns so analysts and dashboards do not have to rebuild formulas by hand:

| Helper Column | Plain-English Meaning | How it helps decisions |
|---|---|---|
| **`VSH_LINEAR`** *(Shale Meter, 0 to 1)* | Scales Gamma Ray between clean rock (`0`) and pure clay/shale (`1`). | Quickly separates tight barrier rock from potential reservoir rock. |
| **`PHID`** *(Rock Sponge Score)* | Estimates open pore space from rock density (`2.65` sandstone baseline). | Estimates how much open space exists inside the rock to hold fluid or stored CO2. |
| **`ACOUSTIC_IMPEDANCE`** *(Underground Echo Signature)* | Multiplies rock density by sound speed (`RHOB * Vp`). | Lets geophysicists line up narrow well-hole measurements with regional 3D seismic sound maps. |
| **`WASHOUT_FLAG`** *(Caved-In Hole Warning)* | Flags `True` wherever the hole widened more than `2 inches` past bit size. | Prevents teams from trusting readings taken over a collapsed, mud-filled section of wall. |

Every single row also carries digital "receipt stamps" (`_well_id`, `_lf_id`, `_frame_id`, `_run_id`, `_qa_grade`) so any chart can be traced all the way back to the original 1991 file.

---

## 3. The 0–100 Health Inspection Scorecard (`qa_scorecard.json`)

Just like a city restaurant health inspection, every unpacked section gets an automatic **0–100 score** across 6 checks:

1. **No Missing Depth/Time Labels (`index_non_null`):** If the depth or time ruler itself has blanks, the frame immediately fails (`-30` points) — because measurements without a location are unusable.
2. **Smooth One-Way Order (`index_monotonicity`):** Checks that depth or time steps smoothly forward without bizarre jumps backward (`-10` points warning if tangled).
3. **Missing Sensor Blanks (`channel_completeness`):** Reports how many blanks appeared after turning fake `-999.25` error codes into real nulls (flags `>5%` or `>50%`).
4. **Sanity Physics Check (`pwls_physical_bounds`):** Flags impossible values (such as negative radiation or densities heavier than lead) if over `15%` of rows violate normal limits.
5. **Wall Collapse Check (`borehole_washout`):** Counts how many feet/meters of hole wall caved in wider than `+2.0 inches`.
6. **Seismic-Map Match Readiness (`seismic_tie_readiness`):** Confirms smooth depths plus `>80%` valid density and sound speed so geophysicists know immediately if the well is ready for seismic matching.

**Traffic-Light Grades:**
- **`PASS` (90–100, zero warnings):** Ready for modeling, AI training, and executive dashboards.
- **`WARN` (60–89, or minor advisories):** Safe to load, with clear notes for reviewers to double-check.
- **`FAIL` (< 60, or broken depth ruler):** Held out of the clean Gold master table for engineer review.

---

## 4. Universal Shipping Labels & Quarantine Tags

### Universal Digital Shipping Label (`OSDU WellLog:1.2.0`)
The global energy industry uses **OSDU** (Open Subsurface Data Universe) as a shared shipping standard so software from different vendors can talk to each other. For every healthy file, `dlis-to-parquet` creates a ready-to-upload OSDU digital label containing the wellbore ID, shallowest & deepest depths, unique file fingerprint (`SHA-256`), sensor list, and file paths.

### Quarantine Reason Tags (When an Old File Has Damage)
Instead of vague "Error 500" crashes, damaged sections get sorted into `quarantine/` with one of six plain labels:
- **`LOAD_FAILURE`:** The outer file could not be opened as valid RP66 binary data.
- **`TRUNCATED_FILE`:** The file was cut off mid-save decades ago (missing its ending bytes).
- **`MISSING_CHANNEL_REF`:** The file's table of contents points to a sensor column that does not exist inside the file.
- **`EMPTY_FRAME`:** A section header exists, but zero rows of data were recorded inside it.
- **`CORRUPT_CURVE_DATA`:** The numbers inside a specific curve are scrambled beyond repair.
- **`QA_THRESHOLD_BREACH`:** Data unpacked cleanly, but failed critical quality thresholds.

---

**Continue exploring:**
[Plain-English Home](README.md) &bull;
[Plain-English Architecture](ARCHITECTURE.md) &bull;
[Technical Data Contract](../DOMAIN_DATA_CONTRACT.md)
