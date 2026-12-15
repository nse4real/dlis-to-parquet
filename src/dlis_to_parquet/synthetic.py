"""High-fidelity synthetic RP66 v1 DLIS generator for testing & demos.

Creates realistic multi-logical-file North Sea well logs containing:
- LF 0:
  - MAIN_60B (depth 2400-2700 m): Vendor mnemonics (HCGR, RHOZ, TNPH, AT90, DTCO, HCAL, PEFZ, SP)
    with realistic lithology transitions (shale -> hydrocarbon sandstone reservoir -> limestone)
    and embedded -999.25 absent-value sentinels + a localized borehole washout interval.
  - FMI_IMAGE (depth 2450-2550 m): 192-button borehole micro-resistivity image array
    with dipping sinusoidal bedding planes and an open conductive fracture.
  - SONIC_WF (depth 2450-2650 m): 64-sample full-waveform acoustic receiver array.
- LF 1:
  - LWD_TIME (time 0-600 s): Surface drilling mechanics (HKLD, WOB, ROP, RPM, SPP, TEMP)
    plus a 32-bin NMR T2 porosity distribution array.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from dliswriter import DLISFile

SUL_LEN = 80


def _create_lf(fh_id: str, seq: int, well_name: str, field_name: str, company: str) -> tuple[DLISFile, Any]:
    f = DLISFile()
    lf = f.add_logical_file(fh_id=fh_id, fh_sequence_number=seq)
    lf.add_origin(
        fh_id,
        file_set_number=1,
        file_number=seq,
        well_name=well_name,
        well_id=well_name,
        field_name=field_name,
        company=company,
        producer_name="dlis-to-parquet synthetic lab",
    )
    return f, lf


def build_synthetic_northsea_dlis(
    out_path: Path | str,
    *,
    scale_factor: int = 1,
    include_absent_sentinels: bool = True,
    seed: int = 42,
) -> tuple[Path, dict[str, dict[str, dict[str, np.ndarray]]]]:
    """Write a realistic multi-LF, multi-frame synthetic North Sea DLIS file.

    Returns (output_path, truth_dict) where truth_dict maps lf -> frame -> channel -> ndarray.
    """
    rng = np.random.default_rng(seed)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    truth: dict[str, dict[str, dict[str, np.ndarray]]] = {}

    # ---------------- Logical File 0: Depth-Indexed Petrophysics + FMI + Sonic ----------------
    f1, lf1 = _create_lf(
        "NORTHSEA-LF0", 1, "NORTHSEA-EXPL-01", "BRENT-NORTH-GRABEN", "OPEN-SUBSURFACE-LAB"
    )

    n_main = 2000 * max(1, scale_factor)
    depth_main = np.linspace(2400.0, 2700.0, n_main, dtype=np.float64)

    # Reservoir sandstone zone: 2480 - 2555 m; tight carbonate below 2620 m
    sand_mask = (depth_main >= 2480.0) & (depth_main <= 2555.0)
    gas_mask = (depth_main >= 2480.0) & (depth_main <= 2515.0)
    carb_mask = depth_main >= 2620.0
    washout_mask = (depth_main >= 2580.0) & (depth_main <= 2592.0)

    gr = 98.0 + rng.normal(0, 7.5, n_main)
    gr[sand_mask] = 28.0 + 6.0 * np.sin((depth_main[sand_mask] - 2480.0) * 0.25) + rng.normal(0, 4.0, sand_mask.sum())
    gr[carb_mask] = 18.0 + rng.normal(0, 3.0, carb_mask.sum())
    gr = np.clip(gr, 8.0, 160.0).astype(np.float32)

    rhob = 2.48 + rng.normal(0, 0.03, n_main)
    rhob[sand_mask] = 2.24 + rng.normal(0, 0.025, sand_mask.sum())
    rhob[gas_mask] = 2.08 + rng.normal(0, 0.025, gas_mask.sum())
    rhob[carb_mask] = 2.67 + rng.normal(0, 0.02, carb_mask.sum())
    rhob[washout_mask] -= 0.14
    rhob = np.clip(rhob, 1.75, 2.95).astype(np.float32)

    nphi = 0.31 + rng.normal(0, 0.015, n_main)
    nphi[sand_mask] = 0.21 + rng.normal(0, 0.015, sand_mask.sum())
    nphi[gas_mask] = 0.11 + rng.normal(0, 0.012, gas_mask.sum())  # gas crossover!
    nphi[carb_mask] = 0.06 + rng.normal(0, 0.01, carb_mask.sum())
    nphi = np.clip(nphi, 0.01, 0.55).astype(np.float32)

    rt = 2.2 + rng.lognormal(0, 0.2, n_main)
    rt[sand_mask] = 28.0 + rng.lognormal(0.4, 0.25, sand_mask.sum())
    rt[gas_mask] = 85.0 + rng.lognormal(0.5, 0.3, gas_mask.sum())
    rt[carb_mask] = 140.0 + rng.lognormal(0.3, 0.25, carb_mask.sum())
    rt = np.clip(rt, 0.5, 1000.0).astype(np.float32)

    dtc = 86.0 + rng.normal(0, 2.2, n_main)
    dtc[sand_mask] = 74.0 + rng.normal(0, 2.0, sand_mask.sum())
    dtc[gas_mask] = 82.0 + rng.normal(0, 2.0, gas_mask.sum())
    dtc[carb_mask] = 52.0 + rng.normal(0, 1.5, carb_mask.sum())
    dtc = np.clip(dtc, 42.0, 140.0).astype(np.float32)

    hcal = 8.5 + rng.normal(0, 0.12, n_main)
    hcal[sand_mask] = 8.42 + rng.normal(0, 0.08, sand_mask.sum())  # mudcake
    hcal[washout_mask] = 11.4 + rng.normal(0, 0.35, washout_mask.sum())  # washout!
    hcal = hcal.astype(np.float32)

    pefz = 3.1 + rng.normal(0, 0.15, n_main)
    pefz[sand_mask] = 1.85 + rng.normal(0, 0.1, sand_mask.sum())
    pefz[carb_mask] = 4.95 + rng.normal(0, 0.15, carb_mask.sum())
    pefz = pefz.astype(np.float32)

    sp = -10.0 + rng.normal(0, 2.5, n_main)
    sp[sand_mask] = -58.0 + rng.normal(0, 3.0, sand_mask.sum())
    sp = sp.astype(np.float32)

    if include_absent_sentinels:
        # Inject realistic tool-dropout sentinel (-999.25) over a 10-sample gap
        gap_start = max(20, n_main // 10)
        rhob[gap_start : gap_start + 8] = np.float32(-999.25)
        nphi[gap_start : gap_start + 8] = np.float32(-999.25)

    # Frame 1: MAIN_60B (vendor mnemonics!)
    ch_d1 = lf1.add_channel("DEPT", data=depth_main, units="m")
    ch_gr = lf1.add_channel("HCGR", data=gr, units="gAPI")
    ch_rh = lf1.add_channel("RHOZ", data=rhob, units="g/cm3")
    ch_np = lf1.add_channel("TNPH", data=nphi, units="v/v")
    ch_rt = lf1.add_channel("AT90", data=rt, units="ohm.m")
    ch_dt = lf1.add_channel("DTCO", data=dtc, units="us/ft")
    ch_ca = lf1.add_channel("HCAL", data=hcal, units="in")
    ch_pe = lf1.add_channel("PEFZ", data=pefz, units="b/e")
    ch_sp = lf1.add_channel("SP", data=sp, units="mV")
    lf1.add_frame(
        "MAIN_60B",
        channels=(ch_d1, ch_gr, ch_rh, ch_np, ch_rt, ch_dt, ch_ca, ch_pe, ch_sp),
        index_type="BOREHOLE-DEPTH",
    )
    truth["lf_00"] = {
        "MAIN_60B": {
            "DEPT": depth_main,
            "HCGR": gr,
            "RHOZ": rhob,
            "TNPH": nphi,
            "AT90": rt,
            "DTCO": dtc,
            "HCAL": hcal,
            "PEFZ": pefz,
            "SP": sp,
        }
    }

    # Frame 2: FMI_IMAGE (192 buttons around 360-deg borehole wall, sinusoidal dipping beds!)
    n_fmi = 1000 * max(1, scale_factor)
    depth_fmi = np.linspace(2475.0, 2555.0, n_fmi, dtype=np.float64)
    az = np.linspace(0.0, 2.0 * np.pi, 192, endpoint=False)[None, :]
    z = depth_fmi[:, None]
    bedding = np.sin(0.8 * z + 1.4 * np.sin(az - 0.6)) + 0.45 * np.cos(2.1 * z + 0.9 * np.sin(az + 0.3))
    fracture = -2.2 * np.exp(-((z - (2512.0 + 3.5 * np.sin(az))) ** 2) / 0.35)
    fmi_img = (50.0 + 18.0 * bedding + 12.0 * fracture + rng.normal(0, 1.8, (n_fmi, 192))).astype(np.float32)

    ch_dfmi = lf1.add_channel("IDEP", data=depth_fmi, units="m")
    ch_fmi = lf1.add_channel("FMI_IMG", data=fmi_img, units="V", dimension=192)
    lf1.add_frame("FMI_IMAGE", channels=(ch_dfmi, ch_fmi), index_type="BOREHOLE-DEPTH")
    truth["lf_00"]["FMI_IMAGE"] = {"IDEP": depth_fmi, "FMI_IMG": fmi_img}

    # Frame 3: SONIC_WF (64-sample full waveform acoustic array)
    n_wf = 400 * max(1, scale_factor)
    depth_wf = np.linspace(2450.0, 2650.0, n_wf, dtype=np.float64)
    samp = np.arange(64, dtype=np.float32)[None, :]
    arrival = (16.0 + 0.04 * (depth_wf - 2450.0))[:, None]
    sonic_wf = (
        np.exp(-0.08 * np.maximum(samp - arrival, 0.0))
        * np.sin(0.65 * (samp - arrival))
        * (samp >= arrival)
        + rng.normal(0, 0.03, (n_wf, 64))
    ).astype(np.float32)

    ch_dwf = lf1.add_channel("DEPT_WF", data=depth_wf, units="m")
    ch_wf = lf1.add_channel("SONIC_WF", data=sonic_wf, units="V", dimension=64)
    lf1.add_frame("SONIC_WF", channels=(ch_dwf, ch_wf), index_type="BOREHOLE-DEPTH")
    truth["lf_00"]["SONIC_WF"] = {"DEPT_WF": depth_wf, "SONIC_WF": sonic_wf}

    part1 = path.with_name(f"._{path.stem}_part1.dlis")
    f1.write(str(part1))

    # ---------------- Logical File 1: Time-Indexed LWD Drilling + 32-Bin NMR ----------------
    f2, lf2 = _create_lf(
        "NORTHSEA-LF1", 2, "NORTHSEA-EXPL-01", "BRENT-NORTH-GRABEN", "OPEN-SUBSURFACE-LAB"
    )
    n_time = 600 * max(1, scale_factor)
    time_s = np.arange(n_time, dtype=np.float64) * 1.0
    hkld = (240.0 + 18.0 * np.sin(time_s * 0.05) + rng.normal(0, 2.0, n_time)).astype(np.float32)
    wob = np.clip(22.0 + 6.0 * np.cos(time_s * 0.04) + rng.normal(0, 1.0, n_time), 2.0, 45.0).astype(np.float32)
    rop = np.clip(28.0 + 9.0 * np.sin(time_s * 0.03) + rng.normal(0, 1.5, n_time), 4.0, 60.0).astype(np.float32)
    temp = (92.0 + 0.025 * time_s + rng.normal(0, 0.2, n_time)).astype(np.float32)

    bins = np.arange(32, dtype=np.float32)[None, :]
    mu_t2 = (14.0 + 5.0 * np.sin(time_s * 0.02))[:, None]
    nmr_t2 = (0.04 * np.exp(-0.5 * ((bins - mu_t2) / 4.0) ** 2) + rng.uniform(0, 0.002, (n_time, 32))).astype(np.float32)

    ch_t = lf2.add_channel("TIME", data=time_s, units="s")
    ch_hk = lf2.add_channel("HKLD", data=hkld, units="klbf")
    ch_wob = lf2.add_channel("WOB", data=wob, units="klbf")
    ch_rop = lf2.add_channel("ROP", data=rop, units="m/h")
    ch_tmp = lf2.add_channel("TEMP", data=temp, units="degC")
    ch_nmr = lf2.add_channel("NMR_T2", data=nmr_t2, units="v/v", dimension=32)
    lf2.add_frame("LWD_TIME", channels=(ch_t, ch_hk, ch_wob, ch_rop, ch_tmp, ch_nmr), index_type="TIME")
    truth["lf_01"] = {
        "LWD_TIME": {
            "TIME": time_s,
            "HKLD": hkld,
            "WOB": wob,
            "ROP": rop,
            "TEMP": temp,
            "NMR_T2": nmr_t2,
        }
    }

    part2 = path.with_name(f"._{path.stem}_part2.dlis")
    f2.write(str(part2))

    # Join both logical files cleanly under one RP66 Storage Unit Label
    path.write_bytes(part1.read_bytes() + part2.read_bytes()[SUL_LEN:])
    part1.unlink(missing_ok=True)
    part2.unlink(missing_ok=True)
    return path, truth
