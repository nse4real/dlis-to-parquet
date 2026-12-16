# Architecture Explained in Plain English

> **Reading: Plain-English Guide** ([Plain-English Home](README.md)) &nbsp;|&nbsp; **Want the engineering ADRs?** &rarr; [**Switch to Technical Architecture**](../ARCHITECTURE.md)

This page explains the **five key design choices** behind `dlis-to-parquet` using everyday warehouse and spreadsheet analogies — no computer science or geology degree needed.

![Subsurface Lakehouse Architecture](../assets/architecture.png)

---

## First, what are the 4 zones in the diagram?

Think of the system like a modern commercial kitchen receiving crates from a farm:

1. **Bronze (The Locked Receiving Dock):** The original 1991 `.dlis` files stay untouched and safe here. If anything ever goes wrong downstream, we still have the exact original archive.
2. **Silver (Clean Organized Pantry):** Files are unpacked into clean, modern folders sorted by well name, sensor group, and whether measurements follow **Depth** or **Time**.
3. **Gold (Ready-to-Serve Kitchen Table):** Only verified **Depth** measurements with standard column names and standard metric units reach this single master table for instant queries and dashboards.
4. **Quarantine (The Damaged-Box Inspection Desk):** Any broken piece gets tagged with what went wrong and set aside cleanly instead of stopping the entire delivery truck.

---

## Decision 1: Keep each sensor group in its own clean folder

*Technical name: [ADR-001 — One Hive-Partitioned Silver Parquet File per Frame](../ARCHITECTURE.md#adr-001-one-hive-partitioned-silver-parquet-file-per-logical-file-frame)*

**The situation:**
One `.dlis` archive is actually a shipping container holding several different logs recorded at different speeds — one sensor takes a reading every `15 cm`, another every `50 cm`, and another snaps dense rock photos at its own pace.

**The trap if done lazily:**
Forcing every sensor into one giant mega-spreadsheet creates millions of empty filler gaps or forces guesswork rounding between depths.

**Our choice:**
Give every sensor group its own tidy folder:

```text
silver/
  well_id=NORTHSEA-EXPL-01/
    lf=lf_00/
      meta_eflr.json                <-- Who recorded it, tools used, calibration notes
      index_domain=DEPTH/
        frame=MAIN_60B__0/          <-- Standard rock sensors (10–15 cm steps)
          data.parquet
          qa_scorecard.json         <-- 0–100 health grade
        frame=FMI_IMAGE__0/         <-- 192-button wall camera
          data.parquet
          qa_scorecard.json
```

**Why this helps everyone:** Nothing loses accuracy, and modern query engines only open the exact small folder they need (`6.3 ms` instead of scanning everything).

---

## Decision 2: Keep 192-sensor wall scans neatly rolled inside one cell

*Technical name: [ADR-002 — Hybrid Multi-Dimensional Array Strategy](../ARCHITECTURE.md#adr-002-hybrid-multi-dimensional-array-strategy-auto--explode--64--binary)*

**The situation:**
Modern borehole scanners shoot **192 to 360 measurements at a single depth** to build a 360-degree image of the rock wall, and sound tools capture **64-part waveforms**.

**The trap if done lazily:**
Turning 192 readings per depth into 192 separate spreadsheet columns creates a 400-column monster table. Dashboards slow to a crawl, and spreadsheet tools freeze.

**Our choice:**
By default (`auto` / `nested`), store all 192 button readings inside **one neat array cell** per depth — like keeping a panoramic photo rolled inside one album slot rather than cutting it into 192 tiny confetti strips. If someone explicitly asks to expand smaller arrays (`<= 64` items), it expands those neatly and safely keeps giant `> 64` wall images packed tight.

**Why this helps everyone:** Zero lost detail for geologists, zero broken dashboards for analysts.

---

## Decision 3: Never mix "Distance Underground" with "Rig Clock Time"

*Technical name: [ADR-003 — Strict DEPTH vs TIME Index-Domain Isolation](../ARCHITECTURE.md#adr-003-strict-depth-vs-time-index-domain-isolation)*

**The situation:**
A single well file often mixes two totally different rulers:
- **Depth logs** (measured in meters down the hole — used to map underground rock layers).
- **Time logs** (measured in seconds on a stopwatch — used to track drilling equipment pressure and weight).

**The trap if done lazily:**
Dumping both into one table creates blank depths or makes the well appear to jump backward up and down inside the Earth.

**Our choice:**
Inspect every frame's ruler before saving. Separate `DEPTH` and `TIME` into different partitions, and promote **only verified `DEPTH` data** into the Gold master table.

**Why this helps everyone:** Drilling teams still keep their `TIME` logs intact in Silver, while geologists never accidentally graph clock seconds against rock depth.

---

## Decision 4: Turn fake `-999.25` error codes into true empty blanks

*Technical name: [ADR-004 — Absent-Value Sentinel Decoding](../ARCHITECTURE.md#adr-004-absent-value-sentinel-decoding--99925---true-arrow-null)*

**The situation:**
When an underground tool briefly loses contact, 1990s well-log software writes `-999.25` or `-9999.0` instead of leaving the cell blank.

**The trap if done lazily:**
If software treats `-999.25` as a real physical measurement, every average (`AVG()`), minimum (`MIN()`), and machine-learning model gets wrecked — imagine calculating average city temperature when broken thermometers report `-999.25°C`.

**Our choice:**
Automatically recognize `-999.25`, `-9999.0`, and each file's custom `absent_value` marker and convert them into **true empty nulls**.

**Why this helps everyone:** Averages, reservoir porosity estimates, charts, and AI models stay mathematically honest.

---

## Decision 5: Send broken files to a Quarantine inbox instead of crashing

*Technical name: [ADR-005 — Non-Fatal Quarantine DLQ & ACID Delta Lineage](../ARCHITECTURE.md#adr-005-non-fatal-quarantine-dead-letter-queue-dlq--acid-delta-lineage)*

**The situation:**
Old archival `.dlis` files from the 1990s and 2000s often have damaged endings, weird non-English characters in internal names, or missing sensor pointers.

**The trap if done lazily:**
One damaged file at 2:00 AM crashes an entire automated cloud pipeline, holding up 999 perfectly healthy wells.

**Our choice:**
Clean unusual text characters automatically, log warnings without aborting healthy sections, place any unreadable frame into a labeled **`quarantine/`** folder with an exact reason code, and log a permanent receipt of every run (`manifests/delta/conversion_runs/`).

**Why this helps everyone:** Engineers see an exact to-do list of broken archives on Monday morning while every healthy well is already ready to analyze.

---

**Continue exploring:**
[Plain-English Home](README.md) &bull;
[Plain-English Data Rules](DOMAIN_DATA_CONTRACT.md) &bull;
[Technical Architecture ADRs](../ARCHITECTURE.md)
