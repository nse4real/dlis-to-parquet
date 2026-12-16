# Architecture Decision Records (ADRs)

> **Reading: Technical Edition** ([Technical Home](../README.md)) &nbsp;|&nbsp; **Prefer simple analogies without jargon?** &rarr; [**Switch to Plain-English Architecture Guide**](plain-english/ARCHITECTURE.md)

## ADR-001: One Hive-Partitioned Silver Parquet File per (Logical File, Frame)

**Context:** An RP66 v1 DLIS file is a container of multiple Logical Files (`LF0..LFn`), each containing multiple Frames (`MAIN_60B`, `FMI_IMAGE`, `SONIC_WF`, `LWD_TIME`) with incompatible sampling rates, channel counts, and index domains.

**Decision:** Never flatten an entire DLIS file into one table. Write one ZSTD-compressed Parquet dataset per `(well_id, lf_id, index_domain, frame_id)`:

```text
silver/
  well_id=NORTHSEA-EXPL-01/
    lf=lf_00/
      meta_eflr.json
      index_domain=DEPTH/
        frame=MAIN_60B__0/
          data.parquet
          qa_scorecard.json
        frame=FMI_IMAGE__0/
          data.parquet
          qa_scorecard.json
```

**Consequences:** Zero outer-join bloat, exact preservation of native sampling intervals (`0.1 m` vs `0.15 m` vs `0.5 m`), and instant partition pruning in DuckDB, Spark, and Microsoft Fabric.

---

## ADR-002: Hybrid Multi-Dimensional Array Strategy (`AUTO` / `EXPLODE <= 64` / `BINARY`)

**Context:** Borehole micro-resistivity imagers (FMI/FMS) emit 192–360 buttons per depth sample; full-waveform sonic tools emit 64+ samples; NMR tools emit 32+ T2 bins. Exploding 192+ columns into a flat table creates 400+ column schemas that stall BI tools.

**Decision:**
- `auto` / `nested` (default): Encode multi-dimensional channels losslessly as `pyarrow.FixedSizeListArray`, preserving exact shape and NumPy dtype in Parquet field metadata (`dlis.shape`, `dlis.dtype`).
- `explode`: Expand channels with flattened width $\le 64$ (`ARRAY_EXPLODE_MAX = 64`) into `CH_000..CH_063`, while automatically routing wider channels (`> 64`, such as 192-button FMI) to `CH__BINARY` (`pa.binary()`).
- `binary`: Store all array channels as compact row-wise byte buffers with companion shape metadata.

---

## ADR-003: Strict `DEPTH` vs `TIME` Index-Domain Isolation

**Context:** Wireline and LWD runs frequently bundle depth-indexed petrophysical frames alongside time-indexed surface drilling mechanics (`HKLD`, `WOB`, `ROP`, `RPM`, `SPP`, `TDEP`). Concatenating them injects misleading `NaN` depths or false depth regressions.

**Decision:** Every frame is classified at parse time via `classify_index_domain()` (`DEPTH`, `TIME`, `UNKNOWN`) and routed into separate Hive partitions (`index_domain=DEPTH` vs `index_domain=TIME`). Only `DEPTH`-domain frames passing the QA gate (`PASS`/`WARN`) are promoted to the canonical Gold Delta Lake table.

---

## ADR-004: Absent-Value Sentinel Decoding (`-999.25` -> True Arrow Null)

**Context:** Well-log archives encode tool dropouts as magic sentinels (`-999.25`, `-9999.0`, or Origin `absent_value`). Treating `-999.25` as a real float corrupts `AVG()`, `MIN()`, ML training, and density-porosity calculations.

**Decision:** Sentinels detected from Origin `absent_value` plus `-999.25` / `-9999.0` are masked into native Apache Arrow validity bitmaps (`null`), unless explicitly disabled for raw binary round-trip audits.

---

## ADR-005: Non-Fatal Quarantine Dead-Letter Queue (DLQ) & ACID Delta Lineage

**Context:** Legacy archives routinely contain truncated tails, non-ASCII object names (`encoded-obname.dlis`), and dangling channel references (`CHANN1` missing). Hard failures aborting the whole file discard valid frames.

**Decision:** Configure `dlisio.common.ErrorHandler` to log rather than abort, sanitize all path/partition identifiers to ASCII-safe slugs, isolate per-frame errors into `/quarantine/<stem>__quarantine.json` with a typed `QuarantineReason`, and record every frame outcome in an ACID Delta table (`manifests/delta/conversion_runs/`).

---

**Related guides:**
[Plain-English Architecture Guide](plain-english/ARCHITECTURE.md) &bull;
[Domain Data Contract](DOMAIN_DATA_CONTRACT.md) &bull;
[Technical Home](../README.md)
