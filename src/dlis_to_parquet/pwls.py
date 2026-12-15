"""Energistics PWLS v3.0 mnemonic normalization & UOM conversion utilities.

Service companies (SLB, Halliburton, Baker Hughes, Weatherford) emit dozens of
vendor-specific curve mnemonics for identical physical measurements. Mapping
vendor curves into canonical PWLS classes prevents downstream schema drift
without dropping unmapped passthrough channels.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PWLSDefinition:
    """Canonical petrophysical curve specification."""

    canonical_name: str
    pwls_class: str
    canonical_unit: str
    min_valid: float | None = None
    max_valid: float | None = None
    description: str = ""


# Canonical curve catalog
_CANONICAL: dict[str, PWLSDefinition] = {
    "DEPTH": PWLSDefinition("DEPTH", "Measured Depth", "m", 0.0, 15000.0, "Borehole measured depth"),
    "TIME": PWLSDefinition("TIME", "Elapsed Time", "s", 0.0, None, "Acquisition elapsed time"),
    "GR": PWLSDefinition("GR", "Gamma Ray", "gAPI", 0.0, 400.0, "Natural gamma ray"),
    "RHOB": PWLSDefinition("RHOB", "Bulk Density", "g/cm3", 1.0, 3.5, "Formation bulk density"),
    "DRHO": PWLSDefinition("DRHO", "Density Correction", "g/cm3", -0.5, 0.5, "Bulk density delta correction"),
    "NPHI": PWLSDefinition("NPHI", "Neutron Porosity", "v/v", -0.15, 0.75, "Thermal/epithermal neutron porosity"),
    "RT": PWLSDefinition("RT", "True Formation Resistivity", "ohm.m", 0.05, 100000.0, "Deep resistivity"),
    "RM": PWLSDefinition("RM", "Medium Resistivity", "ohm.m", 0.05, 100000.0, "Medium induction/laterolog resistivity"),
    "RXO": PWLSDefinition("RXO", "Flushed Zone Resistivity", "ohm.m", 0.05, 100000.0, "Shallow/micro resistivity"),
    "DTC": PWLSDefinition("DTC", "Compressional Slowness", "us/ft", 35.0, 220.0, "Acoustic compressional delta-T"),
    "DTS": PWLSDefinition("DTS", "Shear Slowness", "us/ft", 60.0, 450.0, "Acoustic shear delta-T"),
    "CALI": PWLSDefinition("CALI", "Caliper", "in", 3.0, 36.0, "Borehole diameter caliper"),
    "BS": PWLSDefinition("BS", "Bit Size", "in", 3.0, 36.0, "Nominal drill bit diameter"),
    "PEF": PWLSDefinition("PEF", "Photoelectric Factor", "b/e", 0.5, 15.0, "Photoelectric absorption index"),
    "SP": PWLSDefinition("SP", "Spontaneous Potential", "mV", -300.0, 300.0, "Borehole spontaneous potential"),
    "HKLD": PWLSDefinition("HKLD", "Hook Load", "klbf", 0.0, 2000.0, "Drilling rig hook load"),
    "WOB": PWLSDefinition("WOB", "Weight On Bit", "klbf", 0.0, 150.0, "Drilling weight on bit"),
    "ROP": PWLSDefinition("ROP", "Rate Of Penetration", "m/h", 0.0, 300.0, "Drilling rate of penetration"),
    "RPM": PWLSDefinition("RPM", "Rotary Speed", "rpm", 0.0, 400.0, "Drillstring rotary speed"),
    "SPP": PWLSDefinition("SPP", "Standpipe Pressure", "psi", 0.0, 15000.0, "Mud pump standpipe pressure"),
    "TEMP": PWLSDefinition("TEMP", "Borehole Temperature", "degC", -20.0, 300.0, "Formation/mud temperature"),
    "TENS": PWLSDefinition("TENS", "Cable Tension", "lbf", 0.0, 30000.0, "Wireline surface tension"),
    "FMI_IMG": PWLSDefinition("FMI_IMG", "Borehole Micro-Resistivity Image", "V", None, None, "Multi-pad borehole image array"),
    "SONIC_WF": PWLSDefinition("SONIC_WF", "Full Waveform Sonic", "V", None, None, "Acoustic receiver waveform array"),
    "NMR_T2": PWLSDefinition("NMR_T2", "NMR T2 Distribution", "v/v", 0.0, 1.0, "Nuclear magnetic resonance T2 bin array"),
}

# Vendor mnemonic aliases -> canonical key
_ALIAS_MAP: dict[str, str] = {
    # Depth & Time
    "DEPT": "DEPTH", "DEPTH": "DEPTH", "MD": "DEPTH", "TDEP": "DEPTH", "IDEP": "DEPTH",
    "DEPTH_MD": "DEPTH", "DEPTH_MD_FT": "DEPTH", "DEPTH_MD_M": "DEPTH",
    "TIME": "TIME", "ETIM": "TIME", "ETME": "TIME",
    # Gamma Ray (SLB, HAL, BHI, WFT)
    "GR": "GR", "SGR": "GR", "CGR": "GR", "HCGR": "GR", "HSGR": "GR", "ECGR": "GR",
    "GAM": "GR", "GRGC": "GR", "GR_EDTC": "GR", "HGR": "GR", "GRD": "GR", "NGT": "GR",
    # Bulk Density & Correction
    "RHOB": "RHOB", "RHOZ": "RHOB", "ZDEN": "RHOB", "RHO8": "RHOB", "HRHO": "RHOB",
    "DEN": "RHOB", "ROBB": "RHOB", "RHOF": "RHOB", "BDEN": "RHOB",
    "DRHO": "DRHO", "HDRA": "DRHO", "ZCOR": "DRHO", "DCOR": "DRHO",
    # Neutron Porosity
    "NPHI": "NPHI", "TNPH": "NPHI", "CNPOR": "NPHI", "NPOR": "NPHI", "HNPO": "NPHI",
    "CNCF": "NPHI", "PHIN": "NPHI", "NEUT": "NPHI", "APOR": "NPHI",
    # Deep Resistivity
    "RT": "RT", "ILD": "RT", "AT90": "RT", "AHT90": "RT", "AF90": "RT", "RDEEP": "RT",
    "LLD": "RT", "RD": "RT", "HDRS": "RT", "M2RX": "RT", "A40H": "RT", "RLA5": "RT",
    # Medium Resistivity
    "RM": "RM", "ILM": "RM", "AT30": "RM", "AT60": "RM", "AHT60": "RM", "LLS": "RM",
    "RMED": "RM", "RLA3": "RM", "M2R6": "RM",
    # Shallow / Flushed Resistivity
    "RXO": "RXO", "MSFL": "RXO", "AT10": "RXO", "AHT10": "RXO", "RXOZ": "RXO",
    "SFLU": "RXO", "MLL": "RXO", "RLA1": "RXO", "RMIC": "RXO",
    # Sonic Slowness
    "DTC": "DTC", "DT": "DTC", "DTCO": "DTC", "AC": "DTC", "DT4P": "DTC", "DTC1": "DTC",
    "DT24": "DTC", "SONIC": "DTC",
    "DTS": "DTS", "DTSM": "DTS", "DT4S": "DTS", "DTSH": "DTS",
    # Caliper & Bit Size
    "CALI": "CALI", "CALX": "CALI", "HCAL": "CALI", "LCAL": "CALI", "CLDC": "CALI",
    "C1": "CALI", "C2": "CALI", "CAL": "CALI", "HDIA": "CALI",
    "BS": "BS", "BITS": "BS", "BIT": "BS", "BITSIZE": "BS",
    # Photoelectric & SP
    "PEF": "PEF", "PEFZ": "PEF", "PE": "PEF", "PEF8": "PEF", "HPEF": "PEF",
    "SP": "SP", "PSP": "SP", "SPDH": "SP",
    # Drilling / LWD Time Curves
    "HKLD": "HKLD", "HKLA": "HKLD", "WOB": "WOB", "SWOB": "WOB",
    "ROP": "ROP", "ROPA": "ROP", "RPM": "RPM", "CRPM": "RPM",
    "SPP": "SPP", "SPPA": "SPP", "TEMP": "TEMP", "BHMT": "TEMP", "GTEM": "TEMP",
    "TENS": "TENS", "CTEN": "TENS",
    # Multi-dimensional arrays
    "IMG": "FMI_IMG", "IMAG": "FMI_IMG", "FMI": "FMI_IMG", "FMI_IMG": "FMI_IMG",
    "PAD1": "FMI_IMG", "BHI": "FMI_IMG",
    "WAVE": "SONIC_WF", "WF": "SONIC_WF", "SWF": "SONIC_WF", "SONIC_WF": "SONIC_WF",
    "T2DIST": "NMR_T2", "T2_DIST": "NMR_T2", "NMR_T2": "NMR_T2", "CMR_T2": "NMR_T2",
}


def normalize_mnemonic(name: str) -> PWLSDefinition:
    """Resolve a vendor mnemonic into a canonical PWLS definition or passthrough."""
    clean = name.strip().upper()
    # Strip dlisio duplicate suffix like ".1" if present
    base = clean.split(".")[0]
    canonical_key = _ALIAS_MAP.get(clean) or _ALIAS_MAP.get(base)
    if canonical_key and canonical_key in _CANONICAL:
        return _CANONICAL[canonical_key]
    return PWLSDefinition(
        canonical_name=clean or "UNKNOWN",
        pwls_class="Passthrough",
        canonical_unit="",
        description="Unmapped vendor curve preserved as passthrough",
    )


def _norm_unit(unit: str | None) -> str:
    return (unit or "").strip().lower().replace(" ", "")


_UNIT_CONVERTERS: dict[tuple[str, str], Callable[[np.ndarray], np.ndarray]] = {
    # Length
    ("ft", "m"): lambda x: x * 0.3048,
    ("feet", "m"): lambda x: x * 0.3048,
    ("m", "ft"): lambda x: x / 0.3048,
    ("in", "mm"): lambda x: x * 25.4,
    ("mm", "in"): lambda x: x / 25.4,
    ("cm", "in"): lambda x: x / 2.54,
    ("in", "m"): lambda x: x * 0.0254,
    ("m", "in"): lambda x: x / 0.0254,
    ("0.1in", "in"): lambda x: x * 0.1,
    # Density
    ("kg/m3", "g/cm3"): lambda x: x / 1000.0,
    ("g/cc", "g/cm3"): lambda x: x,
    ("g/cm3", "kg/m3"): lambda x: x * 1000.0,
    ("g/c3", "g/cm3"): lambda x: x,
    # Porosity
    ("%", "v/v"): lambda x: x / 100.0,
    ("pu", "v/v"): lambda x: x / 100.0,
    ("p.u.", "v/v"): lambda x: x / 100.0,
    ("percent", "v/v"): lambda x: x / 100.0,
    ("v/v", "%"): lambda x: x * 100.0,
    ("dec", "v/v"): lambda x: x,
    # Acoustic slowness
    ("us/m", "us/ft"): lambda x: x * 0.3048,
    ("us/ft", "us/m"): lambda x: x / 0.3048,
    # Temperature
    ("degf", "degc"): lambda x: (x - 32.0) * (5.0 / 9.0),
    ("f", "degc"): lambda x: (x - 32.0) * (5.0 / 9.0),
    ("degc", "degf"): lambda x: (x * 9.0 / 5.0) + 32.0,
    # Pressure
    ("kpa", "psi"): lambda x: x * 0.1450377,
    ("bar", "psi"): lambda x: x * 14.50377,
    ("psi", "kpa"): lambda x: x / 0.1450377,
    # Time
    ("ms", "s"): lambda x: x / 1000.0,
    ("min", "s"): lambda x: x * 60.0,
    # Drilling ROP
    ("ft/h", "m/h"): lambda x: x * 0.3048,
    ("m/hr", "m/h"): lambda x: x,
}


def convert_unit(values: np.ndarray, from_unit: str | None, to_unit: str | None) -> np.ndarray:
    """Convert numeric numpy array between Energistics units when a rule exists."""
    src = _norm_unit(from_unit)
    dst = _norm_unit(to_unit)
    if not src or not dst or src == dst:
        return values
    # Common canonical synonyms
    if (src, dst) in {("gapi", "gapi"), ("ohm.m", "ohm.m"), ("ohmm", "ohm.m"), ("ohm-m", "ohm.m"), ("mv", "mv")}:
        return values
    fn = _UNIT_CONVERTERS.get((src, dst))
    if fn is None:
        return values
    arr = np.asarray(values, dtype=np.float64)
    return fn(arr)


def get_pwls_catalog() -> dict[str, PWLSDefinition]:
    """Return copy of canonical PWLS definitions."""
    return dict(_CANONICAL)
