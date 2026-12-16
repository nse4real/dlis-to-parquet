# Subsurface Domain Data Contract

> **Reading: Technical Edition** ([Technical Home](../README.md)) &nbsp;|&nbsp; **Prefer simple explanations without subsurface jargon?** &rarr; [**Switch to Plain-English Data Rules Guide**](plain-english/DOMAIN_DATA_CONTRACT.md)

## 1. Energistics PWLS v3.0 Mnemonic Normalization

The engine maps 80+ service-company mnemonics (Schlumberger, Halliburton, Baker Hughes, Weatherford) to canonical PWLS classes while preserving unmapped vendor curves as passthrough columns:

| Canonical Curve | PWLS Class | Canonical Unit | Common Vendor Aliases | Valid Range |
|---|---|---|---|---|
| `DEPTH` | Measured Depth | `m` | `DEPT`, `TDEP`, `MD`, `IDEP` | `0 - 15000 m` |
| `TIME` | Elapsed Time | `s` | `TIME`, `ETIM`, `ETME` | `>= 0 s` |
| `GR` | Gamma Ray | `gAPI` | `SGR`, `CGR`, `HCGR`, `ECGR`, `GR_EDTC` | `0 - 400 gAPI` |
| `RHOB` | Bulk Density | `g/cm3` | `RHOZ`, `ZDEN`, `RHO8`, `HRHO`, `DEN` | `1.0 - 3.5 g/cm3` |
| `NPHI` | Neutron Porosity | `v/v` | `TNPH`, `CNPOR`, `NPOR`, `HNPO`, `CNCF` | `-0.15 - 0.75 v/v` |
| `RT` | Deep Resistivity | `ohm.m` | `ILD`, `AT90`, `AHT90`, `LLD`, `M2RX`, `RLA5` | `0.05 - 100000 ohm.m` |
| `DTC` | Compressional Slowness | `us/ft` | `DT`, `DTCO`, `AC`, `DT4P`, `DT24` | `35 - 220 us/ft` |
| `CALI` | Borehole Caliper | `in` | `CALX`, `HCAL`, `LCAL`, `C1`, `C2` | `3 - 36 in` |
| `PEF` | Photoelectric Factor | `b/e` | `PEFZ`, `PE`, `PEF8`, `HPEF` | `0.5 - 15 b/e` |
| `FMI_IMG` | Borehole Image Array | `V` | `IMG`, `IMAG`, `FMI`, `PAD1` | Array |
| `SONIC_WF` | Full-Waveform Sonic | `V` | `WAVE`, `WF`, `SWF` | Array |
| `NMR_T2` | NMR T2 Distribution | `v/v` | `T2DIST`, `T2_DIST`, `CMR_T2` | `0 - 1 v/v` |

---

## 2. Gold Delta Lake Canonical Schema (`gold/delta/well_logs_canonical`)

| Column | Type | Derivation / Governance Rule |
|---|---|---|
| `DEPTH_M` | `float64` | Converted from `ft`/`in`/`m` to canonical meters |
| `GR_GAPI`, `RHOB_G_CM3`, `NPHI_V_V`, `RT_OHMM`, `DTC_US_FT`, `CALI_IN`, `PEF_B_E`, `SP_MV` | `float64` | PWLS normalized + Energistics UOM converted |
| `VSH_LINEAR` | `float64` | `clip((GR - GR_p05) / (GR_p95 - GR_p05), 0, 1)` |
| `PHID` | `float64` | `(2.65 - RHOB) / (2.65 - 1.0)` (sandstone matrix density porosity) |
| `ACOUSTIC_IMPEDANCE` | `float64` | `RHOB * (304800.0 / DTC)` (g/cm3 * m/s for seismic-tie workflows) |
| `WASHOUT_FLAG` | `bool` | `CALI > BitSize + 2.0 in` (or median caliper + 2.0 in) |
| `_well_id`, `_lf_id`, `_frame_id`, `_run_id`, `_qa_grade` | `string` | Full end-to-end lineage keys |

---

## 3. Petrophysical & Geophysical QA Gate (`qa_scorecard.json`)

1. **Index Completeness (`index_non_null`)**: Index column must have `0` nulls (`FAIL`, -30 pts if violated).
2. **Index Monotonicity (`index_monotonicity`)**: Strictly increasing or decreasing depth/time (`WARN`, -10 pts on reversals/duplicates).
3. **Channel Completeness (`channel_completeness`)**: Flags curves with `>5%` or `>50%` nulls after `-999.25` decoding.
4. **PWLS Physical Bounds (`pwls_physical_bounds`)**: Flags >15% out-of-range samples against Energistics limits.
5. **Borehole Washout (`borehole_washout`)**: Counts intervals with caliper enlargement `> 2.0 in`.
6. **Seismic-Tie Readiness (`seismic_tie_readiness`)**: Verifies monotonic depth + >80% valid `DTC` & `RHOB`.

Grades: `PASS` (score >= 90, no warnings), `WARN` (60-89 or advisory warnings), `FAIL` (< 60 or index failure).

---

## 4. OSDU `WellLog:1.2.0` & Quarantine Taxonomy

Every converted logical file emits `osdu:wks:work-product-component--WellLog:1.2.0` JSON with `WellboreID`, `TopMeasuredDepth`, `BottomMeasuredDepth`, `SourceSHA256`, `Curves[]`, and `Datasets[]`.

Quarantine DLQ reasons: `LOAD_FAILURE`, `TRUNCATED_FILE`, `MISSING_CHANNEL_REF`, `EMPTY_FRAME`, `CORRUPT_CURVE_DATA`, `QA_THRESHOLD_BREACH`.

---

**Related guides:**
[Plain-English Data Rules Guide](plain-english/DOMAIN_DATA_CONTRACT.md) &bull;
[Architecture ADRs](ARCHITECTURE.md) &bull;
[Technical Home](../README.md)
