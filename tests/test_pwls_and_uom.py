"""Energistics PWLS v3.0 mnemonic normalization and UOM conversion tests."""

from __future__ import annotations

import numpy as np

from dlis_to_parquet.pwls import convert_unit, normalize_mnemonic


def test_vendor_mnemonic_normalization_across_service_companies() -> None:
    for vendor_gr in ("GR", "HCGR", "SGR", "ECGR", "GR_EDTC"):
        assert normalize_mnemonic(vendor_gr).canonical_name == "GR"
    for vendor_rhob in ("RHOB", "RHOZ", "ZDEN", "HRHO"):
        assert normalize_mnemonic(vendor_rhob).canonical_name == "RHOB"
    for vendor_rt in ("ILD", "AT90", "AHT90", "LLD", "M2RX"):
        assert normalize_mnemonic(vendor_rt).canonical_name == "RT"
    for vendor_dtc in ("DT", "DTC", "DTCO", "AC"):
        assert normalize_mnemonic(vendor_dtc).canonical_name == "DTC"

    unknown = normalize_mnemonic("CUSTOM_TOOL_X99")
    assert unknown.canonical_name == "CUSTOM_TOOL_X99"
    assert unknown.pwls_class == "Passthrough"


def test_energistics_unit_conversions() -> None:
    depths_ft = np.array([1000.0, 2000.0])
    assert np.allclose(convert_unit(depths_ft, "ft", "m"), np.array([304.8, 609.6]))

    por_pu = np.array([15.0, 22.5])
    assert np.allclose(convert_unit(por_pu, "p.u.", "v/v"), np.array([0.15, 0.225]))

    den_kg = np.array([2650.0, 2200.0])
    assert np.allclose(convert_unit(den_kg, "kg/m3", "g/cm3"), np.array([2.65, 2.20]))

    dtc_usm = np.array([200.0])
    assert np.allclose(convert_unit(dtc_usm, "us/m", "us/ft"), np.array([60.96]))

    temp_f = np.array([212.0])
    assert np.allclose(convert_unit(temp_f, "degF", "degC"), np.array([100.0]))
